"""
해외 다중 플랫폼 통합 게시 게이트웨이 — Zernio (getlate.dev).

무료 플랜에는 소셜 계정 2개(TikTok 포함)가 포함되며, 단일 API Key로 통합 REST API를 통해
YouTube / TikTok / Instagram / X / LinkedIn / Threads / Bluesky 등에 배포합니다.

인터페이스 규약(https://zernio.com/api/v1, Authorization: Bearer <key>):
    GET    /accounts        연결된 해외 계정과 accountId 조회
    POST   /media/presign   직접 업로드용 사전 서명 URL 요청(uploadUrl / publicUrl)
    PUT    <uploadUrl>      로컬 mp4를 직접 업로드(Authorization 헤더 없음)
    POST   /posts           즉시 게시(publishNow=true) 또는 예약 게시(scheduledFor)
    GET    /posts/{id}      플랫폼별 최종 상태와 링크 조회
    DELETE /posts/{id}      예약된 작업 취소

영상 편집은 계속 로컬에서 이루어지며 완성 영상 mp4만 업로드합니다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

from backend.services.platform_strategy import default_strategy_for_transport
from backend.services.publish_common import (
    PublishJobStore,
    clear_secret_json,
    read_secret_json,
    write_secret_json,
)
from backend.services.upload_post_publisher import (
    _write_record,
    mask_key,
    pick_preset,
)

logger = logging.getLogger(__name__)

DEFAULT_API_BASE = "https://zernio.com/api/v1"
CONFIG_FILENAME = "zernio.json"
YOUTUBE_TITLE_LIMIT = 100
MAX_PRESIGNED_SCHEDULE_WINDOW = timedelta(days=6, hours=23)

PLATFORMS: list[str] = [
    "youtube", "tiktok", "instagram", "x", "linkedin", "threads", "bluesky",
    "facebook", "pinterest",
]

# Zernio / 플랫폼 자체가 「나만 보기(private)」를 지원하는 대상 집합이며, 나머지 플랫폼은 게시하면 곧바로 공개됨
PRIVATE_SUPPORTED_PLATFORMS: frozenset[str] = frozenset({"youtube", "tiktok"})

_PLATFORM_ALIASES: dict[str, str] = {
    "twitter": "x",
    "x.com": "x",
    "yt": "youtube",
    "youtube_shorts": "youtube",
    "youtube_long": "youtube",
    "ig": "instagram",
    "instagram_reels": "instagram",
    "bsky": "bluesky",
}

# Zernio POST /posts 플랫폼 열거형은 X를 "twitter"로 부름
_OUTBOUND_PLATFORM_MAP: dict[str, str] = {
    "x": "twitter",
}

_FINAL_POST_STATUSES = {"published", "completed", "failed", "partial", "cancelled", "not_found"}


class ZernioError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None, payload: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


@dataclass
class ZernioConfig:
    api_key: str = ""
    base_url: str = DEFAULT_API_BASE
    source: str = "none"  # env / file / none

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def masked_key(self) -> str:
        return mask_key(self.api_key)

    def key_fingerprint(self) -> str:
        if not self.api_key:
            return ""
        return hashlib.sha256(self.api_key.encode("utf-8")).hexdigest()[:12]

    def public(self) -> dict[str, Any]:
        return {
            "configured": self.configured,
            "source": self.source,
            "api_key_masked": self.masked_key(),
            "base_url": self.base_url,
            "platforms": list(PLATFORMS),
        }


def config_path() -> Path:
    from backend.core.path_utils import get_data_directory
    return get_data_directory() / CONFIG_FILENAME


def _validate_base_url(url: str, *, strict: bool = False) -> str:
    cleaned = (url or DEFAULT_API_BASE).strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        if strict:
            raise ZernioError("Zernio API 주소는 HTTPS 프로토콜을 써야 하며, 키를 평문으로 전송할 수 없습니다.", 400)
        return ""
    return cleaned


def load_config() -> ZernioConfig:
    """환경 변수(ZERNIO_API_KEY / LATE_API_KEY)가 로컬 zernio.json보다 우선합니다."""
    env_base = (os.getenv("ZERNIO_API_BASE") or os.getenv("LATE_API_BASE") or "").strip()
    env_key = (os.getenv("ZERNIO_API_KEY") or os.getenv("LATE_API_KEY") or "").strip()
    data = read_secret_json(config_path())
    file_key = str(data.get("api_key") or "").strip()
    file_base = str(data.get("base_url") or "").strip()
    if env_key:
        return ZernioConfig(api_key=env_key, base_url=(env_base or DEFAULT_API_BASE).rstrip("/"), source="env")
    if file_key:
        return ZernioConfig(api_key=file_key, base_url=(env_base or file_base or DEFAULT_API_BASE).rstrip("/"), source="file")
    return ZernioConfig(base_url=(env_base or DEFAULT_API_BASE).rstrip("/"), source="none")


def save_config(api_key: str) -> ZernioConfig:
    """Zernio API Key를 zernio.json에 저장합니다(권한 0600)."""
    cleaned = api_key.strip()
    if not cleaned:
        raise ZernioError("API Key는 비어 있을 수 없습니다", 400)
    current = read_secret_json(config_path())
    current["api_key"] = cleaned
    write_secret_json(config_path(), current)
    return load_config()


def clear_config() -> None:
    clear_secret_json(config_path())


def normalize_platform(raw: str) -> str:
    key = str(raw or "").strip().lower()
    return _PLATFORM_ALIASES.get(key, key)


def normalize_platforms(raw: Sequence[str]) -> list[str]:
    seen: list[str] = []
    for item in raw:
        for part in str(item).replace(";", ",").split(","):
            name = normalize_platform(part)
            if not name:
                continue
            if name not in PLATFORMS:
                raise ValueError(f"Zernio가 지원하지 않는 플랫폼: {name}(선택 가능: {', '.join(PLATFORMS)})")
            if name not in seen:
                seen.append(name)
    if not seen:
        raise ValueError("해외 게시 플랫폼을 하나 이상 지정해 주세요")
    return seen


def _headers(config: ZernioConfig) -> dict[str, str]:
    version = os.getenv("AUTOCLIP_APP_VERSION", "dev")
    return {
        "Authorization": f"Bearer {config.api_key}",
        "User-Agent": f"autoclip/{version} (+https://github.com/zhouxiaoka/autoclip)",
    }


def _require(config: ZernioConfig | None) -> ZernioConfig:
    cfg = config or load_config()
    if not cfg.configured:
        raise ZernioError(
            "Zernio API Key가 아직 설정되지 않았습니다. 게시 커넥터에 입력하거나 환경 변수 ZERNIO_API_KEY를 설정해 주세요.",
            400,
        )
    valid_base = _validate_base_url(cfg.base_url, strict=True)
    if valid_base != cfg.base_url:
        cfg = replace(cfg, base_url=valid_base)
    return cfg


def _extract_message(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    for key in ("message", "error", "detail"):
        val = payload.get(key)
        if isinstance(val, dict):
            nested = val.get("message") or val.get("error")
            if nested:
                return str(nested)
        elif val:
            return str(val)
    return None


def classify_zernio_error_code(status_code: int | None, message: str = "") -> str:
    """Map Zernio HTTP status / failure text to a canonical catalog error_code."""
    if status_code == 401:
        return "authentication"
    if status_code == 403:
        return "permission_denied"
    if status_code == 402:
        return "insufficient_quota"
    if status_code == 404:
        return "missing_resource"
    if status_code in (400, 409, 422):
        return "validation"
    if status_code == 429:
        return "rate_limited"
    if isinstance(status_code, int) and 500 <= status_code <= 599:
        return "http_5xx"
    lower = (message or "").lower()
    if any(tok in lower for tok in ("timeout", "timed out", "超时")):
        return "timeout"
    if any(tok in lower for tok in ("connection", "network", "dns", "连接", "网络")):
        return "network"
    if any(tok in lower for tok in ("unauthorized", "expired", "重新授权", "无效或已过期")):
        return "authentication"
    return "provider_error"


def _raise_for_response(resp: requests.Response, what: str) -> Any:
    try:
        payload = resp.json()
    except ValueError:
        payload = {"raw": (resp.text or "")[:500]}
    if resp.status_code >= 400:
        msg = _extract_message(payload)
        if resp.status_code == 401:
            detail = f"（{msg}）" if msg else ""
            msg = f"Zernio API Key가 올바르지 않거나 만료되었습니다{detail}. 「게시 설정 → Zernio」에서 API Key를 다시 입력하거나 계정을 다시 승인해 주세요."
        raise ZernioError(f"{what} 실패(HTTP {resp.status_code}): {msg or payload}", resp.status_code, payload)
    if isinstance(payload, dict) and payload.get("success") is False:
        raise ZernioError(f"{what} 실패: {_extract_message(payload) or payload}", resp.status_code, payload)
    return payload


def _extract_privacy_options(row: dict[str, Any]) -> list[str]:
    candidates = [
        row.get("privacy_level_options"),
        row.get("allowedPrivacyLevels"),
    ]
    for nested_key in ("creatorInfo", "creator_info", "metadata"):
        nested = row.get(nested_key)
        if isinstance(nested, dict):
            candidates.append(nested.get("privacy_level_options"))
            candidates.append(nested.get("allowedPrivacyLevels"))
    for raw in candidates:
        if isinstance(raw, list) and raw:
            opts = [str(item).strip() for item in raw if str(item).strip()]
            if opts:
                return opts
    return []


def _parse_accounts(payload: Any) -> list[dict[str, Any]]:
    raw_list: list[Any] = []
    if isinstance(payload, list):
        raw_list = payload
    elif isinstance(payload, dict):
        for key in ("accounts", "data", "items"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                raw_list = candidate
                break
    out: list[dict[str, Any]] = []
    for row in raw_list:
        if not isinstance(row, dict):
            continue
        account_id = str(row.get("_id") or row.get("id") or row.get("accountId") or "").strip()
        platform = normalize_platform(str(row.get("platform") or row.get("provider") or ""))
        if not account_id or not platform:
            continue
        username = str(
            row.get("username") or row.get("handle") or row.get("screenName") or ""
        ).strip()
        display_name = str(
            row.get("displayName") or row.get("display_name") or row.get("name") or username
        ).strip()
        status_str = str(row.get("status") or "").strip().lower()
        is_active = row.get("isActive")
        needs_reconnect = bool(
            row.get("reauthRequired")
            or row.get("needsReconnect")
            or status_str in ("expired", "disconnected", "error", "reconnect_required")
            or is_active is False
        )
        privacy_options = _extract_privacy_options(row)
        out.append({
            "account_id": account_id,
            "platform": platform,
            "username": username,
            "display_name": display_name or platform,
            "active": not needs_reconnect,
            "needs_reconnect": needs_reconnect,
            **({"privacy_options": privacy_options} if privacy_options else {}),
        })
    return out


def list_accounts(
    config: ZernioConfig | None = None,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """GET /accounts 연결된 모든 해외 소셜 계정을 조회합니다."""
    cfg = _require(config)
    resp = (session or requests.Session()).get(
        f"{cfg.base_url}/accounts",
        headers=_headers(cfg),
        timeout=30,
    )
    payload = _raise_for_response(resp, "Zernio 계정 목록 조회")
    return _parse_accounts(payload)


def verify_api_key(
    config: ZernioConfig | None = None,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """GET /accounts로 API Key를 확인하고, 연결된 해외 플랫폼 목록을 반환합니다."""
    accounts = list_accounts(config=config, session=session)
    connected = sorted({acc["platform"] for acc in accounts if acc["active"]})
    reconnect = sorted({acc["platform"] for acc in accounts if acc["needs_reconnect"]})
    return {
        "ok": True,
        "accounts": accounts,
        "connected_platforms": connected,
        "reconnect_platforms": reconnect,
    }


def _http_url(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return value
    return None


def _parse_post_results(payload: dict[str, Any], requested: Sequence[str] = ()) -> list[dict[str, Any]]:
    post = payload.get("post") if isinstance(payload.get("post"), dict) else payload
    raw_platforms = post.get("platforms") if isinstance(post.get("platforms"), list) else []
    results: list[dict[str, Any]] = []
    for row in raw_platforms:
        if not isinstance(row, dict):
            continue
        platform = normalize_platform(str(row.get("platform") or ""))
        if not platform:
            continue
        status = str(row.get("status") or "").strip().lower()
        url = _http_url(row.get("platformPostUrl") or row.get("postUrl") or row.get("url"))
        error = row.get("errorMessage") or row.get("error")
        success = status in ("published", "completed", "scheduled", "success") or (bool(url) and not error)
        if not status:
            status = "completed" if success else ("failed" if error else "pending")
        elif status == "published":
            status = "completed"
        results.append({
            "platform": platform,
            "success": success,
            "status": status,
            "url": url,
            "message": row.get("message"),
            "error": str(error) if error else None,
            "skipped": status == "skipped",
            "fallback_to_inbox": False,
        })
    if not results and requested:
        top_status = str(post.get("status") or "submitted").lower()
        ok = top_status in ("published", "completed", "scheduled")
        for p in requested:
            results.append({
                "platform": normalize_platform(p),
                "success": ok,
                "status": "completed" if top_status == "published" else top_status,
                "url": None,
                "message": None,
                "error": None,
                "skipped": False,
                "fallback_to_inbox": False,
            })
    return results


@dataclass
class ZernioPublishRequest:
    project_id: str
    clip_id: str
    platforms: Sequence[str]
    preset: str | None = None
    output_variant_id: str | None = None
    title: str | None = None
    description: str | None = None
    subtitles: bool = True
    title_card: bool = True
    scheduled_date: str | None = None
    timezone: str | None = None
    visibility: str = "private"
    tiktok_consent: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


def _validate_schedule_window(scheduled_date: str, tz_name: str | None) -> None:
    raw = scheduled_date.strip()
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ZernioError(f"예약 시간 형식이 올바르지 않습니다: {scheduled_date}", 400) from exc
    if dt.tzinfo is None:
        tz = UTC
        if tz_name:
            try:
                tz = ZoneInfo(tz_name)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ZernioError(f"알 수 없는 시간대: {tz_name}", 400) from exc
        dt = dt.replace(tzinfo=tz)
    now = datetime.now(UTC)
    target_utc = dt.astimezone(UTC)
    if target_utc <= now:
        raise ZernioError("예약 게시 시간은 현재 시간보다 늦어야 합니다.", 400)
    if target_utc - now > MAX_PRESIGNED_SCHEDULE_WINDOW:
        raise ZernioError(
            "Zernio 사전 서명 영상 임시 저장소의 유효 기간은 7일이므로, 예약 게시 시간은 지금부터 7일을 넘길 수 없습니다.",
            400,
        )


def _upload_presigned_video(
    http: requests.Session,
    cfg: ZernioConfig,
    video_path: Path,
) -> str:
    try:
        presign_resp = http.post(
            f"{cfg.base_url}/media/presign",
            headers={**_headers(cfg), "Content-Type": "application/json"},
            json={"filename": video_path.name, "contentType": "video/mp4"},
            timeout=(15, 30),
        )
    except requests.exceptions.RequestException as exc:
        raise ZernioError(f"Zernio 업로드 주소를 요청하는 중 네트워크 시간 초과 또는 연결 실패가 발생했습니다. 네트워크를 확인한 뒤 다시 시도해 주세요: {exc}") from None
    presign_data = _raise_for_response(presign_resp, "Zernio 업로드 주소 요청")
    if not isinstance(presign_data, dict):
        raise ZernioError("Zernio 사전 서명 인터페이스가 비정상적인 형식을 반환했습니다")
    upload_url = _http_url(presign_data.get("uploadUrl") or presign_data.get("upload_url"))
    public_url = _http_url(presign_data.get("publicUrl") or presign_data.get("public_url") or presign_data.get("url"))
    if not upload_url or not upload_url.startswith("https://") or not public_url:
        raise ZernioError("Zernio가 올바른 HTTPS uploadUrl / publicUrl을 반환하지 않았습니다")
    put_resp = None
    last_net_exc: requests.exceptions.RequestException | None = None
    for attempt in range(2):
        try:
            with video_path.open("rb") as handle:
                put_resp = http.put(
                    upload_url,
                    headers={"Content-Type": "video/mp4"},
                    data=handle,
                    timeout=(30, 900),
                )
            break
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            last_net_exc = exc
            if attempt == 0:
                continue
        except requests.exceptions.RequestException as exc:
            last_net_exc = exc
            break
    if put_resp is None:
        raise ZernioError(f"Zernio 저장소로 영상을 업로드하는 중 시간 초과 또는 연결 끊김이 발생했습니다. 네트워크를 확인한 뒤 다시 시도해 주세요: {last_net_exc}") from None
    if put_resp.status_code >= 400:
        raise ZernioError(
            f"Zernio 저장소로 영상 업로드 실패(HTTP {put_resp.status_code}): {(put_resp.text or '')[:300]}",
            put_resp.status_code,
        )
    return public_url


def _resolve_tiktok_privacy(visibility: str, allowed_options: Sequence[str] | None) -> str:
    desired = "SELF_ONLY" if visibility == "private" else "PUBLIC_TO_EVERYONE"
    if not allowed_options:
        return desired
    normalized = [str(opt).strip() for opt in allowed_options if str(opt).strip()]
    if desired in normalized:
        return desired
    raise ZernioError(
        f"현재 TikTok 계정은 공개 범위 {desired}을(를) 지원하지 않습니다(허용: {', '.join(normalized)}).",
        400,
    )


def _platform_entry(
    platform: str,
    account: dict[str, Any],
    title: str,
    visibility: str,
) -> dict[str, Any]:
    outbound_platform = _OUTBOUND_PLATFORM_MAP.get(platform, platform)
    specific: dict[str, Any] = {}
    if platform == "youtube":
        specific["title"] = title[:YOUTUBE_TITLE_LIMIT]
        specific["visibility"] = "private" if visibility == "private" else "public"
    elif platform == "tiktok":
        privacy = _resolve_tiktok_privacy(visibility, account.get("privacy_options"))
        specific["tiktokSettings"] = {
            "privacy_level": privacy,
            "allow_comment": True,
            "allow_duet": True,
            "allow_stitch": True,
            "content_preview_confirmed": True,
            "express_consent_given": True,
        }
    entry: dict[str, Any] = {"platform": outbound_platform, "accountId": account["account_id"]}
    if specific:
        entry["platformSpecificData"] = specific
    return entry


def publish_clip(
    req: ZernioPublishRequest,
    config: ZernioConfig | None = None,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """내보내기(또는 완성 변형 재사용) 후 Zernio를 통해 대상 해외 플랫폼에 게시합니다."""
    from backend.services.publish_export import (
        ExportRequest,
        export_clip,
        load_clip_meta,
    )

    cfg = _require(config)
    platforms = normalize_platforms(req.platforms)

    if req.visibility == "private":
        public_only = [p for p in platforms if p not in PRIVATE_SUPPORTED_PLATFORMS]
        if public_only:
            raise ZernioError(
                f"{', '.join(public_only)}은(는) 아직 「나만 보기」를 지원하지 않습니다. 「공개」로 바꾸거나 해당 플랫폼 선택을 해제해 주세요.",
                400,
            )

    if "tiktok" in platforms and not req.tiktok_consent:
        raise ZernioError(
            "TikTok에 게시하기 전에 영상 미리보기를 확인하고 TikTok 게시 약관에 동의해야 합니다.",
            400,
        )

    if req.scheduled_date:
        _validate_schedule_window(req.scheduled_date, req.timezone)

    http = session or requests.Session()
    accounts = list_accounts(config=cfg, session=http)
    active_by_platform: dict[str, dict[str, Any]] = {}
    reconnect_platforms: set[str] = set()
    for acc in accounts:
        if acc["active"] and acc["platform"] not in active_by_platform:
            active_by_platform[acc["platform"]] = acc
        elif acc.get("needs_reconnect"):
            reconnect_platforms.add(acc["platform"])
    needs_reauth = [p for p in platforms if p not in active_by_platform and p in reconnect_platforms]
    if needs_reauth:
        raise ZernioError(
            f"Zernio에서 다음 플랫폼 계정의 승인이 만료되었습니다. Zernio 관리 화면에서 다시 승인한 뒤 게시해 주세요: {', '.join(needs_reauth)}.",
            401,
        )
    missing = [p for p in platforms if p not in active_by_platform]
    if missing:
        raise ZernioError(
            f"Zernio에 다음 플랫폼 계정이 아직 연결되지 않았습니다: {', '.join(missing)}. 먼저 Zernio 관리 화면에서 연결한 뒤 새로 고쳐 주세요.",
            400,
        )

    # Pre-validate platform-specific entries (e.g. TikTok allowed privacy levels) before uploading video
    if "tiktok" in platforms:
        _resolve_tiktok_privacy(req.visibility, active_by_platform["tiktok"].get("privacy_options"))

    preset = req.preset or pick_preset(platforms)
    if req.output_variant_id:
        from backend.services.platform_strategy import incompatible_transport_platforms
        from backend.services.studio.publishing import output_variant_meta
        clip = output_variant_meta(req.project_id, req.output_variant_id)
        blocked = incompatible_transport_platforms(clip["strategy_id"], platforms)
        if blocked:
            raise ZernioError(f"가로 완성 영상은 {', '.join(blocked)}에 게시할 수 없습니다. 세로 버전을 선택해 주세요", 400)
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
    title = (req.title or post_meta.get("title") or clip.get("generated_title") or clip.get("title") or clip.get("outline") or f"切片 {req.clip_id}").strip()
    if not title:
        title = f"切片 {req.clip_id}"
    if clip.get("strategy_id"):
        from backend.services.platform_strategy import platform_strategy
        from backend.services.studio.packaging import foreign_for
        audience = clip.get("audience_language") or platform_strategy(clip["strategy_id"]).audience_language
        if audience == "en" and foreign_for("en", title):
            raise ZernioError("이 플랫폼의 제목은 영어여야 합니다. 게시 페이지에서 영어 제목을 입력한 뒤 게시해 주세요", 400)

    video_path = Path(export["path"])
    if not video_path.exists() or video_path.stat().st_size == 0:
        raise ZernioError(f"완성 영상이 없거나 비어 있습니다: {video_path}")

    public_url = _upload_presigned_video(http, cfg, video_path)
    content = (req.description or title).strip() or title
    payload: dict[str, Any] = {
        "content": content,
        "title": title,
        "mediaItems": [{"type": "video", "url": public_url}],
        "platforms": [
            _platform_entry(p, active_by_platform[p], title, req.visibility)
            for p in platforms
        ],
    }
    if req.scheduled_date:
        payload["scheduledFor"] = req.scheduled_date
        if req.timezone:
            payload["timezone"] = req.timezone
        payload["publishNow"] = False
    else:
        payload["publishNow"] = True

    resp = http.post(
        f"{cfg.base_url}/posts",
        headers={**_headers(cfg), "Content-Type": "application/json"},
        json=payload,
        timeout=(15, 60),
    )
    data = _raise_for_response(resp, "Zernio 게시 제출")
    if not isinstance(data, dict):
        raise ZernioError("Zernio 게시 제출이 비정상적인 형식을 반환했습니다. 게시물 번호(post_id)가 없습니다.")
    post_obj = data.get("post") if isinstance(data.get("post"), dict) else data
    post_id = str(post_obj.get("_id") or post_obj.get("id") or data.get("postId") or "").strip()
    if not post_id:
        raise ZernioError(
            "Zernio가 올바른 게시물 번호(post_id)를 반환하지 않아 혼선을 막기 위해 로컬 기록을 중단했습니다. Zernio 관리 화면에서 게시물이 만들어졌는지 확인해 주세요.",
            502,
            data,
        )
    request_id = f"zernio_{post_id}"
    results = _parse_post_results(data, platforms)
    raw_status = str(post_obj.get("status") or "").lower()
    if req.scheduled_date:
        status = "scheduled"
    elif raw_status in ("published", "completed"):
        status = "completed"
    elif raw_status == "failed":
        status = "failed"
    else:
        status = "submitted"

    record = {
        "request_id": request_id,
        "provider": "zernio",
        "post_id": post_id,
        "api_key_hash": cfg.key_fingerprint(),
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": platforms,
        "title": title,
        "preset": export.get("preset", preset),
        "path": str(video_path),
        **({"output_variant_id": req.output_variant_id, "strategy_id": clip["strategy_id"]} if req.output_variant_id else {}),
        **({"studio_job_id": clip["studio_job_id"], "revision": clip["revision"]} if clip.get("source_type") == "studio" else {}),
        "scheduled_date": req.scheduled_date,
        "submitted_at": datetime.now(UTC).isoformat(),
        "status": status,
        "results": results,
    }
    record_warning: str | None = None
    try:
        _write_record(req.project_id, record)
    except OSError as exc:
        logger.warning("Zernio가 게시를 접수했지만(post_id=%s) 로컬 기록 저장에 실패했습니다: %s", post_id, exc)
        record_warning = f"Zernio가 게시를 접수했지만(post_id={post_id}) 로컬 기록 저장에 실패했습니다: {exc}. 중복 제출하지 마세요."

    out = {
        "ok": True,
        "provider": "zernio",
        "request_id": request_id,
        "post_id": post_id,
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": platforms,
        "title": title,
        "preset": export.get("preset", preset),
        "status": status,
        "results": results,
        "strategy_id": clip.get("strategy_id") or default_strategy_for_transport(platforms).id,
    }
    if record_warning:
        out["warning"] = record_warning
    return out


def get_post_status(
    post_id: str,
    config: ZernioConfig | None = None,
    session: requests.Session | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    cfg = _require(config)
    resp = (session or requests.Session()).get(
        f"{cfg.base_url}/posts/{post_id}",
        headers=_headers(cfg),
        timeout=30,
    )
    if resp.status_code == 404:
        return {
            "ok": False,
            "request_id": f"zernio_{post_id}",
            "status": "not_found",
            "final": True,
            "results": [],
            "message": "Zernio에 이 게시 기록이 없습니다",
        }
    data = _raise_for_response(resp, "Zernio 게시 상태 조회")
    if not isinstance(data, dict):
        data = {}
    post_obj = data.get("post") if isinstance(data.get("post"), dict) else data
    raw_status = str(post_obj.get("status") or "processing").lower()
    results = _parse_post_results(data)
    status = "completed" if raw_status == "published" else raw_status
    final = raw_status in _FINAL_POST_STATUSES or (
        bool(results) and all(r.get("status") in ("completed", "failed", "scheduled", "skipped") for r in results)
    )
    out = {
        "ok": status != "failed",
        "request_id": f"zernio_{post_id}",
        "status": status,
        "final": final,
        "results": results,
        "message": post_obj.get("errorMessage") or post_obj.get("message"),
    }
    if project_id:
        from backend.services.upload_post_publisher import records_dir
        path = records_dir(project_id) / f"zernio_{post_id}.json"
        if path.exists():
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                record.update(status=status, results=results)
                path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
            except (OSError, ValueError):
                pass
    return out


def cancel_post(
    post_id: str,
    config: ZernioConfig | None = None,
    session: requests.Session | None = None,
    *,
    expected_key_hash: str | None = None,
) -> dict[str, Any]:
    cfg = _require(config)
    if expected_key_hash and cfg.key_fingerprint() != expected_key_hash:
        raise ZernioError(
            "현재 Zernio 키가 이 예약을 만들 때의 계정과 달라 자동으로 취소할 수 없습니다. 원래 키로 되돌리거나 Zernio 관리 화면에서 취소해 주세요.",
            403,
        )
    resp = (session or requests.Session()).delete(
        f"{cfg.base_url}/posts/{post_id}",
        headers=_headers(cfg),
        timeout=30,
    )
    if resp.status_code in (200, 204):
        return {"ok": True, "post_id": post_id, "status": "cancelled"}
    if resp.status_code == 404:
        raise ZernioError(
            "Zernio가 404를 반환하여 예약이 취소되었는지 확인할 수 없습니다(키 권한이 맞지 않거나 외부에서 수정되었을 수 있음). Zernio 관리 화면에서 확인해 주세요.",
            404,
        )
    _raise_for_response(resp, "Zernio 예약 취소")
    return {"ok": True, "post_id": post_id, "status": "cancelled"}


_job_store = PublishJobStore(subdir="publish_jobs", file_prefix="zernio_", provider="zernio")
_jobs = _job_store.jobs
_jobs_lock = _job_store.lock
_remember_job = _job_store.remember
_read_job = _job_store.read


def start_publish(req: ZernioPublishRequest) -> dict[str, Any]:
    return _job_store.start(req, _run_job, _remember_job, "zernio-publish")


def _run_job(job_id: str, req: ZernioPublishRequest) -> None:
    job = _read_job(job_id) or {
        "job_id": job_id,
        "provider": "zernio",
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": list(req.platforms),
    }
    if not job.get("platforms"):
        job["platforms"] = list(req.platforms)
    try:
        job.update(status="running", stage="export")
        _remember_job(job)
        result = publish_clip(req)
        job.update(
            status=result["status"],
            stage=result["status"],
            request_id=result["request_id"],
            post_id=result["post_id"],
            results=result.get("results") or [],
            result=result,
        )
        if result.get("warning"):
            job["warning"] = result["warning"]
        _remember_job(job, suppress_disk_error=True)
    except ZernioError as exc:
        from backend.core.log_redaction import redact_text

        logger.warning("Zernio 게시 미완료: status=%s reason=%s", exc.status_code, redact_text(str(exc))[:200])
        job.update(
            status="failed",
            error=str(exc)[:500],
            error_code=classify_zernio_error_code(exc.status_code, str(exc)),
        )
        if isinstance(exc.status_code, int) and 400 <= exc.status_code <= 599:
            job["http_status"] = exc.status_code
        if isinstance(exc.payload, dict) and exc.payload.get("accepted_post_id"):
            job["accepted_post_id"] = exc.payload["accepted_post_id"]
        _remember_job(job, suppress_disk_error=True)
    except Exception as exc:
        logger.exception("Zernio 게시 실패")
        job.update(status="failed", error=str(exc)[:500], error_code="unexpected")
        _remember_job(job, suppress_disk_error=True)


def get_publish_job(job_id: str, refresh_remote: bool = True) -> dict[str, Any] | None:
    job, interrupted = _job_store.get_with_restart_guard(job_id, _read_job, _remember_job, suppress_disk_error=True)
    if not job or interrupted:
        return job
    if refresh_remote and job.get("status") == "submitted" and job.get("post_id"):
        try:
            remote = get_post_status(job["post_id"], project_id=job.get("project_id"))
            job["remote"] = remote
            if remote.get("results"):
                job["results"] = remote["results"]
        except (ZernioError, requests.RequestException, ValueError, OSError) as exc:
            job["remote"] = {"ok": False, "status": "unknown", "message": str(exc)[:300]}
    return job
