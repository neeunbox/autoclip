"""
해외 플랫폼(Upload-Post) 게시 API.

    GET  /publish/upload-post/config                       현재 설정(key 마스킹)
    PUT  /publish/upload-post/config                       key / 기본 profile 저장(저장 전에 key 검증)
    DELETE /publish/upload-post/config                     로컬에 저장된 설정 삭제
    GET  /publish/upload-post/profiles                     API Key에 속한 profile과 연결된 플랫폼
    POST /publish/upload-post/{project_id}/clips/{clip_id} 내보내기 + 게시 제출(백그라운드 작업, job_id 반환)
    GET  /publish/upload-post/jobs/{job_id}                작업 상태. 제출된 건은 플랫폼별 결과(remote) 포함
    GET  /publish/upload-post/requests/{request_id}        request_id로 Upload-Post 직접 조회
    GET  /publish/upload-post/{project_id}/records         이 프로젝트에서 제출한 게시 기록

데스크톱 / Docker / 스크립트 모드 모두 사용 가능(check_desktop_mode에 의존하지 않음).
"""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.services import bilibili_publisher as bili
from backend.services import bluesky_publisher as bsky
from backend.services import cover as cover_svc
from backend.services import publish_gateway as gateway
from backend.services import upload_post_publisher as up
from backend.services import zernio_publisher as zernio
from backend.services.cover_brief import Options

router = APIRouter(prefix="/publish", tags=["publish"])


class UploadPostConfigBody(BaseModel):
    api_key: str | None = Field(None, description="Upload-Post API Key. 보내지 않으면 기존 값 유지")
    user: str | None = Field(None, description="기본 profile(Upload-Post의 user)")


class BilibiliConfigBody(BaseModel):
    cookie: str = Field(..., description="브라우저 요청 헤더의 Cookie. SESSDATA, bili_jct, DedeUserID를 포함해야 함")


class BasePublishBody(BaseModel):
    output_variant_id: str | None = Field(None, pattern=r'^[a-zA-Z0-9_-]{1,100}$', description="완료된 자동 플랫폼 결과물 버전. 전달하면 다시 내보내지 않음")
    title: str | None = Field(None, description="제목. 비워 두면 클립 제목 사용")
    description: str | None = Field(None, description="플랫폼 영상 설명")
    subtitles: bool = True
    title_card: bool = True
    scheduled_date: str | None = Field(None, description="ISO-8601 예약 게시")
    timezone: str | None = Field(None, description="IANA 시간대, scheduled_date와 함께 사용")


class BilibiliPublishBody(BasePublishBody):
    visibility: str = Field("private", description="private 나만 보기 / public 공개")
    tid: int = Field(bili.DEFAULT_TID, ge=1, le=99999, description="Bilibili 투고 분류 ID, 기본값 21(생활·일상)")


class ZernioConfigBody(BaseModel):
    api_key: str = Field(..., description="Zernio (getlate.dev) API Key")


class ZernioPublishBody(BasePublishBody):
    platforms: list[str] = Field(..., description="youtube / tiktok / instagram / x / linkedin / threads / bluesky …")
    preset: str | None = None
    visibility: str = Field("private", description="private 나만 보기 / public 공개")
    tiktok_consent: bool = Field(False, description="TikTok에 게시하기 전에 영상 미리보기를 확인하고 게시 약관에 동의해야 함")


class BlueskyConfigBody(BaseModel):
    handle: str = Field(..., description="Bluesky Handle, 예: name.bsky.social")
    app_password: str = Field(..., description="Bluesky App Password")
    pds_url: str | None = Field(None, description="선택적 사용자 지정 PDS 주소, 기본값 https://bsky.social")


class BlueskyPublishBody(BasePublishBody):
    preset: str | None = None
    visibility: str = Field("public", description="Bluesky는 public 공개 게시물만 지원")


class PublishBody(BasePublishBody):
    platforms: list[str] = Field(..., description="tiktok / instagram / youtube / facebook / linkedin / x / threads / pinterest / bluesky …")
    user: str | None = Field(None, description="Upload-Post profile. 비워 두면 설정의 기본값 사용")
    preset: str | None = Field(None, description="게시 내보내기 프리셋. 비워 두면 플랫폼에 따라 자동 선택(세로형 플랫폼은 shorts, 그 외는 original)")
    visibility: str | None = Field(None, description="private 나만 보기 / public 공개")
    privacy: str | None = Field(None, description="visibility 별칭(private / public)")
    extra: dict[str, Any] = Field(default_factory=dict, description="플랫폼 전용 필드를 그대로 전달, 예: privacy_level、privacyStatus、facebook_page_id、pinterest_board_id")


class CoverConfigBody(BaseModel):
    enabled: bool | None = None
    provider: str | None = Field(None, description="openai / seedream / dashscope")
    model: str | None = None
    api_key: str | None = Field(None, description="보내지 않으면 기존 키 유지")
    base_url: str | None = None
    ocr_model: str | None = None
    allow_send_frame: bool | None = Field(None, description="영상 프레임을 표지 이미지 생성 서비스에 보내도 되는지 여부, 기본값은 켜짐")
    mode: str | None = Field(None, description="text_model은 AI 모델의 서비스 제공자를 따름 / custom은 별도 설정")


class CoverGenerateBody(BaseModel):
    design: Options | None = None
    platform: str = Field("bilibili", description="bilibili 가로형 / douyin 세로형")
    title: str | None = None
    subtitle: str | None = None
    badge: str | None = None
    content_type: str | None = Field(None, description="knowledge / interview / game / vlog / general")
    force_local: bool = False
    allow_reference_once: bool = False
    sync: bool = Field(False, description="True이면 동기 생성(테스트용), 기본은 백그라운드 작업")


_PUBLISHER_STATUS_ALLOWLIST: tuple[tuple[type[Exception], tuple[int, ...]], ...] = (
    (bili.BilibiliError, (400, 401, 403, 404, 429)),
    (zernio.ZernioError, (400, 401, 402, 403, 404, 409, 422, 429)),
    (bsky.BlueskyError, (400, 401, 403, 404, 429)),
    (up.UploadPostError, (401, 402, 403, 404, 409, 422, 429)),
)


def _publisher_error(exc: Exception, *, file_not_found_status: int = 400) -> HTTPException:
    for err_cls, allowed in _PUBLISHER_STATUS_ALLOWLIST:
        if isinstance(exc, err_cls):
            raw_code = getattr(exc, "status_code", None)
            code = raw_code if raw_code in allowed else 400
            return HTTPException(status_code=code, detail=str(exc))
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=file_not_found_status, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


def _bili_error(exc: Exception) -> HTTPException:
    return _publisher_error(exc, file_not_found_status=404)


def _zernio_error(exc: Exception) -> HTTPException:
    return _publisher_error(exc)


def _bsky_error(exc: Exception) -> HTTPException:
    return _publisher_error(exc)


def _http_error(e: Exception) -> HTTPException:
    return _publisher_error(e)


def _require_clip_meta(project_id: str, clip_id: str) -> None:
    from backend.services.publish_export import load_clip_meta

    try:
        load_clip_meta(project_id, clip_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _validate_preset(preset: str | None) -> None:
    if not preset:
        return
    from backend.services.publish_export import PRESETS

    if preset not in PRESETS:
        raise HTTPException(status_code=400, detail=f"알 수 없는 프리셋: {preset}(선택 가능: {', '.join(PRESETS)})")


def _require_job(job: dict[str, Any] | None, detail: str = "해당 게시 작업이 없습니다") -> dict[str, Any]:
    if not job:
        raise HTTPException(status_code=404, detail=detail)
    return job


@router.get("/connectors")
async def get_publish_connectors(refresh: bool = True):
    return await asyncio.to_thread(gateway.get_connectors_overview, fetch_remote=refresh)


@router.get("/upload-post/config")
async def get_upload_post_config():
    cfg = up.load_config()
    return {
        "configured": cfg.configured,
        "source": cfg.source,
        "api_key_masked": cfg.masked_key(),
        "user": cfg.user,
        "base_url": cfg.base_url,
        "platforms": up.PLATFORMS,
    }


@router.put("/upload-post/config")
async def put_upload_post_config(body: UploadPostConfigBody):
    if body.api_key is None and body.user is None:
        raise HTTPException(status_code=400, detail="api_key 또는 user 중 하나는 반드시 전달해야 합니다")
    if body.api_key is not None:
        key = body.api_key.strip()
        if not key:
            raise HTTPException(status_code=400, detail="api_key는 비워 둘 수 없습니다")
        try:
            verified = up.verify_api_key(up.UploadPostConfig(api_key=key, base_url=up.load_config().base_url))
        except up.UploadPostError as e:
            raise _http_error(e)
    else:
        verified = None
    cfg = up.save_config(api_key=body.api_key, user=body.user)
    if cfg.source == "env":
        # 환경 변수가 파일보다 우선한다. 파일에 써도 적용되지 않으므로 호출자에게 사실대로 알린다
        note = "파일에 저장했지만 현재 프로세스는 환경 변수 UPLOAD_POST_API_KEY를 사용 중입니다"
    else:
        note = None
    return {"ok": True, "configured": cfg.configured, "source": cfg.source, "api_key_masked": cfg.masked_key(),
            "user": cfg.user, "account": verified, "note": note}


@router.delete("/upload-post/config")
async def delete_upload_post_config():
    up.clear_config()
    return {"ok": True, "configured": up.load_config().configured}


@router.get("/upload-post/profiles")
async def get_upload_post_profiles():
    try:
        return {"profiles": up.list_profiles()}
    except Exception as e:  # noqa: BLE001
        raise _http_error(e)


@router.post("/upload-post/{project_id}/clips/{clip_id}")
async def start_upload_post_publish(project_id: str, clip_id: str, body: PublishBody):
    _require_clip_meta(project_id, clip_id)
    try:
        platforms = up.normalize_platforms(body.platforms)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    resolved_visibility = body.visibility or body.privacy
    try:
        up.validate_privacy_targets(platforms, visibility=resolved_visibility, extra=body.extra)
    except up.UploadPostError as e:
        detail = e.payload if isinstance(e.payload, dict) and e.payload.get("code") else str(e)
        raise HTTPException(status_code=e.status_code or 400, detail=detail)
    _validate_preset(body.preset)
    cfg = up.load_config()
    if not cfg.configured:
        raise HTTPException(status_code=400, detail="Upload-Post API Key가 설정되지 않았습니다(PUT /publish/upload-post/config 또는 환경 변수 UPLOAD_POST_API_KEY)")
    if not (body.user or cfg.user):
        raise HTTPException(status_code=400, detail="Upload-Post profile(user)이 지정되지 않았습니다")
    return up.start_publish(up.PublishRequest(
        project_id=project_id, clip_id=clip_id, platforms=platforms, user=body.user, preset=body.preset, output_variant_id=body.output_variant_id,
        title=body.title, description=body.description, subtitles=body.subtitles, title_card=body.title_card,
        scheduled_date=body.scheduled_date, timezone=body.timezone, visibility=resolved_visibility, extra=body.extra,
    ))


@router.get("/upload-post/jobs/{job_id}")
async def get_upload_post_job(job_id: str):
    return _require_job(up.get_publish_job(job_id))


@router.get("/upload-post/requests/{request_id}")
async def get_upload_post_request(request_id: str, project_id: str | None = None):
    try:
        return up.get_status(request_id, project_id=project_id)
    except Exception as e:  # noqa: BLE001
        raise _http_error(e)


@router.get("/upload-post/{project_id}/records")
async def list_upload_post_records(project_id: str):
    return {"records": up.list_records(project_id)}


@router.delete("/upload-post/{project_id}/records/{request_id}")
async def cancel_upload_post_record(project_id: str, request_id: str):
    try:
        return up.cancel_record(project_id, request_id)
    except bili.BilibiliError as e:
        raise _bili_error(e)
    except Exception as e:  # noqa: BLE001
        raise _http_error(e)


@router.get("/bilibili/config")
async def get_bilibili_config():
    return {
        **bili.load_config().public(),
        "partitions": list(bili.PARTITIONS),
        "lines": list(bili.UPOS_LINES),
    }


@router.post("/bilibili/qr-login")
async def start_bilibili_qr_login():
    try:
        res = await asyncio.to_thread(bili.start_qr_login)
    except bili.BilibiliError as e:
        raise _bili_error(e)
    return {
        "ok": True,
        "session_id": res["session_id"],
        "qr_image": res["qr_image"],
        "expires_in": res["expires_in"],
    }


@router.get("/bilibili/qr-login/{session_id}")
async def poll_bilibili_qr_login(session_id: str):
    if not session_id or len(session_id) > 64 or not session_id.isalnum():
        raise HTTPException(status_code=400, detail="유효하지 않은 QR 스캔 세션입니다")
    try:
        return await asyncio.to_thread(bili.poll_qr_login, session_id)
    except bili.BilibiliError as e:
        raise _bili_error(e)


@router.put("/bilibili/config")
async def put_bilibili_config(body: BilibiliConfigBody):
    cookie = body.cookie.strip()
    if not cookie:
        raise HTTPException(status_code=400, detail="Cookie는 비워 둘 수 없습니다")
    try:
        account = bili.verify_cookie(cookie)
    except bili.BilibiliError as e:
        raise _bili_error(e)
    cfg = bili.save_config(account["cookie"], account["nickname"], account["uid"])
    payload = {"ok": True, **cfg.public()}
    if cfg.source == "env":
        payload["note"] = "파일에 저장했지만 현재 프로세스는 환경 변수 BILIBILI_COOKIE를 사용 중입니다"
    return payload


@router.delete("/bilibili/config")
async def delete_bilibili_config():
    bili.clear_config()
    return {"ok": True, **bili.load_config().public()}


@router.post("/bilibili/{project_id}/clips/{clip_id}")
async def start_bilibili_publish(project_id: str, clip_id: str, body: BilibiliPublishBody):
    _require_clip_meta(project_id, clip_id)
    if body.visibility not in ("private", "public"):
        raise HTTPException(status_code=400, detail="공개 범위는 private 또는 public만 가능합니다")
    if not bili.load_config().configured:
        raise HTTPException(status_code=400, detail="Bilibili 계정이 아직 설정되지 않았습니다")
    return bili.start_publish(bili.BilibiliPublishRequest(
        project_id=project_id,
        clip_id=clip_id,
        output_variant_id=body.output_variant_id,
        title=body.title,
        description=body.description,
        subtitles=body.subtitles,
        title_card=body.title_card,
        scheduled_date=body.scheduled_date,
        timezone=body.timezone,
        visibility=body.visibility,
        tid=body.tid,
    ))


@router.get("/bilibili/jobs/{job_id}")
async def get_bilibili_job(job_id: str):
    return _require_job(bili.get_publish_job(job_id))


@router.get("/zernio/config")
async def get_zernio_config():
    return zernio.load_config().public()


@router.put("/zernio/config")
async def put_zernio_config(body: ZernioConfigBody):
    key = body.api_key.strip()
    if not key:
        raise HTTPException(status_code=400, detail="api_key는 비워 둘 수 없습니다")
    try:
        verified = await asyncio.to_thread(
            zernio.verify_api_key,
            zernio.ZernioConfig(api_key=key, base_url=zernio.load_config().base_url),
        )
    except Exception as exc:
        raise _zernio_error(exc) from exc
    cfg = zernio.save_config(key)
    note = "파일에 저장했지만 현재 프로세스는 환경 변수 ZERNIO_API_KEY를 사용 중입니다" if cfg.source == "env" else None
    return {
        "ok": True,
        **cfg.public(),
        "accounts": verified["accounts"],
        "connected_platforms": verified["connected_platforms"],
        "reconnect_platforms": verified["reconnect_platforms"],
        "note": note,
    }


@router.delete("/zernio/config")
async def delete_zernio_config():
    zernio.clear_config()
    return {"ok": True, **zernio.load_config().public()}


@router.get("/zernio/accounts")
async def get_zernio_accounts():
    try:
        accounts = await asyncio.to_thread(zernio.list_accounts)
        return {
            "accounts": accounts,
            "connected_platforms": sorted({acc["platform"] for acc in accounts if acc["active"]}),
            "reconnect_platforms": sorted({acc["platform"] for acc in accounts if acc["needs_reconnect"]}),
        }
    except Exception as exc:
        raise _zernio_error(exc) from exc


@router.post("/zernio/{project_id}/clips/{clip_id}")
async def start_zernio_publish(project_id: str, clip_id: str, body: ZernioPublishBody):
    _require_clip_meta(project_id, clip_id)
    try:
        platforms = zernio.normalize_platforms(body.platforms)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _validate_preset(body.preset)
    if body.visibility not in ("private", "public"):
        raise HTTPException(status_code=400, detail="공개 범위는 private 또는 public만 가능합니다")
    if body.visibility == "private":
        public_only = [p for p in platforms if p not in zernio.PRIVATE_SUPPORTED_PLATFORMS]
        if public_only:
            raise HTTPException(
                status_code=400,
                detail=f"{', '.join(public_only)} 플랫폼은 「나만 보기」를 아직 지원하지 않습니다. 「공개」로 바꾸거나 해당 플랫폼 선택을 해제하세요.",
            )
    if "tiktok" in platforms and not body.tiktok_consent:
        raise HTTPException(
            status_code=400,
            detail="TikTok에 게시하기 전에 영상 미리보기를 확인하고 TikTok 게시 약관에 동의해야 합니다.",
        )
    if not zernio.load_config().configured:
        raise HTTPException(status_code=400, detail="Zernio API Key가 아직 설정되지 않았습니다")
    return zernio.start_publish(zernio.ZernioPublishRequest(
        project_id=project_id,
        clip_id=clip_id,
        platforms=platforms,
        preset=body.preset,
        output_variant_id=body.output_variant_id,
        title=body.title,
        description=body.description,
        subtitles=body.subtitles,
        title_card=body.title_card,
        scheduled_date=body.scheduled_date,
        timezone=body.timezone,
        visibility=body.visibility,
        tiktok_consent=body.tiktok_consent,
    ))


@router.get("/zernio/jobs/{job_id}")
async def get_zernio_job(job_id: str):
    return _require_job(await asyncio.to_thread(zernio.get_publish_job, job_id))


@router.get("/bluesky/config")
async def get_bluesky_config():
    return bsky.load_config().public()


@router.put("/bluesky/config")
async def put_bluesky_config(body: BlueskyConfigBody):
    handle = body.handle.strip()
    app_password = body.app_password.strip()
    if not handle or not app_password:
        raise HTTPException(status_code=400, detail="Bluesky Handle과 App Password는 비워 둘 수 없습니다")
    pds = (body.pds_url or "").strip() or bsky.DEFAULT_PDS_URL
    try:
        verified = await asyncio.to_thread(bsky.verify_credentials, handle, app_password, pds)
    except Exception as exc:
        raise _bsky_error(exc) from exc
    cfg = bsky.save_config(
        verified["handle"],
        app_password,
        did=verified["did"],
        pds_url=verified["pds_url"],
    )
    payload = {"ok": True, **cfg.public()}
    if cfg.source == "env":
        payload["note"] = "파일에 저장했지만 현재 프로세스는 환경 변수 BLUESKY_HANDLE / BLUESKY_APP_PASSWORD를 사용 중입니다"
    return payload


@router.delete("/bluesky/config")
async def delete_bluesky_config():
    bsky.clear_config()
    return {"ok": True, **bsky.load_config().public()}


@router.post("/bluesky/{project_id}/clips/{clip_id}")
async def start_bluesky_publish(project_id: str, clip_id: str, body: BlueskyPublishBody):
    _require_clip_meta(project_id, clip_id)
    _validate_preset(body.preset)
    if body.visibility != "public":
        raise HTTPException(status_code=400, detail="Bluesky 게시물은 항상 공개되므로 「나만 보기」로 설정할 수 없습니다. 공개 범위를 「공개」로 바꾼 뒤 게시하세요.")
    if body.scheduled_date:
        raise HTTPException(status_code=400, detail="Bluesky 직접 연결은 예약 게시를 아직 지원하지 않습니다. 「지금 게시」를 선택하거나 해외 통합 채널로 예약하세요.")
    if not bsky.load_config().configured:
        raise HTTPException(status_code=400, detail="Bluesky 계정이 아직 설정되지 않았습니다")
    return bsky.start_publish(bsky.BlueskyPublishRequest(
        project_id=project_id,
        clip_id=clip_id,
        preset=body.preset,
        output_variant_id=body.output_variant_id,
        title=body.title,
        description=body.description,
        subtitles=body.subtitles,
        title_card=body.title_card,
        scheduled_date=body.scheduled_date,
        timezone=body.timezone,
        visibility=body.visibility,
    ))


@router.get("/bluesky/jobs/{job_id}")
async def get_bluesky_job(job_id: str):
    return _require_job(bsky.get_publish_job(job_id))


def _cover_error(exc: Exception) -> HTTPException:
    if isinstance(exc, cover_svc.CoverError):
        code = exc.status_code if exc.status_code in (400, 401, 404) else 400
        return HTTPException(status_code=code, detail=str(exc))
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


@router.get("/covers/config")
async def get_cover_config():
    return cover_svc.load_config().public()


@router.put("/covers/config")
async def put_cover_config(body: CoverConfigBody):
    if body.mode is not None and body.mode not in ("text_model", "custom"):
        raise HTTPException(status_code=400, detail="mode는 text_model 또는 custom만 가능합니다")
    if body.mode != "text_model" and body.provider is not None and body.provider.strip().lower() not in ("openai", "seedream", "dashscope"):
        raise HTTPException(status_code=400, detail="이미지 생성 제공자는 openai, seedream, dashscope 중 하나여야 합니다")
    cfg = cover_svc.save_config(
        enabled=body.enabled,
        provider=body.provider,
        model=body.model,
        api_key=body.api_key,
        base_url=body.base_url,
        ocr_model=body.ocr_model,
        allow_send_frame=body.allow_send_frame,
        mode=body.mode,
    )
    payload = {"ok": True, **cfg.public()}
    if cfg.source == "env":
        payload["note"] = "키는 환경 변수 IMAGE_API_KEY에서 가져오므로 여기서 바꿔도 덮어쓰지 않습니다."
    return payload


@router.delete("/covers/config")
async def delete_cover_config():
    return {"ok": True, **cover_svc.clear_config().public()}


@router.get("/covers/{project_id}/clips/{clip_id}")
async def get_clip_cover(project_id: str, clip_id: str, platform: str = "bilibili"):
    _require_clip_meta(project_id, clip_id)
    found = cover_svc.get_cover(project_id, clip_id, platform)
    if not found:
        return {"ok": False, "platform": cover_svc.normalize_platform(platform), "url": None}
    return found


@router.get("/covers/{project_id}/clips/{clip_id}/file")
async def get_clip_cover_file(project_id: str, clip_id: str, platform: str = "bilibili"):
    platform = cover_svc.normalize_platform(platform)
    path = cover_svc.cover_path(project_id, clip_id, platform)
    if not path.exists() or path.stat().st_size <= 0:
        raise HTTPException(status_code=404, detail="아직 이 표지가 없습니다")
    return FileResponse(path, media_type="image/jpeg", filename=f"{clip_id}_{platform}.jpg", headers={"Cache-Control": "no-store"})


@router.post("/covers/{project_id}/clips/{clip_id}")
async def start_cover_generate(project_id: str, clip_id: str, body: CoverGenerateBody):
    _require_clip_meta(project_id, clip_id)
    platform = cover_svc.normalize_platform(body.platform)
    cover_kwargs: dict[str, Any] = {
        "project_id": project_id,
        "clip_id": clip_id,
        "platform": platform,
        "title": body.title,
        "subtitle": body.subtitle,
        "badge": body.badge,
        "content_type": body.content_type,
        "force_local": body.force_local,
    }
    if body.design:
        cover_kwargs["design_options"] = body.design.model_dump_json()
    if body.allow_reference_once:
        cover_kwargs["allow_reference_once"] = True
    if body.sync:
        try:
            return cover_svc.generate_cover(**cover_kwargs)
        except Exception as e:  # noqa: BLE001
            raise _cover_error(e)
    return cover_svc.start_generate(**cover_kwargs)


@router.get("/covers/jobs/{job_id}")
async def get_cover_job(job_id: str):
    return _require_job(cover_svc.get_job(job_id), detail="해당 표지 작업이 없습니다")


@router.post("/covers/jobs/{job_id}/cancel")
async def cancel_cover_job(job_id: str):
    return cover_svc.cancel_job(job_id)
