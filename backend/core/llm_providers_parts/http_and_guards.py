"""HTTP client/proxy helpers, timeout budgets, thinking-mode guards, and token-param adapters."""
import re
import threading
import time
from typing import Any, Dict, Optional

from backend.core.failure_logging import failure_logger
from backend.core.llm_providers_parts.base import LLMResponse

logger = failure_logger("backend.core.llm_providers")


def _lp():
    from backend.core import llm_providers

    return llm_providers


OPENAI_OFFICIAL_BASE_URL = "https://api.openai.com/v1"
# 로컬/자체 구축 OpenAI 호환 서비스(Ollama, vLLM, LM Studio 등)는 보통 key를 검증하지 않지만 SDK는 비어 있지 않은 값을 요구한다
OPENAI_COMPATIBLE_PLACEHOLDER_KEY = "EMPTY"
# 통의천문 OpenAI 호환 인터페이스: 중국 사이트 / 국제 사이트 (alibabacloud.com에서 발급한 key는 국제 사이트에만 쓸 수 있다, #45)
DASHSCOPE_CN_COMPATIBLE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DASHSCOPE_INTL_COMPATIBLE_BASE_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"

# OpenAI SDK는 기본 읽기 타임아웃이 600초이고 자동 재시도가 2회(타임아웃도 재시도)다. 클립 선별 바깥에 「사유를 붙인 재시도」가 한 번 더 있고,
# 개요는 call_with_retry의 3회를 거치므로 겹치면 한 구간에서 최악의 경우 한 시간을 기다릴 수 있다. 여기서 타임아웃을 명시하고 SDK 자체 재시도를 1회로 낮춘다
# (429 / 5xx / 연결 끊김에 대한 한 번의 백오프 재시도는 유지), 나머지는 바깥 계층이 업무 의미에 따라 재시도하도록 맡긴다.
LLM_READ_TIMEOUT_SEC = 600.0
LLM_CONNECT_TIMEOUT_SEC = 15.0
LLM_SDK_MAX_RETRIES = 1


def normalize_base_url(base_url: Optional[str]) -> str:
    """공백과 끝의 `/`를 제거하고, 빈 값은 빈 문자열을 반환한다(공식 주소 사용을 뜻함)"""
    return (base_url or "").strip().rstrip("/")


def is_local_url(url: Optional[str]) -> bool:
    """본인 PC / 로컬 네트워크를 가리키는지 여부(Ollama, LM Studio, vLLM의 일반적인 배포 위치).

    이런 주소는 절대 시스템 프록시를 거치면 안 된다. macOS에서 httpx는 시스템 프록시 설정(Clash / Surge 등)을 읽어
    localhost 요청까지 프록시로 보내 버리고, 그 결과 502 / 타임아웃이 나서 사용자는 원인을 전혀 알 수 없다.
    """
    if not url:
        return False
    try:
        import ipaddress
        from urllib.parse import urlparse

        host = (urlparse(url).hostname or "").lower()
    except Exception:  # noqa: BLE001
        return False
    if host in ("localhost", "0.0.0.0", "host.docker.internal") or host.endswith(".local") or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        return False


def _openai_timeout(read: float, *, connect: float):
    """Build a Timeout compatible with the installed openai SDK (httpx2 on openai>=3, httpx on older)."""
    try:
        import openai

        timeout_cls = getattr(openai, "Timeout", None)
        if timeout_cls is not None:
            return timeout_cls(read, connect=connect)
    except ImportError:
        pass
    try:
        import httpx

        return httpx.Timeout(read, connect=connect)
    except ImportError:  # pragma: no cover - httpx/httpx2 ships with openai
        return read


def _openai_http_client(**kwargs):
    """Build an HTTP client compatible with openai.OpenAI(http_client=...)."""
    try:
        import openai

        client_cls = getattr(openai, "DefaultHttpxClient", None)
        if client_cls is not None:
            return client_cls(**kwargs)
    except ImportError:
        pass
    import httpx

    return httpx.Client(**kwargs)


def _has_system_proxy() -> bool:
    try:
        import urllib.request

        return bool(urllib.request.getproxies())
    except Exception:  # noqa: BLE001
        return False


def _is_proxy_connect_error(error: BaseException) -> bool:
    try:
        import httpx

        if isinstance(error, (httpx.ProxyError, httpx.ConnectError, httpx.ConnectTimeout)):
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        import requests

        if isinstance(error, (requests.exceptions.ProxyError, requests.exceptions.ConnectionError)):
            return True
    except Exception:  # noqa: BLE001
        pass
    name = type(error).__name__.lower()
    if any(tok in name for tok in ("proxyerror", "connecterror", "apiconnectionerror")):
        return True
    cause = getattr(error, "__cause__", None)
    return isinstance(cause, BaseException) and cause is not error and _is_proxy_connect_error(cause)


def _should_retry_direct_without_proxy(error: BaseException, base_url: Optional[str]) -> bool:
    """Match provider_validation: retry once with trust_env=False when a stale system proxy breaks a cloud call."""
    if is_local_url(base_url):
        return False
    return _is_proxy_connect_error(error) and _has_system_proxy()


def make_openai_http_client(base_url: Optional[str]):
    """로컬 주소 → 환경 / 시스템 프록시를 신뢰하지 않는 HTTP 클라이언트. 그 외는 None을 반환(SDK 기본값 사용)."""
    if not is_local_url(base_url):
        return None
    try:
        return _lp()._openai_http_client(trust_env=False)
    except Exception:  # noqa: BLE001
        return None


# DeepSeek은 사고 모드가 기본으로 켜져 있고(effort가 high), 추론 token은 출력으로 과금되며 1회 출력 상한은 384K다.
# 클립 분석에는 구조화된 결과만 필요하다. 끄지 않으면 몇 시간 분량의 자막을 여러 블록으로 나눠 여러 단계로 호출하므로 청구액이 눈에 보이는 답변보다 훨씬 커진다.
DEEPSEEK_COMPLETION_TOKEN_CAP = 16384


def is_deepseek_endpoint(base_url: Optional[str]) -> bool:
    return "api.deepseek.com" in (base_url or "").lower()


def deepseek_chat_kwargs(base_url: Optional[str], request: Dict[str, Any]) -> Dict[str, Any]:
    """공식 DeepSeek의 기본 사고 모드를 끄고, 지정되지 않은 출력에는 상한을 건다.

    호출자가 이미 넘긴 max_tokens(예: 연결 테스트의 1)는 그대로 둔다.
    api.deepseek.com이 아닌 호환 인터페이스는 요청 본문을 바꾸지 않아, thinking 필드를 이를 모르는 서비스에 보내지 않게 한다.
    """
    if not is_deepseek_endpoint(base_url):
        return request
    guarded = dict(request)
    extra = dict(guarded.get("extra_body") or {})
    extra.setdefault("thinking", {"type": "disabled"})
    guarded["extra_body"] = extra
    if guarded.get("max_tokens") is None:
        guarded["max_tokens"] = DEEPSEEK_COMPLETION_TOKEN_CAP
    return guarded


# 바이롄(DashScope)의 Qwen3.5–3.8 하이브리드 사고 모델은 사고가 기본으로 켜져 있고, 추론 token이 출력으로 과금되며 매우 느리다:
# RC156 Win QA #18에서 qwen3.8-flash는 클립 선별 호출 한 번에 출력 token 43,055개를 쓰고도 255자짜리 답변만 얻었으며 578초가 걸렸다.
# 클립 / 경계 / 패키징 모두 구조화된 결과만 필요하므로 DeepSeek처럼 요청 단위로 사고를 끈다(enable_thinking=false).
QWEN_HYBRID_THINKING_MODELS = frozenset({
    # Qwen4
    "qwen4-max",
    # Qwen3.8
    "qwen3.8-max", "qwen3.8-max-0902", "qwen3.8-flash", "qwen3.8-27b",
    # Qwen3.7 (qwen3.7-max-preview / qwen3.7-max-2026-05-17은 사고 전용이므로 여기에 포함하지 않음)
    "qwen3.7-max", "qwen3.7-max-2026-05-20", "qwen3.7-max-2026-06-08",
    "qwen3.7-plus", "qwen3.7-plus-2026-05-26", "qwen3.7-flash", "qwen3.7-flash-2026-07-15",
    # Qwen3.6
    "qwen3.6-max-preview", "qwen3.6-plus", "qwen3.6-plus-2026-04-02", "qwen3.6-flash", "qwen3.6-flash-2026-04-16",
    # Qwen3.5
    "qwen3.5-plus", "qwen3.5-plus-2026-02-15", "qwen3.5-flash", "qwen3.5-flash-2026-02-23",
    "qwen3.5-397b-a17b", "qwen3.5-122b-a10b", "qwen3.5-27b", "qwen3.5-35b-a3b",
})


def is_dashscope_endpoint(base_url: Optional[str]) -> bool:
    """바이롄 공식 주소: dashscope[-intl/-us…].aliyuncs.com 및 업무 공간 전용 *.maas.aliyuncs.com.

    빈 주소는 해당하지 않는다(OpenAIProvider의 빈 주소는 OpenAI 공식). 중계, 프록시, 로컬 서비스도 해당하지 않는다.
    """
    from urllib.parse import urlparse

    raw = (base_url or "").strip()
    if not raw:
        return False
    host = (urlparse(raw if "://" in raw else "https://" + raw).hostname or "").lower()
    if host.endswith(".maas.aliyuncs.com"):
        return True
    return host.endswith(".aliyuncs.com") and host.split(".", 1)[0].startswith("dashscope")


def disables_qwen_thinking(model: Optional[str], base_url: Optional[str]) -> bool:
    """이번 요청에 enable_thinking=false를 붙일지 여부: 목록에 있는 Qwen 하이브리드 사고 모델 + 바이롄 주소."""
    return (model or "").strip().lower() in QWEN_HYBRID_THINKING_MODELS and is_dashscope_endpoint(base_url)


def dashscope_chat_kwargs(base_url: Optional[str], request: Dict[str, Any]) -> Dict[str, Any]:
    """OpenAI SDK 요청: 목록에 있는 모델은 extra_body에서 사고를 끈다. 호출자가 직접 enable_thinking을 줬다면 바꾸지 않는다."""
    if not disables_qwen_thinking(request.get("model"), base_url):
        return request
    guarded = dict(request)
    extra = dict(guarded.get("extra_body") or {})
    extra.setdefault("enable_thinking", False)
    guarded["extra_body"] = extra
    return guarded


_KNOWN_THINKING_RELAY_HOSTS = frozenset({
    "apimart.ai",
    "88api.ai",
    "infistar.ai",
    "infistar.cc",
    "siliconflow.cn",
    "openrouter.ai",
    "poyo.ai",
    "cometapi.com",
    "novita.ai",
})


def is_known_thinking_relay(base_url: Optional[str]) -> bool:
    """Known preset OpenAI-compatible gateways that route Qwen/DeepSeek hybrid thinking models."""
    from urllib.parse import urlparse

    raw = (base_url or "").strip()
    if not raw:
        return False
    host = (urlparse(raw if "://" in raw else "https://" + raw).hostname or "").lower()
    return any(host == suffix or host.endswith("." + suffix) for suffix in _KNOWN_THINKING_RELAY_HOSTS)


def relay_thinking_chat_kwargs(base_url: Optional[str], request: Dict[str, Any]) -> Dict[str, Any]:
    """Disable default deep thinking for allowlisted Qwen/DeepSeek models on known preset relays.

    Unknown custom proxies remain unchanged so strict proxies never receive unexpected keys.
    If a known relay rejects the thinking parameter with HTTP 400, OpenAIProvider.call() strips
    it and retries once.
    """
    if not is_known_thinking_relay(base_url):
        return request
    raw_model = (request.get("model") or "").strip().lower()
    bare_model = raw_model.rsplit("/", 1)[-1]
    if thinking_param_rejected(base_url, bare_model):
        return request
    if bare_model in QWEN_HYBRID_THINKING_MODELS:
        guarded = dict(request)
        extra = dict(guarded.get("extra_body") or {})
        extra.setdefault("enable_thinking", False)
        guarded["extra_body"] = extra
        return guarded
    if bare_model.startswith("deepseek-") and "reasoner" not in bare_model and "r1" not in bare_model and "thinking" not in bare_model:
        guarded = dict(request)
        extra = dict(guarded.get("extra_body") or {})
        extra.setdefault("thinking", {"type": "disabled"})
        guarded["extra_body"] = extra
        if guarded.get("max_tokens") is None:
            guarded["max_tokens"] = DEEPSEEK_COMPLETION_TOKEN_CAP
        return guarded
    return request


_thinking_rejection_lock = threading.Lock()
_THINKING_REJECTION_TTL_SEC = 600.0


def _thinking_rejection_key(base_url: Optional[str], model: Optional[str]) -> tuple[str, str]:
    bare = (model or "").strip().lower().rsplit("/", 1)[-1]
    return (normalize_base_url(base_url), bare)


def thinking_param_rejected(base_url: Optional[str], model: Optional[str]) -> bool:
    lp = _lp()
    key = _thinking_rejection_key(base_url, model)
    now = time.monotonic()
    with _thinking_rejection_lock:
        recorded = lp._THINKING_PARAM_REJECTED.get(key)
        if recorded is None:
            return False
        if now - recorded >= _THINKING_REJECTION_TTL_SEC:
            lp._THINKING_PARAM_REJECTED.pop(key, None)
            return False
        return True


def record_thinking_param_rejection(base_url: Optional[str], model: Optional[str]) -> None:
    lp = _lp()
    key = _thinking_rejection_key(base_url, model)
    if not key[0] and not key[1]:
        return
    with _thinking_rejection_lock:
        lp._THINKING_PARAM_REJECTED[key] = time.monotonic()


def clear_thinking_param_rejection_cache() -> None:
    lp = _lp()
    with _thinking_rejection_lock:
        lp._THINKING_PARAM_REJECTED.clear()


def _ollama_thinking_chat_kwargs(base_url: Optional[str], request: Dict[str, Any]) -> Dict[str, Any]:
    """Disable default deep thinking on local Ollama hybrid models (Qwen3/3.5, Gemma4) for structured JSON steps.

    Sends both Ollama's OpenAI-compatible ``reasoning_effort: "none"`` and extension ``think: False``
    so thinking is disabled across Ollama versions. If an older Ollama or local server rejects either
    parameter with HTTP 400, OpenAIProvider.call() / vision_call() strips them, caches the rejection
    for ``(base_url, model)``, and retries once.
    """
    if not is_local_url(base_url):
        return request
    raw_model = (request.get("model") or "").strip().lower()
    bare_model = raw_model.rsplit("/", 1)[-1]
    if not bare_model.startswith(("qwen3", "gemma4", "deepseek-r1", "qwq")):
        return request
    if thinking_param_rejected(base_url, bare_model):
        return request
    guarded = dict(request)
    extra = dict(guarded.get("extra_body") or {})
    extra.setdefault("think", False)
    if "reasoning_effort" not in guarded:
        extra.setdefault("reasoning_effort", "none")
    guarded["extra_body"] = extra
    return guarded


def _strip_thinking_extra_body(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    keys = ("enable_thinking", "thinking", "think", "reasoning_effort")
    extra = payload.get("extra_body")
    has_extra = isinstance(extra, dict) and any(k in extra for k in keys)
    has_top = any(k in payload for k in keys)
    if not has_extra and not has_top:
        return None
    cleaned = {k: v for k, v in payload.items() if k not in keys}
    if has_extra:
        stripped_extra = {k: v for k, v in extra.items() if k not in keys}
        if stripped_extra:
            cleaned["extra_body"] = stripped_extra
        else:
            cleaned.pop("extra_body", None)
    return cleaned


def _rejects_thinking_param(error: Any) -> bool:
    if getattr(error, "status_code", None) != 400:
        return False
    text = str(error or "").lower()
    return any(tok in text for tok in (
        "enable_thinking", "thinking", "think", "reasoning_effort", "reasoning",
        "extra_body", "unrecognized", "unknown parameter", "unsupported",
    ))


def _rejects_response_format_400(error: Any) -> bool:
    if getattr(error, "status_code", None) != 400:
        return False
    text = str(error or "").lower()
    return any(tok in text for tok in (
        "response_format", "json_object", "json_schema", "structured output",
    ))


def guarded_chat_kwargs(base_url: Optional[str], request: Dict[str, Any]) -> Dict[str, Any]:
    """모든 OpenAI 호환 텍스트 요청이 여기를 거친다: DeepSeek, 바이롄 Qwen 및 알려진 프리셋 중계 사이트의 사고 스위치."""
    return relay_thinking_chat_kwargs(base_url, dashscope_chat_kwargs(base_url, deepseek_chat_kwargs(base_url, request)))


def http_chat_body(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Raw HTTP JSON. The OpenAI SDK merges ``extra_body``; httpx/requests do not.

    Connection probes and other direct posts must send ``enable_thinking`` /
    ``thinking`` at the top level, or Qwen and DeepSeek keep their default thinking.
    """
    body = {key: value for key, value in payload.items() if key != "extra_body"}
    extra = payload.get("extra_body")
    if isinstance(extra, dict):
        for key, value in extra.items():
            body.setdefault(key, value)
    return body


def _http_timeout(default_read: float):
    """``(connect, read)`` for one chat POST. The read shrinks to the job budget."""
    from backend.core.job_budget import clip_job_read_timeout

    read = clip_job_read_timeout(default_read)
    return (min(LLM_CONNECT_TIMEOUT_SEC, read), read)


def _native_llm_response(resp: Any, model: str) -> LLMResponse:
    if resp and getattr(resp, "status_code", 200) == 200:
        output = getattr(resp, "output", None)
        if output is not None and getattr(output, "text", None) is not None:
            usage = getattr(resp, "usage", None)
            return LLMResponse(
                content=output.text,
                usage={"input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens")} if usage else None,
                model=model,
                finish_reason=getattr(output, "finish_reason", None),
            )
        logger.warning("API 요청은 성공했지만 출력이 비어 있습니다.")
        return LLMResponse(content="")
    code = getattr(resp, "code", "N/A")
    message = getattr(resp, "message", "알 수 없는 API 오류")
    error = RuntimeError(str(message))
    error.status_code = getattr(resp, "status_code", None)
    error.body = {"code": code, "message": message}
    raise error


def _budget_request_timeout(default_read: float):
    """Per-request read timeout while a clip job is running. ``None`` outside a job."""
    from backend.core.job_budget import clip_job_active, clip_job_read_timeout

    if not clip_job_active():
        return None
    read = clip_job_read_timeout(default_read)
    return _openai_timeout(read, connect=min(LLM_CONNECT_TIMEOUT_SEC, read))


# OpenAI 공식 추론 모델(o 시리즈, gpt-5 이후)은 max_tokens를 인식하지 못하고 400을 반환하며
# max_completion_tokens로 바꾸라고 요구한다(#333). 공식 주소의 알려진 모델은 바로 이름을 바꾸고, 그 외의 경우(중계, Azure 등)는
# 서버가 400으로 이 파라미터를 지목할 때 이름을 바꿔 한 번 재시도한다. DeepSeek / 바이롄 / Ollama 등 호환 인터페이스는 요청 본문을 바꾸지 않는다.
_COMPLETION_TOKEN_MODEL = re.compile(r"^(?:o\d+|gpt-(?:[5-9]|\d{2,}))(?:[.\-]|$)")


def is_official_openai(base_url: Optional[str]) -> bool:
    url = normalize_base_url(base_url)
    return not url or "api.openai.com" in url.lower()


def uses_max_completion_tokens(model: Optional[str], base_url: Optional[str]) -> bool:
    name = (model or "").strip().lower().split("/")[-1]
    return is_official_openai(base_url) and bool(_COMPLETION_TOKEN_MODEL.match(name))


def to_max_completion_tokens(request: Dict[str, Any]) -> Dict[str, Any]:
    """요청의 max_tokens를 max_completion_tokens로 이름을 바꾼다. max_tokens가 없으면 그대로 반환한다."""
    if request.get("max_tokens") is None:
        return request
    renamed = dict(request)
    value = renamed.pop("max_tokens")
    renamed.setdefault("max_completion_tokens", value)
    return renamed


def asks_for_max_completion_tokens(message: Any) -> bool:
    """400 오류 메시지가 "max_tokens를 지원하지 않으니 max_completion_tokens를 쓰라"는 뜻인지 여부."""
    text = str(message or "")
    return "max_tokens" in text and "max_completion_tokens" in text


def token_param_kwargs(model: Optional[str], base_url: Optional[str], request: Dict[str, Any]) -> Dict[str, Any]:
    return to_max_completion_tokens(request) if uses_max_completion_tokens(model, base_url) else request
