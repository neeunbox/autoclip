"""
Bluesky ATProto 네이티브 직접 연결 발행(서드파티 게이트웨이 없음, 추가 SDK 의존성 없음).

Bluesky Handle + App Password(https://bsky.app/settings/app-passwords)를 사용해
순수 HTTP XRPC로 영상 업로드와 게시를 수행합니다:
    1. POST {pds}/xrpc/com.atproto.server.createSession
    2. GET  {pds}/xrpc/com.atproto.server.getServiceAuth?aud=did:web:{pds_host}&lxm=com.atproto.repo.uploadBlob
    3. POST https://video.bsky.app/xrpc/app.bsky.video.uploadVideo?did={did}&name={filename}
    4. GET  https://video.bsky.app/xrpc/app.bsky.video.getJobStatus?jobId={jobId}
    5. POST {pds}/xrpc/com.atproto.repo.createRecord  (app.bsky.feed.post + app.bsky.embed.video)

자격 증명은 로컬 데이터 디렉터리의 bluesky.json(권한 0600)에만 저장되며, 환경 변수 BLUESKY_HANDLE / BLUESKY_APP_PASSWORD를 지원합니다.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from backend.services.publish_common import (
    PublishJobStore,
    clear_secret_json,
    publisher_user_agent,
    read_secret_json,
    write_secret_json,
)
from backend.services.upload_post_publisher import _write_record

logger = logging.getLogger(__name__)

DEFAULT_PDS_URL = "https://bsky.social"
VIDEO_SERVICE_URL = "https://video.bsky.app"
CONFIG_FILENAME = "bluesky.json"
POST_TEXT_LIMIT = 300
VIDEO_POLL_INTERVAL_SEC = 2.0
VIDEO_POLL_TIMEOUT_SEC = 300.0


class BlueskyError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, payload: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


@dataclass
class BlueskyConfig:
    handle: str = ""
    app_password: str = ""
    did: str = ""
    pds_url: str = DEFAULT_PDS_URL
    source: str = "none"  # env / file / none

    @property
    def configured(self) -> bool:
        return bool(self.handle and self.app_password)

    def public(self) -> dict[str, Any]:
        return {
            "configured": self.configured,
            "source": self.source,
            "handle": self.handle,
            "did": self.did,
            "pds_url": self.pds_url,
        }


def config_path() -> Path:
    from backend.core.path_utils import get_data_directory
    return get_data_directory() / CONFIG_FILENAME


def _validate_pds_url(url: str | None) -> str:
    cleaned = (url or DEFAULT_PDS_URL).strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        raise BlueskyError("PDS 주소는 올바른 https:// 도메인이어야 합니다", 400)
    return cleaned


def normalize_handle(raw: str) -> str:
    handle = (raw or "").strip().lstrip("@")
    if handle and "." not in handle:
        handle = f"{handle}.bsky.social"
    return handle


def load_config() -> BlueskyConfig:
    env_handle = normalize_handle(os.getenv("BLUESKY_HANDLE") or "")
    env_pass = (os.getenv("BLUESKY_APP_PASSWORD") or "").strip()
    env_pds = (os.getenv("BLUESKY_PDS_URL") or "").strip()
    file_data = read_secret_json(config_path())

    def _safe_pds(raw_pds: str) -> str:
        try:
            return _validate_pds_url(raw_pds) if raw_pds else DEFAULT_PDS_URL
        except BlueskyError:
            return DEFAULT_PDS_URL

    if env_handle and env_pass:
        return BlueskyConfig(handle=env_handle, app_password=env_pass, did="", pds_url=_safe_pds(env_pds), source="env")
    file_handle = normalize_handle(str(file_data.get("handle") or ""))
    file_pass = str(file_data.get("app_password") or "").strip()
    if file_handle and file_pass:
        pds = _safe_pds(env_pds or str(file_data.get("pds_url") or DEFAULT_PDS_URL))
        return BlueskyConfig(handle=file_handle, app_password=file_pass, did=str(file_data.get("did") or ""), pds_url=pds, source="file")
    return BlueskyConfig(pds_url=DEFAULT_PDS_URL, source="none")


def save_config(handle: str, app_password: str, did: str = "", pds_url: str = DEFAULT_PDS_URL) -> BlueskyConfig:
    cleaned_handle = normalize_handle(handle)
    cleaned_pass = (app_password or "").strip()
    if not cleaned_handle or not cleaned_pass:
        raise BlueskyError("Bluesky Handle과 App Password는 비워 둘 수 없습니다", 400)
    write_secret_json(
        config_path(),
        {"handle": cleaned_handle, "app_password": cleaned_pass, "did": did, "pds_url": _validate_pds_url(pds_url)},
    )
    return load_config()


def clear_config() -> None:
    clear_secret_json(config_path())


_user_agent = publisher_user_agent


def _raise_for_response(resp: requests.Response, what: str) -> dict[str, Any]:
    try:
        payload = resp.json()
    except ValueError:
        payload = {"raw": (resp.text or "")[:400]}
    if resp.status_code >= 400:
        msg = payload.get("message") or payload.get("error") if isinstance(payload, dict) else None
        if resp.status_code == 401:
            msg = msg or "Bluesky Handle 또는 App Password가 올바르지 않습니다"
        raise BlueskyError(f"{what} 실패(HTTP {resp.status_code}): {msg or payload}", resp.status_code, payload)
    return payload if isinstance(payload, dict) else {"data": payload}


def _extract_pds_from_diddoc(did_doc: Any, fallback: str) -> str:
    if not isinstance(did_doc, dict):
        return fallback
    for svc in did_doc.get("service") or []:
        if not isinstance(svc, dict):
            continue
        if svc.get("id") == "#atproto_pds" or svc.get("type") == "AtprotoPersonalDataServer":
            endpoint = str(svc.get("serviceEndpoint") or "").strip().rstrip("/")
            if endpoint.startswith("https://"):
                return endpoint
    return fallback


def create_session(
    handle: str,
    app_password: str,
    pds_url: str = DEFAULT_PDS_URL,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """PDS에 ATProto 세션을 요청하고 계정의 실제 PDS 엔드포인트를 해석합니다."""
    cleaned_handle = normalize_handle(handle)
    cleaned_pass = (app_password or "").strip()
    if not cleaned_handle or not cleaned_pass:
        raise BlueskyError("Bluesky Handle과 App Password는 비워 둘 수 없습니다", 400)
    base_pds = _validate_pds_url(pds_url)
    http = session or requests.Session()
    resp = http.post(
        f"{base_pds}/xrpc/com.atproto.server.createSession",
        headers={"Content-Type": "application/json", "User-Agent": _user_agent()},
        json={"identifier": cleaned_handle, "password": cleaned_pass},
        timeout=20,
    )
    data = _raise_for_response(resp, "Bluesky 로그인")
    access_jwt = str(data.get("accessJwt") or "").strip()
    did = str(data.get("did") or "").strip()
    resolved_handle = str(data.get("handle") or cleaned_handle).strip()
    if not access_jwt or not did:
        raise BlueskyError("Bluesky 로그인 응답에 accessJwt 또는 did가 없습니다")
    resolved_pds = _extract_pds_from_diddoc(data.get("didDoc"), base_pds)
    return {
        "access_jwt": access_jwt,
        "did": did,
        "handle": resolved_handle,
        "pds_url": resolved_pds,
    }


def verify_credentials(
    handle: str,
    app_password: str,
    pds_url: str = DEFAULT_PDS_URL,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    auth = create_session(handle, app_password, pds_url=pds_url, session=session)
    return {
        "ok": True,
        "handle": auth["handle"],
        "did": auth["did"],
        "pds_url": auth["pds_url"],
    }


def build_post_text(title: str | None, description: str | None) -> str:
    parts = [p.strip() for p in (title, description) if p and p.strip()]
    if len(parts) == 2 and parts[0] in parts[1]:
        text = parts[1]
    else:
        text = "\n\n".join(parts)
    if len(text) > POST_TEXT_LIMIT:
        text = text[: POST_TEXT_LIMIT - 1].rstrip() + "…"
    return text


def _get_service_auth(
    http: requests.Session,
    pds_url: str,
    access_jwt: str,
) -> str:
    pds_host = urlparse(pds_url).hostname or "bsky.social"
    exp = int(time.time()) + 1800
    resp = http.get(
        f"{pds_url}/xrpc/com.atproto.server.getServiceAuth",
        headers={"Authorization": f"Bearer {access_jwt}", "User-Agent": _user_agent()},
        params={
            "aud": f"did:web:{pds_host}",
            "lxm": "com.atproto.repo.uploadBlob",
            "exp": exp,
        },
        timeout=20,
    )
    data = _raise_for_response(resp, "Bluesky 영상 업로드 인증 가져오기")
    token = str(data.get("token") or "").strip()
    if not token:
        raise BlueskyError("Bluesky getServiceAuth가 token을 반환하지 않았습니다")
    return token


def _upload_video_to_service(
    http: requests.Session,
    service_token: str,
    did: str,
    video_path: Path,
    *,
    poll_interval_sec: float = VIDEO_POLL_INTERVAL_SEC,
    poll_timeout_sec: float = VIDEO_POLL_TIMEOUT_SEC,
) -> dict[str, Any]:
    with video_path.open("rb") as handle:
        resp = http.post(
            f"{VIDEO_SERVICE_URL}/xrpc/app.bsky.video.uploadVideo",
            headers={
                "Authorization": f"Bearer {service_token}",
                "Content-Type": "video/mp4",
                "User-Agent": _user_agent(),
            },
            params={"did": did, "name": video_path.name},
            data=handle,
            timeout=(30, 600),
        )
    try:
        payload = resp.json()
    except ValueError:
        payload = {"raw": (resp.text or "")[:400]}
    # HTTP 409 already_exists는 사용 가능한 blob을 바로 담고 있거나, 폴링을 이어갈 jobId를 담고 있을 수 있음
    if resp.status_code == 409 and isinstance(payload, dict):
        nested = payload.get("jobStatus") if isinstance(payload.get("jobStatus"), dict) else {}
        existing_blob = payload.get("blob") or nested.get("blob")
        if isinstance(existing_blob, dict):
            return existing_blob
        if payload.get("jobId") or nested.get("jobId"):
            job_status: dict[str, Any] = {
                "jobId": payload.get("jobId") or nested.get("jobId"),
                "state": "JOB_STATE_CREATED",
            }
        else:
            msg = payload.get("message") or payload.get("error")
            raise BlueskyError(f"Bluesky 영상 업로드 실패(HTTP 409): {msg or payload}", 409, payload)
    elif resp.status_code >= 400:
        msg = payload.get("message") or payload.get("error") if isinstance(payload, dict) else None
        raise BlueskyError(f"Bluesky 영상 업로드 실패(HTTP {resp.status_code}): {msg or payload}", resp.status_code, payload)
    else:
        job_status = payload.get("jobStatus") if isinstance(payload.get("jobStatus"), dict) else payload

    if isinstance(job_status, dict) and isinstance(job_status.get("blob"), dict):
        return job_status["blob"]

    job_id = str(job_status.get("jobId") or "").strip() if isinstance(job_status, dict) else ""
    if not job_id:
        raise BlueskyError("Bluesky 영상 서비스가 jobId를 반환하지 않았습니다")

    deadline = time.monotonic() + poll_timeout_sec
    while True:
        status_resp = http.get(
            f"{VIDEO_SERVICE_URL}/xrpc/app.bsky.video.getJobStatus",
            headers={"Authorization": f"Bearer {service_token}", "User-Agent": _user_agent()},
            params={"jobId": job_id},
            timeout=20,
        )
        try:
            raw_status = status_resp.json()
        except ValueError:
            raw_status = {"raw": (status_resp.text or "")[:400]}
        info = raw_status.get("jobStatus") if isinstance(raw_status, dict) and isinstance(raw_status.get("jobStatus"), dict) else (raw_status if isinstance(raw_status, dict) else {})
        # Bluesky 문서: already_exists는 getJobStatus에서도 사용 가능한 blob을 담을 수 있음
        if isinstance(info.get("blob"), dict):
            return info["blob"]
        if status_resp.status_code >= 400:
            msg = info.get("message") or info.get("error")
            raise BlueskyError(f"Bluesky 영상 처리 상태 조회 실패(HTTP {status_resp.status_code}): {msg or raw_status}", status_resp.status_code, raw_status)
        state = str(info.get("state") or "").upper()
        if state in ("JOB_STATE_FAILED", "FAILED"):
            raise BlueskyError(f"Bluesky 영상 트랜스코딩 실패: {info.get('error') or info.get('message') or '알 수 없는 오류'}")
        if time.monotonic() >= deadline:
            raise BlueskyError("Bluesky 영상 트랜스코딩 대기 시간이 초과되었습니다. 잠시 뒤 다시 시도해 주세요.")
        time.sleep(poll_interval_sec)


@dataclass
class BlueskyPublishRequest:
    project_id: str
    clip_id: str
    preset: str | None = None
    output_variant_id: str | None = None
    title: str | None = None
    description: str | None = None
    subtitles: bool = True
    title_card: bool = True
    scheduled_date: str | None = None
    timezone: str | None = None
    visibility: str = "public"


def publish_clip(
    req: BlueskyPublishRequest,
    config: BlueskyConfig | None = None,
    session: requests.Session | None = None,
    *,
    poll_interval_sec: float = VIDEO_POLL_INTERVAL_SEC,
    poll_timeout_sec: float = VIDEO_POLL_TIMEOUT_SEC,
) -> dict[str, Any]:
    """내보내기(또는 완성본 변형 재사용) 후 ATProto로 Bluesky에 직접 발행합니다."""
    from backend.services.publish_export import (
        ExportRequest,
        export_clip,
        load_clip_meta,
    )

    if req.visibility != "public":
        raise BlueskyError("Bluesky 게시물은 항상 공개이므로 「나만 보기」로 설정할 수 없습니다. 공개 범위를 「공개」로 바꾼 뒤 발행해 주세요.", 400)
    if req.scheduled_date:
        raise BlueskyError("Bluesky 직접 연결은 예약 발행을 아직 지원하지 않습니다. 「지금 발행」을 선택하거나 해외 통합 채널로 예약해 주세요.", 400)

    cfg = config or load_config()
    if not cfg.configured:
        raise BlueskyError("Bluesky 계정(Handle + App Password)이 아직 설정되지 않았습니다.", 400)

    preset = req.preset or "douyin"
    if req.output_variant_id:
        from backend.services.studio.publishing import output_variant_meta
        clip = output_variant_meta(req.project_id, req.output_variant_id)
        export = {"ok": True, "path": clip["video_path"], "preset": clip["strategy_id"], "warnings": clip["warnings"]}
    else:
        clip = load_clip_meta(req.project_id, req.clip_id)
        export = export_clip(ExportRequest(
            project_id=req.project_id, clip_id=req.clip_id, preset=preset,
            subtitles=req.subtitles, title_card=req.title_card,
        ))

    post_meta = clip.get("post") or {}
    if not req.description and post_meta:
        from backend.services.studio.publish_kit import caption_text
        req = replace(
            req,
            description=caption_text({"description": post_meta.get("description", ""), "tags": post_meta.get("tags", [])}) or None,
        )
    title = (req.title or post_meta.get("title") or clip.get("generated_title") or clip.get("title") or clip.get("outline") or f"Clip {req.clip_id}").strip()
    post_text = build_post_text(title, req.description)

    video_path = Path(export["path"])
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise BlueskyError(f"완성본이 없거나 비어 있습니다: {video_path}")

    http = session or requests.Session()
    auth = create_session(cfg.handle, cfg.app_password, pds_url=cfg.pds_url, session=http)
    service_token = _get_service_auth(http, auth["pds_url"], auth["access_jwt"])
    blob_ref = _upload_video_to_service(
        http,
        service_token,
        auth["did"],
        video_path,
        poll_interval_sec=poll_interval_sec,
        poll_timeout_sec=poll_timeout_sec,
    )

    is_landscape = str(export.get("preset") or "") in ("bilibili", "youtube_long", "x", "linkedin", "original")
    aspect_ratio = {"width": 16, "height": 9} if is_landscape else {"width": 9, "height": 16}

    created_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    record_body = {
        "repo": auth["did"],
        "collection": "app.bsky.feed.post",
        "record": {
            "$type": "app.bsky.feed.post",
            "text": post_text,
            "createdAt": created_at,
            "embed": {
                "$type": "app.bsky.embed.video",
                "video": blob_ref,
                "aspectRatio": aspect_ratio,
            },
        },
    }
    post_resp = http.post(
        f"{auth['pds_url']}/xrpc/com.atproto.repo.createRecord",
        headers={
            "Authorization": f"Bearer {auth['access_jwt']}",
            "Content-Type": "application/json",
            "User-Agent": _user_agent(),
        },
        json=record_body,
        timeout=30,
    )
    created = _raise_for_response(post_resp, "Bluesky 게시물 발행")
    uri = str(created.get("uri") or "")
    rkey = uri.rsplit("/", 1)[-1] if "/" in uri else str(uuid.uuid4())
    post_url = f"https://bsky.app/profile/{auth['handle']}/post/{rkey}"
    request_id = f"bluesky_{rkey}"

    results = [{
        "platform": "bluesky",
        "success": True,
        "status": "completed",
        "url": post_url,
        "message": None,
        "error": None,
        "skipped": False,
        "fallback_to_inbox": False,
    }]
    record = {
        "request_id": request_id,
        "provider": "bluesky",
        "uri": uri,
        "cid": created.get("cid"),
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": ["bluesky"],
        "user": auth["handle"],
        "title": title,
        "preset": export.get("preset", preset),
        "path": str(video_path),
        **({"output_variant_id": req.output_variant_id, "strategy_id": clip["strategy_id"]} if req.output_variant_id else {}),
        **({"studio_job_id": clip["studio_job_id"], "revision": clip["revision"]} if clip.get("source_type") == "studio" else {}),
        "scheduled_date": None,
        "submitted_at": datetime.now(UTC).isoformat(),
        "status": "completed",
        "results": results,
    }
    record_warning: str | None = None
    try:
        _write_record(req.project_id, record)
    except OSError as exc:
        logger.warning("Bluesky 발행됨(%s), 그러나 로컬 기록 저장 실패: %s", post_url, exc)
        record_warning = f"Bluesky 발행됨({post_url}), 그러나 로컬 기록 저장 실패: {exc}. 중복 제출하지 마세요."
    out = {
        "ok": True,
        "provider": "bluesky",
        "request_id": request_id,
        "uri": uri,
        "url": post_url,
        "handle": auth["handle"],
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": ["bluesky"],
        "title": title,
        "status": "completed",
        "results": results,
    }
    if record_warning:
        out["warning"] = record_warning
    return out


_job_store = PublishJobStore(subdir="publish_jobs", file_prefix="bluesky_", provider="bluesky")
_jobs = _job_store.jobs
_jobs_lock = _job_store.lock
_remember_job = _job_store.remember
_read_job = _job_store.read


def start_publish(req: BlueskyPublishRequest) -> dict[str, Any]:
    return _job_store.start(req, _run_job, _remember_job, "bluesky-publish")


def _run_job(job_id: str, req: BlueskyPublishRequest) -> None:
    job = _read_job(job_id) or {"job_id": job_id, "provider": "bluesky", "project_id": req.project_id, "clip_id": req.clip_id}
    try:
        job.update(status="running", stage="export")
        _remember_job(job)
        result = publish_clip(req)
        job.update(
            status="completed",
            stage="completed",
            request_id=result["request_id"],
            url=result["url"],
            results=result["results"],
            result=result,
        )
        if result.get("warning"):
            job["warning"] = result["warning"]
        _remember_job(job, suppress_disk_error=True)
    except Exception as exc:
        logger.exception("Bluesky 발행 실패")
        job.update(status="failed", error=str(exc)[:500])
        _remember_job(job, suppress_disk_error=True)


def get_publish_job(job_id: str) -> dict[str, Any] | None:
    job, _ = _job_store.get_with_restart_guard(job_id, _read_job, _remember_job, suppress_disk_error=True)
    return job
