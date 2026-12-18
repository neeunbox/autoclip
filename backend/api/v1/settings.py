"""
설정 관리 API 엔드포인트
Desktop 클라이언트용 설정 관리 기능 제공
"""

import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Literal
from fastapi import APIRouter, HTTPException, Depends, Body, Query
from pydantic import BaseModel, ConfigDict, Field, validator

logger = logging.getLogger(__name__)

from backend import __version__
from backend.core.llm_telemetry import sanitize_exception_text
from backend.core.desktop_config import get_desktop_config, is_desktop_mode, DesktopConfig, save_desktop_config
from backend.core.settings_auth import require_settings_access

router = APIRouter(prefix="/settings", tags=["settings"], dependencies=[Depends(require_settings_access)])

from .settings_ollama import (  # noqa: E402, F401
    OllamaPullRequest,
    _pick_recommended_ollama_model,
    ollama_detect_local,
    ollama_pull_model,
    register_routes as _register_ollama_routes,
)
from .settings_privacy import (  # noqa: E402, F401
    AnalyticsConsent,
    AnalyticsIdentity,
    PrivacySettings,
    get_privacy,
    put_analytics_consent,
    put_analytics_identity,
    put_privacy,
    register_routes as _register_privacy_routes,
)
from .settings_probe import (  # noqa: E402, F401
    _saved_provider_api_key,
    discover_connection_models,
    fetch_connection_model_list,
    get_available_models,
    get_local_presets,
    get_provider_quality,
    list_compatible_models,
    register_routes as _register_probe_routes,
    test_api_connection,
    test_connection_assignment,
)
from .settings_schemas import (  # noqa: E402, F401
    ApiKeys,
    ApiSettings,
    BasicSettings,
    ConnectionModelsRequest,
    ConnectionTestRequest,
    DesktopSettings,
    LogSettings,
    ModelSettingsUpdate,
    PathSettings,
    ProcessingSettings,
    ServiceSettings,
    TestApiRequest,
    UpdateDataDirRequest,
)
from .settings_subscriptions import (  # noqa: E402, F401
    SubscriptionDisconnectRequest,
    SubscriptionStartRequest,
    _emit_subscription_auth_event,
    cancel_chatgpt_subscription_sign_in,
    disconnect_chatgpt_subscription,
    get_chatgpt_subscription_status,
    poll_chatgpt_subscription_sign_in,
    register_routes as _register_subscription_routes,
    start_chatgpt_subscription_sign_in,
)

_register_ollama_routes(router)
_register_privacy_routes(router)
_register_subscription_routes(router)
_register_probe_routes(router)

from backend.services import ai_model_settings as ai_models
from backend.services import labs_settings, output_branding, output_captions


@router.get('/output-branding')
def get_output_branding():
    return output_branding.load_settings()


@router.put('/output-branding')
def set_output_branding(body: output_branding.BrandingSettings):
    return output_branding.save_settings(body)


@router.get('/output-captions')
def get_output_captions():
    return output_captions.load_settings()


@router.put('/output-captions')
def set_output_captions(body: output_captions.CaptionSettings):
    return output_captions.save_settings(body)


@router.get('/labs')
def get_labs_settings():
    return {
        **labs_settings.load_settings().model_dump(),
        'labs_ui_forced': labs_settings.is_labs_ui_forced(),
    }


@router.put('/labs')
def set_labs_settings(body: labs_settings.LabsSettings):
    return labs_settings.save_settings(body)


@router.get('/ai-models')
def get_ai_models():
    return ai_models.public(ai_models.for_editing())


@router.get('/sponsor-promo')
def get_sponsor_promo(
    trigger: Optional[Literal['startup', 'settings', 'interval', 'resume']] = None,
    after: int = 0,
    wait: float = 0,
    locale: Optional[str] = None,
):
    """Chooser order and service notices. Does not read or write model settings.

    ``wait`` is one bounded read for a revision newer than ``after``. It does not start another fetch.
    """
    from backend.core.sponsor_promo_client import get_client
    client = get_client()
    if wait > 0:
        return client.wait_for_change(after, min(wait, 3), locale=locale)
    return client.view(trigger=trigger or 'settings', locale=locale)


@router.put('/ai-models')
def put_ai_models(body: ModelSettingsUpdate):
    try:
        saved = ai_models.save(body, edited_fields=body.edited_fields)
        from backend.core import quota_precheck
        from backend.core.llm_concurrency import set_user_limit

        set_user_limit(
            saved.get('llm_max_concurrency', 4),
            revision=saved.get('revision'),
        )
        quota_precheck.clear_cache()
        return saved
    except ai_models.SettingsConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        from backend.core.log_redaction import redact_text
        raise HTTPException(status_code=422, detail=redact_text(str(exc))) from exc


def check_desktop_mode(relaxed: bool = False):
    """Desktop 모드인지 확인
    relaxed=True이면 제한을 완화해 내부 테스트 설치 패키지/개발 환경의 호출을 허용한다(경고를 반환하되 차단하지 않음).

    데스크톱 셸 / 로컬 파일 시스템에 실제로 의존하는 엔드포인트만 필요로 한다(데이터 디렉터리 이전, 백업 복원, 가져오기·내보내기, 클라이언트 설정 동기화).
    settings.json 읽기·쓰기, 연결 테스트, 현재 제공자 조회 같은 설정 엔드포인트는 Docker / 로컬 스크립트 모드에서도 똑같이 유효하다:
    settings.json 파일은 `get_data_directory()`에 있고, API 프로세스와 Celery worker 모두 mtime 기준으로 핫 리로드한다.
    예전에는 이 엔드포인트들도 400으로 차단되어 Docker 사용자는 .env만 수정할 수 있었다(issue #100).
    """
    if not is_desktop_mode():
        if relaxed:
            return False
        raise HTTPException(status_code=400, detail="이 엔드포인트는 Desktop 모드에서만 사용할 수 있습니다")


def _effective_llm_settings() -> Dict[str, Any]:
    """LLM 매니저에 실제로 적용되는 provider / model / base_url(settings.json 우선, 그다음 환경 변수).
    가져오지 못하면 빈 dict를 반환하고, 호출자는 기본값으로 되돌아간다."""
    try:
        from backend.core.llm_manager import get_llm_manager
        return get_llm_manager().get_current_provider_info()
    except Exception as e:  # noqa: BLE001
        logger.debug("LLM 매니저 상태 읽기 실패, 설정 페이지는 기본값 사용: %s", sanitize_exception_text(type(e).__name__))
        return {}


def _mask_api_key(key: str) -> str:
    raw = (key or "").strip()
    if not raw:
        return ""
    if len(raw) <= 8:
        return "*" * len(raw)
    return f"{raw[:4]}…{raw[-4:]}"


def _is_masked_api_key(value: str, existing: str = "") -> bool:
    """True when incoming value is a masked placeholder rather than a real new secret."""
    v = (value or "").strip()
    if not v:
        return False
    if existing and v == _mask_api_key(existing):
        return True
    if "…" in v or "..." in v or "•" in v or "****" in v:
        return True
    return set(v) <= {"*"}


def _mask_settings_keys(settings: DesktopSettings) -> DesktopSettings:
    """Return a copy of DesktopSettings with every API key field masked (never plaintext)."""
    masked_keys = {
        field_name: _mask_api_key(getattr(settings.api.api_keys, field_name, "") or "")
        for field_name in ApiKeys.model_fields
    }
    return settings.model_copy(
        update={
            "api": settings.api.model_copy(
                update={"api_keys": ApiKeys(**masked_keys)}
            )
        }
    )


def _merge_preserved_api_keys(incoming: DesktopSettings, existing: DesktopSettings) -> DesktopSettings:
    """Preserve real stored secrets when PUT submits masked values back from the client."""
    merged_keys: Dict[str, str] = {}
    for field_name in ApiKeys.model_fields:
        new_val = getattr(incoming.api.api_keys, field_name, "") or ""
        old_val = getattr(existing.api.api_keys, field_name, "") or ""
        if _is_masked_api_key(new_val, old_val):
            merged_keys[field_name] = old_val
        else:
            merged_keys[field_name] = new_val
    return incoming.model_copy(
        update={
            "api": incoming.api.model_copy(
                update={"api_keys": ApiKeys(**merged_keys)}
            )
        }
    )


def _write_settings_atomic(settings_file: Path, data: Dict[str, Any]) -> None:
    """Atomically write settings.json with 0600 permissions."""
    import uuid
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    temp = settings_file.with_suffix("." + uuid.uuid4().hex + ".tmp")
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(temp, settings_file)
    finally:
        temp.unlink(missing_ok=True)


def _raw_disk_sealed_api_keys(settings_file: Path) -> Dict[str, str]:
    """Return on-disk sealed envelopes for settings.json api.api_keys fields."""
    from backend.core.secret_store import is_sealed

    if not settings_file.exists():
        return {}
    try:
        doc = json.loads(settings_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    api = doc.get("api") if isinstance(doc, dict) else None
    keys = api.get("api_keys") if isinstance(api, dict) else None
    if not isinstance(keys, dict):
        return {}
    return {
        k: v for k, v in keys.items()
        if isinstance(k, str) and isinstance(v, str) and is_sealed(v)
    }


def _seal_settings_dict(
    data: Dict[str, Any],
    data_dir: Path,
    *,
    preserved_unreadable: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Return a shallow-copied settings dict with all non-empty api.api_keys sealed."""
    from backend.core.secret_store import seal_secret

    api = data.get("api")
    if not isinstance(api, dict) or not isinstance(api.get("api_keys"), dict):
        return data
    sealed_keys: Dict[str, Any] = {}
    for k, v in api["api_keys"].items():
        if isinstance(v, str) and v:
            sealed_keys[k] = seal_secret(v, data_dir=data_dir)
        elif preserved_unreadable and k in preserved_unreadable:
            sealed_keys[k] = preserved_unreadable[k]
        else:
            sealed_keys[k] = v
    return {**data, "api": {**api, "api_keys": sealed_keys}}


def _load_raw_settings() -> DesktopSettings:
    """Load unmasked DesktopSettings from settings.json or environment/config defaults (strictly read-only)."""
    from backend.core.secret_store import is_sealed, unseal_secret

    config = get_desktop_config()
    settings_file = config.paths.data_dir / "settings.json"
    logger.debug("설정 파일 존재: %s", settings_file.exists())

    if settings_file.exists():
        try:
            with open(settings_file, 'r', encoding='utf-8') as f:
                saved_settings = json.load(f)
            api_section = saved_settings.get("api") if isinstance(saved_settings, dict) else None
            raw_keys = api_section.get("api_keys") if isinstance(api_section, dict) else None
            if isinstance(raw_keys, dict):
                unsealed_keys: Dict[str, Any] = {
                    k: (unseal_secret(v, data_dir=settings_file.parent) if isinstance(v, str) and is_sealed(v) else v)
                    for k, v in raw_keys.items()
                }
                unsealed_doc = {
                    **saved_settings,
                    "api": {**api_section, "api_keys": unsealed_keys},
                }
            else:
                unsealed_doc = saved_settings
            return DesktopSettings(**unsealed_doc)
        except Exception as e:
            logger.warning("설정 파일 읽기 실패, 기본 설정으로 되돌림: %s", sanitize_exception_text(type(e).__name__))

    effective = _effective_llm_settings()
    paths = PathSettings(
        data_directory=str(config.paths.data_dir),
        cache_directory=str(config.paths.cache_dir),
        temp_directory=str(config.paths.temp_dir),
    )
    return DesktopSettings(
        basic=BasicSettings(
            app_name=config.app_name,
            app_version=config.app_version,
            debug_mode=config.debug_mode,
            auto_start=True,
        ),
        service=ServiceSettings(
            host=config.host,
            port=config.port,
            max_memory_usage=config.max_memory_usage,
        ),
        api=ApiSettings(
            api_keys=ApiKeys(
                dashscope=config.dashscope_api_key,
                openai=config.openai_api_key,
                gemini=config.gemini_api_key,
                siliconflow=config.siliconflow_api_key,
                deepseek=os.getenv("API_DEEPSEEK_API_KEY", ""),
                kimi=os.getenv("API_KIMI_API_KEY", ""),
                glm=os.getenv("API_GLM_API_KEY", ""),
                grok=os.getenv("API_GROK_API_KEY", ""),
                infistar=os.getenv("API_INFISTAR_API_KEY", ""),
                api88=os.getenv("API_API88_API_KEY", "") or os.getenv("API88_API_KEY", ""),
                apimart=os.getenv("API_APIMART_API_KEY", "") or os.getenv("APIMART_API_KEY", ""),
                cometapi=os.getenv("API_COMETAPI_API_KEY", ""),
                novita=os.getenv("API_NOVITA_API_KEY", ""),
                poyo="",
                seed=os.getenv("API_SEED_API_KEY", "") or os.getenv("ARK_API_KEY", ""),
                jimeng_access=getattr(config, "jimeng_access_key", "") or "",
                jimeng_secret=getattr(config, "jimeng_secret_key", "") or "",
            ),
            api_provider=effective.get("provider") or "dashscope",
            api_base_url=effective.get("base_url") or "",
            api_model=effective.get("model") or config.default_model,
            api_max_tokens=config.max_tokens,
            api_timeout=config.timeout,
        ),
        processing=ProcessingSettings(
            processing_chunk_size=config.chunk_size,
            processing_min_score=config.min_score_threshold,
            processing_max_clips=config.max_clips_per_collection,
            processing_max_retries=config.max_retries,
        ),
        logs=LogSettings(
            log_level=config.log_level,
            log_retention_days=config.log_retention_days,
        ),
        paths=paths,
    )


@router.get("/", response_model=DesktopSettings)
async def get_settings():
    """모든 설정 가져오기(API Key는 일괄 마스킹하며 평문 키는 절대 반환하지 않음)"""
    try:
        return _mask_settings_keys(_load_raw_settings())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"설정 조회 실패: {sanitize_exception_text(e)}")


@router.post("/paths/data-directory", response_model=Dict[str, Any])
def update_data_directory(
    payload: Optional[UpdateDataDirRequest] = Body(default=None),
    new_path: Optional[str] = Query(default=None, description="새 데이터 디렉터리 경로(기존 쿼리 파라미터 호환)"),
    migrate_data: bool = Query(default=True, description="기존 디렉터리 데이터 이전 여부(기존 쿼리 파라미터 호환)"),
):
    """데이터 디렉터리 업데이트(데이터 이전은 선택). JSON Body와 쿼리 파라미터 호출을 모두 지원한다."""
    target_path = payload.new_data_directory if payload is not None else new_path
    migrate = payload.migrate if payload is not None else migrate_data
    if not target_path or not target_path.strip():
        raise HTTPException(status_code=422, detail="대상 데이터 디렉터리 경로가 없습니다 (new_data_directory / new_path)")

    is_desktop = check_desktop_mode(relaxed=True)
    try:
        config = get_desktop_config()
        result = config.set_data_dir(Path(target_path), migrate_from_old=migrate)
        paths = {
            "data_directory": str(config.paths.data_dir),
            "cache_directory": str(config.paths.cache_dir),
            "temp_directory": str(config.paths.temp_dir),
            "database_url": config.paths.database_url,
        }
        resp = {
            "message": "데이터 디렉터리 업데이트 성공",
            "new_path": str(config.paths.data_dir),
            "result": result,
            "paths": paths,
        }
        if not is_desktop:
            resp["warning"] = "현재 Desktop 모드가 아니지만 경로 설정은 업데이트되었습니다"
        return resp
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"데이터 디렉터리 업데이트 실패: {str(e)}")

@router.get("/paths/data-directory")
async def get_data_directory_info():
    """데이터 디렉터리 정보 가져오기"""
    check_desktop_mode()
    
    try:
        from backend.core.desktop_config import get_data_dir_info
        
        return get_data_dir_info()
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"데이터 디렉터리 정보 조회 실패: {str(e)}")

@router.put("/", response_model=Dict[str, Any])
async def update_settings(settings: DesktopSettings):
    """설정 업데이트(마스킹 자리표시 값이 전달되면 저장된 실제 API Key를 자동으로 유지)"""
    try:
        existing = _load_raw_settings()
        settings = _merge_preserved_api_keys(settings, existing)
        config = get_desktop_config()
        
        # 설정 업데이트
        config.debug_mode = settings.basic.debug_mode
        config.host = settings.service.host
        config.port = settings.service.port
        config.max_memory_usage = settings.service.max_memory_usage
        
        # API 설정 업데이트
        config.dashscope_api_key = settings.api.api_keys.dashscope
        config.openai_api_key = settings.api.api_keys.openai
        config.gemini_api_key = settings.api.api_keys.gemini
        config.siliconflow_api_key = settings.api.api_keys.siliconflow
        config.default_model = settings.api.api_model
        config.max_tokens = settings.api.api_max_tokens
        config.timeout = settings.api.api_timeout
        
        # 처리 설정 업데이트
        config.chunk_size = settings.processing.processing_chunk_size
        config.min_score_threshold = settings.processing.processing_min_score
        config.max_clips_per_collection = settings.processing.processing_max_clips
        config.max_retries = settings.processing.processing_max_retries
        
        # 로그 설정 업데이트
        config.log_level = settings.logs.log_level
        
        # 설정을 파일에 저장(API Key는 암호화해 디스크에 기록하며 권한은 0600. 기존 디스크의 암호문을 일시적으로 복호화할 수 없어 빈 값으로 읽혔고 이번에 새 값도 입력하지 않았다면 기존 암호문을 그대로 유지)
        settings_file = config.paths.data_dir / "settings.json"
        disk_sealed = _raw_disk_sealed_api_keys(settings_file)
        preserved_unreadable = {
            field_name: envelope
            for field_name, envelope in disk_sealed.items()
            if not (getattr(existing.api.api_keys, field_name, "") or "")
            and not (getattr(settings.api.api_keys, field_name, "") or "")
        }
        _write_settings_atomic(
            settings_file,
            _seal_settings_dict(
                settings.dict(),
                settings_file.parent,
                preserved_unreadable=preserved_unreadable,
            ),
        )

        # 이 프로세스의 LLM 매니저를 새 provider / base_url / 모델로 즉시 전환(worker 프로세스는 mtime으로 자동 리로드)
        try:
            from backend.core.llm_manager import get_llm_manager
            get_llm_manager()._reload_if_settings_changed()
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM 매니저 새로고침 실패(다음 호출 때 자동으로 다시 로드됨): %s", sanitize_exception_text(type(e).__name__))
        
        # 중요: 메인 설정 파일을 저장해 API key 등 핵심 설정이 영속적으로 보존되게 한다
        from backend.core.desktop_config import save_desktop_config
        if not save_desktop_config(config):
            raise HTTPException(status_code=500, detail="메인 설정 파일 저장 실패")
        
        return {"message": "설정 업데이트 성공", "settings_file": str(settings_file)}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"설정 업데이트 실패: {str(e)}")


@router.get("/current-provider")
async def get_current_provider():
    """현재 제공자 정보 가져오기"""
    try:
        # LLM 매니저의 실제 상태를 기준으로 한다(설정 페이지에서 저장한 settings.json을 읽기 때문),
        # dashscope를 고정으로 반환하지 않는다. 그러면 설정 페이지를 열 때마다 "되돌아가" 통의천문(通义千问)이 선택되어 버린다.
        from backend.core.llm_manager import get_llm_manager
        info = get_llm_manager().get_current_provider_info()
        display_name = info.get("display_name") or info.get("provider") or "阿里通义千问"
        provider_info = {
            "provider": info.get("provider") or "dashscope",
            "model": info.get("model") or "qwen-plus",
            "available": bool(info.get("available")),
            "display_name": display_name,
            "description": f"{display_name} 모델 서비스",
        }
        if info.get("base_url"):
            provider_info["base_url"] = info["base_url"]
        
        return provider_info
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"현재 제공자 정보 조회 실패: {str(e)}")
