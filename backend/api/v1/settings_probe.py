"""Model discovery, model catalog listing, and connectivity probe endpoints for /api/v1/settings."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body, HTTPException

from backend.core.llm_telemetry import sanitize_exception_text
from backend.services import ai_model_settings as ai_models

from .settings_schemas import (
    ConnectionModelsRequest,
    ConnectionTestRequest,
    DesktopSettings,
    TestApiRequest,
)

logger = logging.getLogger(__name__)


async def discover_connection_models(body: ConnectionModelsRequest):
    from backend.core.model_registry import discover
    try:
        connection = ai_models.resolve_secret(body.connection, ai_models.for_editing())
        return await discover(connection, body.refresh)
    except ValueError as exc:
        from backend.core.log_redaction import redact_text
        raise HTTPException(status_code=422, detail=redact_text(str(exc))) from exc


def fetch_connection_model_list(body: Any = Body(default=None)):
    """Custom-provider and settings 'fetch list': GET /models, intersect, backfill.

    Never returns keys, full URLs, or upstream response text.
    """
    from backend.services.provider_validation import fetch_list_for_connection
    try:
        request = ConnectionModelsRequest.model_validate(body)
        connection = ai_models.resolve_secret(request.connection, ai_models.for_editing())
        return fetch_list_for_connection(connection).as_api()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid provider connection") from exc
    except Exception:
        from backend.core.provider_model_fetch import FETCH_LIST_FAILED
        from backend.core.upstream_errors import hint_key_for
        return {
            'ok': False, 'success': False, 'models': [], 'recommended': {},
            'truncated': False, 'source': 'empty', 'error_type': 'unknown',
            'hint_key': hint_key_for('unknown'), 'message_key': FETCH_LIST_FAILED,
            'base_url_host': 'unknown',
        }


def test_connection_assignment(body: ConnectionTestRequest):
    from backend.services.provider_validation import (
        validate_connection,
        validate_connection_with_probe,
    )
    source = None
    try:
        connection = ai_models.resolve_secret(body.connection, ai_models.for_editing())
        from backend.services.studio.failure_identity import (
            config_source as _config_source,
        )
        source = _config_source(connection.provider, connection.base_url, body.model)
        if body.purpose in ('cover', 'transcription'):
            result = validate_connection(connection, body.model, purpose=body.purpose)
            if body.purpose == 'cover' and connection.image_base_url:
                # The normalised image endpoint must not replace the chat address.
                result.normalized_base_url = connection.base_url
        else:
            # F2: trial probe is analysis-only; vision path stays on quick then vision probe below.
            probe = body.probe_kind if body.purpose == 'analysis' else 'quick'
            result = validate_connection_with_probe(
                connection, body.model,
                purpose='analysis',
                probe_kind=probe,
                language=body.language,
            )
        if result.ok:
            from backend.core import quota_precheck
            quota_precheck.clear_cache()
        if (body.vision or body.purpose == 'vision') and body.purpose in ('analysis', 'vision') and result.ok:
            from backend.core.connection_test_codes import (
                safe_http_status,
                vision_error_code,
            )
            from backend.core.failure_codes import UserFacingError
            from backend.services.provider_validation import VISION_BLOCK_MESSAGE
            from backend.services.studio.failure_identity import connection_identity
            from backend.services.studio.intelligence import VisionRequestError
            from backend.services.studio.vision_settings import (
                VisionSettingsInput,
                test,
                testing_identity,
            )
            tested_model = (getattr(result, 'validated_model', '') or body.model).strip()
            endpoint = ai_models.chat_endpoint(connection, tested_model)
            # the tested connection's own identity, never inferred from its hostname.
            vision = None
            vision_status = None
            try:
                with testing_identity(connection_identity(connection, tested_model)):
                    vision_input = VisionSettingsInput(mode='custom', **endpoint)
                    if endpoint.get('auth_mode') == 'oauth_siwc':
                        vision = test(
                            vision_input,
                            auth_mode='oauth_siwc',
                            connection_id=str(endpoint.get('connection_id') or connection.id),
                        )
                    else:
                        vision = test(vision_input)
            except VisionRequestError as exc:
                vision_status = exc.http_status
                if (
                    exc.http_status in (401, 402, 403, 429)
                    or (exc.http_status is not None and 500 <= exc.http_status <= 599)
                    or exc.code in ('timeout', 'connection')
                ):
                    raise
            except (UserFacingError, ValueError):
                vision = {'ok': False}
            if not (isinstance(vision, dict) and (vision.get('success') or vision.get('ok'))):
                payload = result.as_api()
                rec = dict(payload.get('recommended') or {})
                vision_alts = [m for m in (rec.get('vision') or []) if m != tested_model]
                if not vision_alts:
                    from backend.core.provider_presets import candidates_for
                    pool = [m for m in candidates_for(connection.provider, 'vision') if m != tested_model]
                    if result.model_ids:
                        known = set(result.model_ids)
                        vision_alts = [m for m in pool if m in known][:3] or pool[:3]
                    else:
                        vision_alts = pool[:3]
                if vision_alts:
                    rec['vision'] = vision_alts
                payload.update(
                    success=False, ok=False, result='failed',
                    error_type='vision_unsupported', hint_key=VISION_BLOCK_MESSAGE,
                    error_code=vision_error_code(vision),
                    recommended=rec,
                    http_status=safe_http_status(vision_status), config_source=source,
                )
                return payload
        return {**result.as_api(), 'config_source': source}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        from backend.core.connection_test_codes import (
            connection_test_error_code,
            safe_http_status,
        )
        from backend.core.upstream_errors import (
            classify_exception,
            http_error_parts,
            network_kind_of,
        )
        logger.warning(
            "Provider connection test hit unexpected exception: provider=%s exc=%s",
            body.connection.provider,
            type(exc).__name__,
        )
        classified = classify_exception(exc)
        status = http_error_parts(exc)[0]
        return {
            'success': False, 'ok': False, 'result': 'transient' if classified.retryable else 'failed',
            'error_type': classified.error_type.value, 'hint_key': classified.hint_key, 'models': [],
            'error_code': connection_test_error_code(
                classified.error_type.value,
                http_status=status,
                network_kind=network_kind_of(exc),
            ),
            'http_status': safe_http_status(status), **({'config_source': source} if source else {}),
        }


async def test_api_connection(request: TestApiRequest):
    """API 연결 테스트"""
    try:
        from backend.core.cloud_presets import resolve_cloud_preset
        from backend.core.llm_providers import (
            OPENAI_OFFICIAL_BASE_URL,
            normalize_base_url,
        )
        from backend.core.local_presets import resolve_provider
        # ollama / lmstudio 프리셋 → openai + 기본 주소
        requested_provider = request.provider
        cloud = resolve_cloud_preset(request.provider, request.base_url)
        if cloud:
            resolved_provider, resolved_base_url, _preset = cloud
        else:
            resolved_provider, resolved_base_url, _preset = resolve_provider(request.provider, request.base_url)
        request.provider = resolved_provider
        custom_base_url = normalize_base_url(resolved_base_url) if request.provider == "openai" else ""
        if custom_base_url == OPENAI_OFFICIAL_BASE_URL:
            custom_base_url = ""

        # 공식 서비스에서만 key 형식을 검증한다. 자체 구축한 OpenAI 호환 서비스(Ollama / vLLM 등)는 key가 필요 없는 경우가 많다
        if not custom_base_url:
            if not request.api_key or len(request.api_key.strip()) < 10:
                return {
                    "success": False,
                    "error": "API Key가 비어 있거나 너무 짧습니다. 입력을 확인하세요",
                    "provider": request.provider,
                }
            if request.provider in ["dashscope", "openai"] and not request.api_key.startswith("sk-"):
                return {
                    "success": False,
                    "error": f"{request.provider} API Key 형식이 올바르지 않을 수 있습니다. 보통 'sk-'로 시작합니다",
                    "provider": request.provider,
                }

        model_kwargs = {"model_name": request.model} if request.model else {}

        # 제공자에 따라 API 연결 테스트
        if request.provider == "dashscope":
            from backend.core.llm_providers import DashScopeProvider
            # 해외 사이트 주소는 호환 모드로 처리한다(#45). 비어 있으면 중국 사이트 native SDK
            dashscope_base_url = normalize_base_url(request.base_url) or None
            provider_instance = DashScopeProvider(api_key=request.api_key, base_url=dashscope_base_url, **model_kwargs)
        elif request.provider == "openai":
            from backend.core.llm_providers import OpenAIProvider
            provider_instance = OpenAIProvider(api_key=request.api_key, base_url=custom_base_url or None, **model_kwargs)
        elif request.provider == "gemini":
            from backend.core.llm_providers import GeminiProvider
            provider_instance = GeminiProvider(api_key=request.api_key, **model_kwargs)
        elif request.provider == "siliconflow":
            from backend.core.llm_providers import SiliconFlowProvider
            provider_instance = SiliconFlowProvider(api_key=request.api_key, **model_kwargs)
        else:
            raise HTTPException(status_code=400, detail="지원하지 않는 API 제공자입니다")

        # 연결 테스트(스레드 풀에서 실행해 asyncio 이벤트 루프와 /health 프로브가 막히지 않게 함)
        from starlette.concurrency import run_in_threadpool
        test_result = await run_in_threadpool(provider_instance.test_connection)

        if test_result:
            return {
                "success": True,
                "message": "API 연결 테스트 성공",
                "provider": requested_provider,
            }
        error_msg = "API 연결 테스트에 실패했습니다"
        if request.provider == "dashscope":
            error_msg += ". API Key가 올바른지 확인하세요. DashScope API Key는 보통 'sk-'로 시작합니다"
        elif request.provider == "openai" and custom_base_url:
            error_msg += f". API 주소 {custom_base_url}에 접속할 수 있는지, 모델 이름이 존재하는지, 해당 서비스에 API Key가 필요한지 확인하세요"
        elif request.provider == "openai":
            error_msg += ". API Key가 올바른지 확인하세요. OpenAI API Key는 보통 'sk-'로 시작합니다"
        elif request.provider in ("gemini", "siliconflow"):
            error_msg += ". API Key가 올바른지 확인하세요"
        return {
            "success": False,
            "error": error_msg,
            "provider": request.provider,
        }

    except Exception as e:
        logger.error("API 연결 테스트 예외: %s", sanitize_exception_text(type(e).__name__))
        return {
            "success": False,
            "error": f"API 연결 테스트에 실패했습니다: {e!s}",
            "provider": request.provider,
        }


def _saved_provider_api_key(settings: DesktopSettings, provider: str) -> str:
    keys = settings.api.api_keys
    return {
        "dashscope": keys.dashscope,
        "openai": keys.openai,
        "gemini": keys.gemini,
        "siliconflow": keys.siliconflow,
        "deepseek": keys.deepseek,
        "kimi": keys.kimi,
        "glm": keys.glm,
        "grok": keys.grok,
        "infistar": keys.infistar,
        "api88": keys.api88,
        "apimart": keys.apimart,
        "cometapi": keys.cometapi,
        "novita": keys.novita,
        "poyo": keys.poyo,
        "seed": keys.seed,
    }.get((provider or "").strip().lower(), "") or ""


async def get_available_models(
    provider: str = "",
    base_url: str = "",
    api_key: str = "",
    refresh: bool = False,
):
    """
    클라우드 제공자의 모델 드롭다운.

    키가 없으면 내장된 자주 쓰는 목록을 반환하고, 키가 있으면(요청 파라미터 또는 저장된 settings)
    서비스 제공자의 `/models`를 호출해 계정에서 지금 사용할 수 있는 모델을 합친다. `refresh=1`이면 캐시를 건너뛴다.
    """
    try:
        from backend.api.v1 import settings as settings_module
        from backend.core.model_catalog import list_available_models

        key = (api_key or "").strip()
        if not key and provider:
            try:
                settings = settings_module._load_raw_settings()
                key = _saved_provider_api_key(settings, provider).strip()
            except Exception:  # noqa: BLE001
                key = ""
            if key:
                # 저장된 키는 요청이 준 base_url로 보내지 않는다: GET 한 번으로 키를 외부 주소에 넘길 수 있기 때문.
                # 저장된 주소와 같을 때만 쓰고, 아니면 제공자 공식/프리셋 주소로 간다.
                effective = settings_module._effective_llm_settings()
                saved_url = ""
                if str(effective.get("provider") or "").strip().lower() == provider.strip().lower():
                    saved_url = str(effective.get("base_url") or "")
                if (base_url or "").strip().rstrip("/") != saved_url.strip().rstrip("/"):
                    base_url = ""
        result = await list_available_models(
            provider=provider,
            api_key=key,
            base_url=base_url,
            refresh=refresh,
        )
        # 기존 호출자는 {models: {provider: [{name, ...}]}} 형식만 인식하므로 새 필드는 나란히 반환한다
        legacy = {
            name: [{"name": model, "display_name": model} for model in models]
            for name, models in result.catalog.items()
        }
        payload = result.as_dict()
        payload["models_by_provider"] = legacy
        return payload
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"모델 목록 조회 실패: {sanitize_exception_text(e)}")


async def get_local_presets():
    """로컬 모델 프리셋(Ollama / LM Studio): 기본 주소, 기본 모델, 안내 문구."""
    from backend.core.local_presets import presets_as_dicts
    return {"presets": presets_as_dicts()}


def get_provider_quality():
    """Static success and latency tiers. No live provider or PostHog request."""
    from backend.core.provider_quality import public_payload
    return public_payload()


async def list_compatible_models(base_url: str = "", provider: str = "openai", api_key: str = ""):
    """
    OpenAI 호환 서비스(Ollama / LM Studio / vLLM…)가 실제로 제공하는 모델을 나열한다(GET {base_url}/models).
    설정 페이지에서 로컬 프리셋을 선택할 때 모델 드롭다운을 채우는 데 쓰며, 사용자가 `qwen2.5:7b` 같은 이름을 직접 입력하지 않아도 된다.
    """
    from backend.core.llm_providers import is_local_url, normalize_base_url
    from backend.core.local_presets import resolve_provider
    _provider, resolved_base_url, _preset = resolve_provider(provider, base_url)
    url = normalize_base_url(resolved_base_url)
    if not url:
        raise HTTPException(status_code=400, detail="base_url이 없습니다")
    try:
        from starlette.concurrency import run_in_threadpool

        from backend.core.provider_model_fetch import list_account_models
        key = (api_key or "").strip()
        result = await run_in_threadpool(
            list_account_models,
            base_url=url,
            api_key=key,
            provider=provider or "openai",
            auth="none" if is_local_url(url) and not key else "api_key",
        )
        return {
            "reachable": result.ok,
            "base_url": url,
            "models": result.models,
            "error": result.hint_key if not result.ok else None,
            "hint_key": result.hint_key,
            "error_type": result.error_type,
            "message_key": result.message_key,
            "recommended": result.recommended,
            "truncated": result.truncated,
            "base_url_host": result.base_url_host,
        }
    except Exception:  # noqa: BLE001
        from backend.core.upstream_errors import hint_key_for
        return {
            "reachable": False, "base_url": url, "models": [],
            "error": hint_key_for("connection"), "hint_key": hint_key_for("connection"),
            "error_type": "connection",
        }


def register_routes(router: APIRouter) -> None:
    router.add_api_route('/ai-models/discover', discover_connection_models, methods=['POST'])
    router.add_api_route('/ai-models/fetch-list', fetch_connection_model_list, methods=['POST'])
    router.add_api_route('/ai-models/test', test_connection_assignment, methods=['POST'])
    router.add_api_route('/test-api', test_api_connection, methods=['POST'])
    router.add_api_route('/available-models', get_available_models, methods=['GET'])
    router.add_api_route('/local-presets', get_local_presets, methods=['GET'])
    router.add_api_route('/provider-quality', get_provider_quality, methods=['GET'])
    router.add_api_route('/compatible-models', list_compatible_models, methods=['GET'])
