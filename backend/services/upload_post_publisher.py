"""
이 PC에서 렌더링한 완성 영상을 Upload-Post에 넘겨 TikTok / Instagram / YouTube 등에 게시합니다.

이 클라이언트는 2026-09 공개 문서를 기준으로 다시 작성했으며, 외부 PR의 파싱 세부 사항은 따르지 않습니다.
https://docs.upload-post.com/api/upload-video
https://docs.upload-post.com/api/upload-status
https://docs.upload-post.com/api/user-profiles

온라인 확인(잘못된 key): 아래 네 주소 모두 HTTP 401과 본문 {"success": false, "message": "Invalid API key"}를 반환합니다.
인증 헤더는 `Authorization: Apikey <key>`입니다.

    POST https://api.upload-post.com/api/upload
    GET  https://api.upload-post.com/api/uploadposts/me
    GET  https://api.upload-post.com/api/uploadposts/users
    GET  https://api.upload-post.com/api/uploadposts/status

영상 처리는 계속 로컬에서 합니다. 완성 영상 mp4만 업로드됩니다. Bilibili 투고는 여기를 거치지 않습니다.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import requests

from backend.services.platform_strategy import default_strategy_for_transport
from backend.services.publish_common import (
    PublishJobStore,
    clear_secret_json,
    publisher_user_agent,
    read_secret_json,
    write_secret_json,
)

logger = logging.getLogger(__name__)

DEFAULT_API_BASE = "https://api.upload-post.com"
CONFIG_FILENAME = "upload_post.json"
YOUTUBE_TITLE_LIMIT = 100

# OpenAPI VideoPlatformEnum（docs.upload-post.com/openapi.json）。
# reddit은 열거형에 있지만 업로드 페이지에 platform[]=reddit이 항상 503 reddit_unavailable이라고 적혀 있어 선택 목록에 넣지 않습니다.
# 업로드 페이지 예시에는 여전히 twitter / mastodon / wordpress가 적혀 있지만, 스키마에서 X의 값은 x이고 뒤의 둘은 영상 열거형에 없으므로 보내지 않습니다.
PLATFORMS: list[str] = [
    "tiktok", "instagram", "youtube", "facebook", "linkedin", "x", "threads",
    "pinterest", "bluesky", "discord", "telegram", "google_business",
]
_RESERVED_FORM_FIELDS = {"user", "platform[]", "platform", "video", "async_upload", "request_id", "external_id"}
FINAL_STATUSES = {"completed", "failed", "not_found"}
STATUS_REQUEST_TIMEOUT = 30.0
UPLOAD_CONNECT_TIMEOUT = 30.0
UPLOAD_WRITE_TIMEOUT = 900.0
UPLOAD_READ_TIMEOUT = 900.0
UPLOAD_POOL_TIMEOUT = 30.0
_ACCOUNT_NAME_FIELDS = ("display_name", "username", "handle")


def _upload_timeout() -> httpx.Timeout:
    """Use independent connect/write/read/pool budgets so slow uploads never hit connect timeout (#977)."""
    return httpx.Timeout(
        connect=UPLOAD_CONNECT_TIMEOUT,
        write=UPLOAD_WRITE_TIMEOUT,
        read=UPLOAD_READ_TIMEOUT,
        pool=UPLOAD_POOL_TIMEOUT,
    )


class UploadPostError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, payload: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


@dataclass
class UploadPostConfig:
    api_key: str = ""
    user: str = ""
    base_url: str = DEFAULT_API_BASE
    source: str = "none"  # env / file / none / cli

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def masked_key(self) -> str:
        return mask_key(self.api_key)


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}…{key[-4:]}"


def config_path() -> Path:
    from backend.core.path_utils import get_data_directory
    return get_data_directory() / CONFIG_FILENAME


def load_config() -> UploadPostConfig:
    """환경 변수가 데이터 폴더의 upload_post.json보다 우선합니다. user도 환경 변수가 우선입니다."""
    base_url = (os.getenv("UPLOAD_POST_API_BASE") or DEFAULT_API_BASE).rstrip("/")
    env_key = (os.getenv("UPLOAD_POST_API_KEY") or "").strip()
    env_user = (os.getenv("UPLOAD_POST_USER") or "").strip()
    data = read_secret_json(config_path())
    file_key = str(data.get("api_key") or "").strip()
    file_user = str(data.get("user") or "").strip()
    if data.get("base_url") and not os.getenv("UPLOAD_POST_API_BASE"):
        base_url = str(data["base_url"]).rstrip("/")
    user = env_user or file_user
    if env_key:
        return UploadPostConfig(api_key=env_key, user=user, base_url=base_url, source="env")
    if file_key:
        return UploadPostConfig(api_key=file_key, user=user, base_url=base_url, source="file")
    return UploadPostConfig(user=user, base_url=base_url, source="none")


def save_config(api_key: str | None = None, user: str | None = None) -> UploadPostConfig:
    """upload_post.json에 기록합니다. None을 넘긴 필드는 기존 값을 유지합니다. 권한은 0600입니다."""
    current = read_secret_json(config_path())
    if api_key is not None:
        current["api_key"] = api_key.strip()
    if user is not None:
        current["user"] = user.strip()
    write_secret_json(config_path(), current)
    return load_config()


def clear_config() -> None:
    clear_secret_json(config_path())


def _headers(config: UploadPostConfig) -> dict[str, str]:
    return {"Authorization": f"Apikey {config.api_key}", "User-Agent": publisher_user_agent()}


def _require(config: UploadPostConfig | None) -> UploadPostConfig:
    cfg = config or load_config()
    if not cfg.configured:
        raise UploadPostError(
            "Upload-Post API Key가 설정되지 않았습니다. 환경 변수 UPLOAD_POST_API_KEY를 설정하거나 "
            "`autoclip publish --api-key <key> --user <profile> --save`를 실행해 주세요. "
            "Key는 https://app.upload-post.com/api-keys 에서 발급합니다."
        )
    return cfg


def _payload_message(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    msg = payload.get("message") or payload.get("error") or payload.get("detail")
    if isinstance(msg, dict):
        msg = msg.get("message") or json.dumps(msg, ensure_ascii=False)
    return str(msg) if msg else None


def _raise_for_response(resp: Any, what: str) -> dict[str, Any]:
    try:
        payload = resp.json()
    except ValueError:
        payload = {"raw": (resp.text or "")[:500]}
    if resp.status_code < 200 or resp.status_code >= 300:
        msg = _payload_message(payload)
        if resp.status_code == 401:
            msg = msg or "API Key가 올바르지 않거나 만료되었습니다"
        raise UploadPostError(f"{what} 실패(HTTP {resp.status_code}): {msg or payload}", resp.status_code, payload)
    if isinstance(payload, dict) and payload.get("success") is False:
        raise UploadPostError(
            f"{what} 실패: {_payload_message(payload) or payload}",
            resp.status_code,
            payload,
        )
    return payload if isinstance(payload, dict) else {"data": payload}


def verify_api_key(config: UploadPostConfig | None = None, session: requests.Session | None = None) -> dict[str, Any]:
    """GET /api/uploadposts/me. 잘못된 key이면 서버가 401과 message=Invalid API key를 반환합니다."""
    cfg = _require(config)
    resp = (session or requests.Session()).get(
        f"{cfg.base_url}/api/uploadposts/me", headers=_headers(cfg), timeout=30,
    )
    data = _raise_for_response(resp, "API Key 확인")
    return {"ok": True, "email": data.get("email"), "plan": data.get("plan")}


def split_social_accounts(accounts: Any) -> tuple[list[str], list[str]]:
    """연결된 플랫폼과, 토큰이 만료되어 다시 연결해야 하는 플랫폼입니다.

    문서: social_accounts의 값이 display_name / username / handle을 가진 객체여야 연결된 것으로 봅니다.
    빈 문자열, null, 빈 객체는 자리 표시일 뿐입니다. reauth_required=true이면 게시할 수 없습니다.
    """
    connected: list[str] = []
    reconnect: list[str] = []
    if not isinstance(accounts, dict):
        return connected, reconnect
    for platform, info in accounts.items():
        if not isinstance(info, dict):
            continue
        named = any(isinstance(info.get(key), str) and str(info.get(key)).strip() for key in _ACCOUNT_NAME_FIELDS)
        if not named:
            continue
        if info.get("reauth_required") is True:
            reconnect.append(str(platform))
        else:
            connected.append(str(platform))
    return sorted(connected), sorted(reconnect)


def list_profiles(config: UploadPostConfig | None = None, session: requests.Session | None = None) -> list[dict[str, Any]]:
    """GET /api/uploadposts/users."""
    cfg = _require(config)
    resp = (session or requests.Session()).get(
        f"{cfg.base_url}/api/uploadposts/users", headers=_headers(cfg), timeout=30,
    )
    data = _raise_for_response(resp, "profile 목록 조회")
    out: list[dict[str, Any]] = []
    for profile in data.get("profiles") or []:
        if not isinstance(profile, dict):
            continue
        connected, reconnect = split_social_accounts(profile.get("social_accounts"))
        out.append({
            "username": profile.get("username"),
            "connected_platforms": connected,
            "reconnect_platforms": reconnect,
            "created_at": profile.get("created_at"),
        })
    return out


@dataclass
class PublishRequest:
    project_id: str
    clip_id: str
    platforms: Sequence[str]
    user: str | None = None
    preset: str | None = None
    output_variant_id: str | None = None
    title: str | None = None
    description: str | None = None
    subtitles: bool = True
    title_card: bool = True
    scheduled_date: str | None = None
    timezone: str | None = None
    visibility: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


PRIVATE_CAPABLE_PLATFORMS = frozenset({"youtube", "tiktok"})
PRIVATE_UNSUPPORTED_ERROR_CODE = "private_publish_unsupported"


def _private_unsupported_message(unsupported: list[str]) -> str:
    names = ", ".join(unsupported)
    return (
        f"{names}은(는) 비공개 게시(나만 보기)를 지원하지 않습니다. 영상이 실수로 공개되지 않도록 "
        f"이번 제출을 차단했습니다. 먼저 {names} 선택을 해제하거나 「공개」로 명확히 바꾼 뒤 게시해 주세요."
    )


def is_private_request(visibility: str | None = None, extra: dict[str, Any] | None = None) -> bool:
    """True when the caller requested private ('나만 보기') delivery via visibility or platform extra fields."""
    if str(visibility or "").strip().lower() == "private":
        return True
    if not isinstance(extra, dict):
        return False
    if str(extra.get("privacy") or extra.get("visibility") or "").strip().lower() == "private":
        return True
    if str(extra.get("privacyStatus") or "").strip().lower() == "private":
        return True
    if str(extra.get("privacy_level") or "").strip().upper() == "SELF_ONLY":
        return True
    return False


def validate_privacy_targets(
    platforms: Sequence[str],
    *,
    visibility: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Fail-closed guard: block any private Upload-Post submission targeting platforms without private support."""
    if not is_private_request(visibility, extra):
        return
    normalized = normalize_platforms(platforms)
    unsupported = [p for p in normalized if p not in PRIVATE_CAPABLE_PLATFORMS]
    if unsupported:
        msg = _private_unsupported_message(unsupported)
        raise UploadPostError(
            msg,
            status_code=400,
            payload={
                "code": PRIVATE_UNSUPPORTED_ERROR_CODE,
                "message": msg,
                "unsupported_platforms": unsupported,
            },
        )


def normalize_platforms(platforms: Sequence[str]) -> list[str]:
    seen: list[str] = []
    for raw in platforms:
        for part in str(raw).replace(";", ",").split(","):
            name = part.strip().lower()
            if not name:
                continue
            if name == "twitter":
                name = "x"
            if name == "reddit":
                raise ValueError("현재 Reddit에는 영상을 게시할 수 없습니다. Upload-Post가 reddit_unavailable을 반환합니다")
            if name not in PLATFORMS:
                raise ValueError(f"지원하지 않는 플랫폼: {name}(선택 가능: {', '.join(PLATFORMS)})")
            if name not in seen:
                seen.append(name)
    if not seen:
        raise ValueError("플랫폼을 하나 이상 지정해야 합니다")
    return seen


def pick_preset(platforms: Sequence[str]) -> str:
    """Compatibility default for legacy publish requests without strategy intent."""
    strategy = default_strategy_for_transport(platforms)
    return "shorts" if strategy.id == "youtube_shorts" else strategy.id


def records_dir(project_id: str) -> Path:
    from backend.core.path_utils import get_project_directory
    directory = get_project_directory(project_id) / "output" / "publish"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _write_record(project_id: str, record: dict[str, Any]) -> Path:
    path = records_dir(project_id) / f"{record['request_id']}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def cancel_scheduled(job_id: str, config: UploadPostConfig | None = None,
                     session: requests.Session | None = None) -> dict[str, Any]:
    """DELETE /api/uploadposts/schedule/{job_id}. 아직 게시되지 않은 예약만 취소합니다."""
    cfg = _require(config)
    resp = (session or requests.Session()).delete(
        f"{cfg.base_url}/api/uploadposts/schedule/{job_id}",
        headers=_headers(cfg),
        timeout=30,
    )
    _raise_for_response(resp, "예약 취소")
    return {"ok": True, "job_id": job_id}


def cancel_record(project_id: str, request_id: str, config: UploadPostConfig | None = None,
                  session: requests.Session | None = None) -> dict[str, Any]:
    path = records_dir(project_id) / f"{request_id}.json"
    if not path.exists():
        raise UploadPostError("이 게시 기록이 없습니다", 404)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise UploadPostError(f"이 게시 기록을 읽을 수 없습니다: {e}") from e
    if not isinstance(record, dict):
        raise UploadPostError("게시 기록이 손상되었습니다")
    if record.get("provider") == "bilibili":
        from backend.services.bilibili_publisher import cancel_record as cancel_bilibili
        return cancel_bilibili(project_id, request_id, session=session)
    if record.get("provider") == "zernio":
        if record.get("status") == "cancelled":
            return {"ok": True, "request_id": request_id, "status": "cancelled"}
        if record.get("status") != "scheduled":
            raise UploadPostError("아직 게시되지 않은 예약만 취소할 수 있습니다")
        post_id = str(record.get("post_id") or "").strip()
        if not post_id:
            raise UploadPostError("이 예약에는 원격 번호가 없어 취소할 수 없습니다")
        from backend.services.zernio_publisher import cancel_post as cancel_zernio
        cancel_zernio(
            post_id,
            session=session,
            expected_key_hash=record.get("api_key_hash") or None,
        )
        record["status"] = "cancelled"
        record["cancelled_at"] = datetime.now(timezone.utc).isoformat()
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "request_id": request_id, "status": "cancelled"}
    if record.get("status") != "scheduled":
        raise UploadPostError("아직 게시되지 않은 예약만 취소할 수 있습니다")
    job_id = str(record.get("job_id") or "").strip()
    if not job_id:
        raise UploadPostError("이 예약에는 원격 번호가 없어 취소할 수 없습니다")
    cancel_scheduled(job_id, config=config, session=session)
    record["status"] = "cancelled"
    record["cancelled_at"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "request_id": request_id, "status": "cancelled"}


def list_records(project_id: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path in records_dir(project_id).glob("*.json"):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    out.sort(key=lambda record: record.get("submitted_at") or "", reverse=True)
    return out


def _form_value(value: Any) -> Any:
    if value is True:
        return "true"
    if value is False:
        return "false"
    return value


def build_form(req: PublishRequest, platforms: list[str], user: str, title: str, request_id: str) -> dict[str, Any]:
    """multipart 필드입니다(영상 파일 제외). platform[]은 list로 넘기면 requests가 반복 필드로 인코딩합니다."""
    form: dict[str, Any] = {
        "user": user,
        "platform[]": list(platforms),
        "title": title,
        "async_upload": "true",
        "request_id": request_id,
        "external_id": f"autoclip:{req.project_id}:{req.clip_id}"[:255],
    }
    if req.description:
        form["description"] = req.description
    if req.scheduled_date:
        form["scheduled_date"] = req.scheduled_date
        if req.timezone:
            form["timezone"] = req.timezone
    # YouTube 제목 상한은 100자입니다. 넘으면 youtube_title만 줄이고 다른 플랫폼은 전체 제목을 그대로 씁니다.
    if "youtube" in platforms and len(title) > YOUTUBE_TITLE_LIMIT and "youtube_title" not in (req.extra or {}):
        form["youtube_title"] = title[:YOUTUBE_TITLE_LIMIT].rstrip()
    if is_private_request(req.visibility, req.extra):
        if "youtube" in platforms and "privacyStatus" not in (req.extra or {}):
            form["privacyStatus"] = "private"
        if "tiktok" in platforms and "privacy_level" not in (req.extra or {}):
            form["privacy_level"] = "SELF_ONLY"
    for key, value in (req.extra or {}).items():
        if key in _RESERVED_FORM_FIELDS or value is None or key in form:
            continue
        form[key] = _form_value(value)
    return form


def publish_clip(req: PublishRequest, config: UploadPostConfig | None = None,
                 session: requests.Session | None = None) -> dict[str, Any]:
    """완성 영상을 내보내고(캐시에 있으면 다시 렌더링하지 않음) → POST /api/upload(async_upload=true) → request_id를 반환합니다."""
    from backend.services.publish_export import ExportRequest, export_clip, load_clip_meta

    platforms = normalize_platforms(req.platforms)
    validate_privacy_targets(platforms, visibility=req.visibility, extra=req.extra)
    cfg = _require(config)
    user = (req.user or cfg.user or "").strip()
    if not user:
        raise UploadPostError(
            "Upload-Post profile이 지정되지 않았습니다. user=…를 넘기거나 UPLOAD_POST_USER / `autoclip publish --user <profile> --save`를 설정해 주세요."
            "profile은 https://app.upload-post.com/manage-users 에서 만들고 소셜 계정을 연결합니다."
        )
    preset = req.preset or pick_preset(platforms)
    if req.output_variant_id:
        from backend.services.platform_strategy import incompatible_transport_platforms
        from backend.services.studio.publishing import output_variant_meta
        clip = output_variant_meta(req.project_id, req.output_variant_id)
        blocked = incompatible_transport_platforms(clip['strategy_id'], platforms)
        if blocked:
            raise UploadPostError(f"가로 완성 영상은 {', '.join(blocked)}에 게시할 수 없습니다. 세로 버전을 선택해 주세요")
        export = {'ok': True, 'path': clip['video_path'], 'preset': clip['strategy_id'], 'warnings': clip['warnings']}
    else:
        clip = load_clip_meta(req.project_id, req.clip_id)
        export = export_clip(ExportRequest(
            project_id=req.project_id, clip_id=req.clip_id, preset=preset,
            subtitles=req.subtitles, title_card=req.title_card,
        ))
    post = clip.get("post") or {}
    if not req.description and post:
        # The output's publish kit: description plus hashtags, written for this platform.
        from dataclasses import replace
        from backend.services.studio.publish_kit import caption_text
        req = replace(req, description=caption_text({"description": post.get("description", ""), "tags": post.get("tags", [])}) or None)
    title = (req.title or post.get("title") or clip.get("generated_title") or clip.get("title") or clip.get("outline") or f"클립 {req.clip_id}").strip()
    if not title:
        title = f"클립 {req.clip_id}"
    if clip.get("strategy_id"):
        from backend.services.platform_strategy import platform_strategy
        from backend.services.studio.packaging import foreign_for
        audience = clip.get("audience_language") or platform_strategy(clip["strategy_id"]).audience_language
        if audience == "en" and foreign_for("en", title):
            # Never post a foreign-script title to an English-target platform; the publish page asks for one.
            raise UploadPostError("이 플랫폼의 제목은 영어여야 합니다. 게시 페이지에서 영어 제목을 입력한 뒤 게시해 주세요")

    video_path = Path(export["path"])
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise UploadPostError(f"완성 영상이 없거나 비어 있습니다: {video_path}")

    request_id = str(uuid.uuid4())
    form = build_form(req, platforms, user, title, request_id)
    headers = _headers(cfg)
    headers["Idempotency-Key"] = request_id

    logger.info("Upload-Post 제출: clip=%s platforms=%s user=%s preset=%s file=%s",
                req.clip_id, platforms, user, preset, video_path.name)
    upload_url = f"{cfg.base_url}/api/upload"
    with video_path.open("rb") as handle:
        files = {"video": (video_path.name, handle, "video/mp4")}
        if session is not None:
            resp = session.post(
                upload_url,
                headers=headers,
                data=form,
                files=files,
                timeout=(UPLOAD_CONNECT_TIMEOUT, UPLOAD_READ_TIMEOUT),
            )
        else:
            # requests/urllib3 reuses connect_timeout for the entire sendall() upload body (#977).
            # httpx streams the file handle in chunks and applies write_timeout per socket write.
            try:
                with httpx.Client(timeout=_upload_timeout(), follow_redirects=False) as client:
                    resp = client.post(
                        upload_url,
                        headers=headers,
                        data=form,
                        files=files,
                    )
            except httpx.ReadTimeout as error:
                raise UploadPostError("Upload-Post 응답 대기 시간이 초과되었습니다. 영상이 이미 제출되었을 수 있으니 게시 기록을 먼저 확인한 뒤 재시도 여부를 결정해 주세요") from error
            except httpx.TimeoutException as error:
                raise UploadPostError("완성 영상 업로드 시간이 초과되었습니다. 네트워크 연결을 확인한 뒤 다시 시도해 주세요") from error
            except httpx.RequestError as error:
                raise UploadPostError(f"완성 영상 업로드 실패({type(error).__name__})") from error
    data = _raise_for_response(resp, "게시 제출")
    record = {
        "request_id": data.get("request_id") or request_id,
        "job_id": data.get("job_id"),
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": platforms,
        "user": user,
        "title": title,
        "preset": export.get("preset", preset),
        "path": str(video_path),
        **({'output_variant_id': req.output_variant_id, 'strategy_id': clip['strategy_id']} if req.output_variant_id else {}),
        **({"studio_job_id": clip["studio_job_id"], "revision": clip["revision"]} if clip.get("source_type") == "studio" else {}),
        "scheduled_date": req.scheduled_date,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "http_status": resp.status_code,
        "status": "scheduled" if req.scheduled_date else "submitted",
        "response": data,
    }
    _write_record(req.project_id, record)
    return {
        "ok": True,
        "request_id": record["request_id"],
        "job_id": record["job_id"],
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": platforms,
        "user": user,
        "title": title,
        "preset": export.get("preset", preset),
        "path": str(video_path),
        **({'output_variant_id': req.output_variant_id, 'strategy_id': clip['strategy_id']} if req.output_variant_id else {}),
        **({"studio_job_id": clip["studio_job_id"], "revision": clip["revision"]} if clip.get("source_type") == "studio" else {}),
        "export_warnings": export.get("warnings") or [],
        "status": record["status"],
        "hint": "get_status(request_id)로 플랫폼별 결과를 확인하세요. 처리 중에는 약 10초마다 조회하세요.",
    }


def _http_url(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return value
    return None


def _parse_results(rows: Any) -> list[dict[str, Any]]:
    results = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        raw_url = row.get("url") or row.get("post_url")
        url = _http_url(raw_url)
        message = row.get("message") or (raw_url if raw_url and not url else None)
        results.append({
            "platform": row.get("platform"),
            "success": bool(row.get("success")),
            "status": row.get("status") or ("completed" if row.get("success") else "failed"),
            "url": url,
            "message": message,
            "error": row.get("error"),
            "skipped": bool(row.get("skipped")) or row.get("status") == "skipped",
            "fallback_to_inbox": bool(row.get("fallback_to_inbox")),
        })
    return results


def get_status(request_id: str | None = None, job_id: str | None = None,
               config: UploadPostConfig | None = None, session: requests.Session | None = None,
               project_id: str | None = None, *, timeout_sec: float = STATUS_REQUEST_TIMEOUT) -> dict[str, Any]:
    """GET /api/uploadposts/status. 최종 상태는 completed / failed / not_found입니다."""
    if not request_id and not job_id:
        raise ValueError("request_id 또는 job_id 중 하나는 필수입니다")
    cfg = _require(config)
    params = {"request_id": request_id} if request_id else {"job_id": job_id}
    resp = (session or requests.Session()).get(
        f"{cfg.base_url}/api/uploadposts/status", params=params, headers=_headers(cfg), timeout=timeout_sec,
    )
    if resp.status_code == 404:
        return {
            "ok": False, "request_id": request_id, "job_id": job_id, "status": "not_found", "final": True,
            "results": [], "message": "Upload-Post에 이 요청이 없습니다(id가 틀렸거나 이 API Key로 제출한 것이 아닙니다)",
        }
    data = _raise_for_response(resp, "게시 상태 조회")
    results = _parse_results(data.get("results"))
    status = data.get("status") or "pending"
    out = {
        "ok": status != "failed",
        "request_id": data.get("request_id") or request_id,
        "job_id": data.get("job_id") or job_id,
        "status": status,
        "final": status in FINAL_STATUSES,
        "completed": data.get("completed"),
        "total": data.get("total"),
        "results": results,
        "message": data.get("message"),
        "last_update": data.get("last_update"),
    }
    if project_id and request_id:
        path = records_dir(project_id) / f"{request_id}.json"
        if path.exists():
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                record.update(status=status, results=results, last_update=out["last_update"])
                path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
            except (OSError, ValueError):
                pass
    return out


def wait_for_status(request_id: str, timeout_sec: float = 600, poll_sec: float = 10,
                    config: UploadPostConfig | None = None, project_id: str | None = None,
                    on_update=None) -> dict[str, Any]:
    """문서에서는 processing 단계에서 약 10초마다 조회하고, 최종 상태가 되면 멈추라고 권장합니다."""
    deadline = time.monotonic() + timeout_sec
    last = None
    while True:
        remaining = deadline - time.monotonic()
        if last is not None and remaining <= 0:
            return last
        # A zero wait budget still allows a single status lookup.
        request_timeout = min(STATUS_REQUEST_TIMEOUT, remaining) if remaining > 0 else STATUS_REQUEST_TIMEOUT
        try:
            last = get_status(request_id, config=config, project_id=project_id, timeout_sec=request_timeout)
        except requests.Timeout as error:
            if last is not None and request_timeout < STATUS_REQUEST_TIMEOUT:
                return last
            raise UploadPostError("게시 상태 조회 시간이 초과되었습니다") from error
        except requests.RequestException as error:
            raise UploadPostError(f"게시 상태 조회 실패({type(error).__name__})") from error
        if on_update:
            on_update(last)
        remaining = deadline - time.monotonic()
        if last.get("final") or remaining <= 0:
            return last
        time.sleep(min(poll_sec, remaining))


_job_store = PublishJobStore(subdir="publish_jobs")
_jobs = _job_store.jobs
_jobs_lock = _job_store.lock
_remember_job = _job_store.remember
_read_job = _job_store.read


def start_publish(req: PublishRequest) -> dict[str, Any]:
    platforms = normalize_platforms(req.platforms)
    validate_privacy_targets(platforms, visibility=req.visibility, extra=req.extra)
    return _job_store.start(req, _run_job, _remember_job, "publish")


def _run_job(job_id: str, req: PublishRequest) -> None:
    job = _read_job(job_id) or {"job_id": job_id, "project_id": req.project_id, "clip_id": req.clip_id}
    job.update(status="running", stage="export")
    _remember_job(job)
    try:
        result = publish_clip(req)
        job.update(status="submitted", stage="submitted", request_id=result["request_id"], result=result)
    except Exception as exc:
        logger.exception("Upload-Post 게시 실패")
        job.update(status="failed", error=str(exc)[:500])
    _remember_job(job)


def get_publish_job(job_id: str, refresh_remote: bool = True) -> dict[str, Any] | None:
    job, interrupted = _job_store.get_with_restart_guard(job_id, _read_job, _remember_job)
    if not job or interrupted:
        return job
    if refresh_remote and job.get("status") == "submitted" and job.get("request_id"):
        try:
            job["remote"] = get_status(job["request_id"], project_id=job.get("project_id"))
        except Exception as exc:  # noqa: BLE001
            job["remote"] = {"ok": False, "status": "unknown", "message": str(exc)[:300]}
    return job
