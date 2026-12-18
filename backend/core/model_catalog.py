"""
클라우드 LLM 모델 카탈로그: 내장 상용 목록 + 서비스 제공자에서 실시간 조회.

설정 페이지의 드롭다운은 예전에 프런트엔드에 하드코딩되어 있어 모델명이 몇 달만 지나면 낡았다. 여기서는 「상용 별칭」과
「계정에서 지금 쓸 수 있는 모델」을 분리한다. 키가 없어도 안정적인 별칭을 고를 수 있고, 키를 입력하면
각 사의 `/models`를 호출해 최신 목록을 합쳐 넣는다.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from backend.core.llm_telemetry import sanitize_exception_text
from backend.core.provider_presets import (
    curated_models_map,
    default_models_map,
    get_provider,
    image_catalog_map,
    iter_providers,
    provider_labels_map,
)

logger = logging.getLogger(__name__)

# 각 사가 계속 유지하는 안정적인 별칭 / 플래그십 모델. 실시간 목록 조회가 실패하면 이 목록을 쓰고, 드롭다운 앞쪽의 상용 항목으로도 쓴다.
# 내용은 backend/presets/provider_presets.json에서 가져오며, 두 번째 사본을 손으로 쓰지 않는다.
CURATED_MODELS: Dict[str, List[str]] = curated_models_map()
DEFAULT_MODELS: Dict[str, str] = default_models_map()
PROVIDER_LABELS: Dict[str, str] = provider_labels_map()

CLOUD_PROVIDERS = frozenset(CURATED_MODELS)

# ---- 모델 능력: 설정 페이지가 드롭다운에 「다중 모달 / 텍스트 전용」을 표시하고, 시각 분석과 커버 검수는 이를 근거로 화면을 볼 수 있는지 결정한다 ----
# 이미지 입력 지원이 확인된 계열만 수록한다. 식별되지 않는 모델은 텍스트 전용으로 처리한다(비전을 덜 쓰더라도, 지원하지 않는 모델에 돈만 쓰고 오류를 내는 것보다 낫다)
_VISION_MARKERS = (
    "gpt-4o", "gpt-4.1",
    "gemini", "claude",
    "-vl", "vl-", "qvq", "qwen-omni", "qwen3-omni",
    "vision", "doubao-seed", "seed-1.6", "seed-2",
    "grok-4", "llava", "minicpm-v", "llama3.2-vision", "gemma3",
    "glm-4v", "glm-4.1v", "glm-4.5v", "glm-5v",
    "kimi-k2.6", "kimi-k3", "kimi-vl", "kimi-latest",
)
_TEXT_ONLY_MARKERS = ("deepseek", "-code", "coder", "embedding", "-instruct-text")
# OpenAI: gpt-5부터 모든 세대(gpt-5.x, gpt-6.x 및 이후)가 이미지를 받는다. o 시리즈에서는 o1 / o3 / o4-mini가 이미지를 받고,
# o1-mini, o1-preview, o3-mini는 텍스트만 받는다. 음성, 실시간, 전사, 검색 같은 전용 모델은 이미지를 받지 않는다.
# 이름 앞에 게이트웨이 접두사가 붙을 수 있다. 예: openai/gpt-6.1-sol.https://platform.openai.com/docs/models
_OPENAI_GPT = re.compile(r"(?:^|/)gpt-(\d+)(?:\.\d+)?(?:[-_.:]|$)")
_OPENAI_NON_VISION = ("audio", "realtime", "transcribe", "tts", "-search", "-image")


def _openai_vision(name: str) -> bool | None:
    """OpenAI 모델이 이미지를 볼 수 있는지 여부. OpenAI 명명 규칙이 아니면 None을 반환한다."""
    gpt = _OPENAI_GPT.search(name)
    gpt4_vision = re.search(r"(?:^|/)gpt-4(?:o|\.1)(?:[-_.:]|$)", name)
    o_series = re.search(r"(?:^|/)o([134])(?:-|$)", name)
    if not gpt and not gpt4_vision and not o_series:
        return None
    if any(m in name for m in _OPENAI_NON_VISION):
        return False
    if gpt4_vision:
        return True
    if gpt:
        return int(gpt.group(1)) >= 5
    tail = name[o_series.end():] if name[o_series.end() - 1] == "-" else ""
    if o_series.group(1) in {"1", "3"} and (tail.startswith("mini") or tail.startswith("preview")):
        return False
    return True


_EXPLICIT_VISION_IDS = frozenset({
    'qwen3.8-max',
    'qwen3.8-flash',
    'deepseek-flash',
    'deepseek-v4-flash',
    'deepseek-v4-flash-vision-exp',
})


def _model_leaf(model: str) -> str:
    return (model or "").strip().lower().rsplit("/", 1)[-1]


def known_text_only(model: str) -> bool:
    """A name this catalog has classified as text-only.

    Provider and models.dev lists sometimes mark the same id as accepting images.
    That metadata must not override this classification: a visual run would look
    configured and then fail as a truncated answer.
    """
    name = (model or "").strip().lower()
    if not name or _model_leaf(name) in _EXPLICIT_VISION_IDS:
        return False
    return any(marker in name for marker in _TEXT_ONLY_MARKERS)


_CATALOG_VISION_IDS = {
    model.lower() for preset in iter_providers()
    for model in (*preset.candidates['vision'], *(preset.catalog or ()))
    if model in preset.candidates['vision'] or _openai_vision(model.lower()) or any(marker in model.lower() for marker in _VISION_MARKERS)
} | {
    'qwen3-vl-plus', 'qwen3-vl-flash', 'claude-haiku-5-5', 'claude-sonnet-5-5',
    'gpt-4o', 'gpt-4.1', 'gpt-4.1-mini', 'gpt-5.5', 'gpt-6.1-sol', 'o1', 'o3', 'o3-pro', 'o4-mini',
}


# The catalog UI saves many named presets as compatible connections with an
# official base URL. Keep their shipped vision choices scoped to that URL.
_PRESET_VISION_MODELS = {
    (preset.base_url.rstrip('/'), model)
    for preset in iter_providers() if preset.base_url
    for model in preset.candidates['vision']
}


def preset_supports_vision(base_url: str, model: str) -> bool:
    from backend.core.provider_url import normalize_provider_base_url
    url = normalize_provider_base_url(base_url)
    return (url.rstrip('/'), model) in _PRESET_VISION_MODELS


def _catalog_vision_id(model: str, base_url: str | None) -> bool:
    name = model.lower()
    if name not in _CATALOG_VISION_IDS:
        return False
    if base_url is None or _openai_vision(name) or any(marker in name for marker in _VISION_MARKERS):
        return True
    # A model known only from an endpoint's preset needs that endpoint.
    return preset_supports_vision(base_url, model)


def catalog_vision_model(model: str, base_url: str | None = None) -> bool:
    return (_model_leaf(model) in _EXPLICIT_VISION_IDS or _catalog_vision_id(model, base_url)) and not known_text_only(model)


def supports_vision(model: str, base_url: str | None = None) -> bool:
    name = (model or "").strip().lower()
    # Explicitly verified official model IDs; these no longer carry a -vl suffix.
    if _model_leaf(name) in _EXPLICIT_VISION_IDS:
        return True
    if not name or known_text_only(name):
        return False
    openai = _openai_vision(name)
    if openai is not None:
        return openai
    # Marker rules apply only to IDs in the shipped catalog. A gateway alias
    # containing "vision" or "-vl" alone is not evidence of image input.
    return _catalog_vision_id((model or '').strip(), base_url)


# ---- 커버 이미지 생성: 텍스트 모델의 서비스 제공자를 따르며 같은 key를 쓴다 ----
# 여기는 드롭다운의 상용 항목일 뿐이다. key를 입력하면 계정 /models에서 실시간으로 가져온 이미지 생성 모델을 합치고, 사용자가 모델 ID를 직접 입력할 수도 있다.
# 표에 없는 서비스 제공자(DeepSeek / Kimi / GLM / Grok / 로컬)는 현재 이미지 생성 인터페이스가 연결되어 있지 않아, 커버는 영상 프레임 캡처를 쓴다.
IMAGE_MODELS: Dict[str, List[str]] = image_catalog_map()
_IMAGE_MARKERS = ("gpt-image", "dall-e", "seedream", "wanx", "flux", "imagen", "t2i", "midjourney", "ideogram",
                  "recraft", "stable-diffusion", "sdxl", "sd3", "kolors", "cogview", "hunyuan-image", "qwen-image")


IMAGE_MARKERS = _IMAGE_MARKERS  # public alias; keep in sync with frontend modelKind.ts


def is_image_model(model: str) -> bool:
    name = (model or "").lower()
    return any(m in name for m in _IMAGE_MARKERS)


_NON_CHAT_MARKERS = (
    "whisper",
    "sensevoice",
    "paraformer",
    "fun-asr",
    "qwen-audio",
    "qwen3-asr",
    "transcribe",
    "embed",
    "rerank",
    "bge-",
    "tts-",
    "-tts",
)


def is_non_chat_model(model: str) -> bool:
    """True for image-generation, ASR, TTS, or embedding/rerank models that cannot serve chat/vision."""
    name = (model or "").strip().lower()
    if not name:
        return False
    return is_image_model(name) or any(m in name for m in _NON_CHAT_MARKERS)

# 클립 분석에는 대화 모델만 필요하다. 임베딩 / 음성 / 이미지 / 비디오 모델까지 넣으면 드롭다운이 너무 길어져 쓸 수 없게 된다
_SKIP_SUBSTR = (
    "embedding",
    "embed-",
    "-embed",
    "text-embedding",
    "rerank",
    "moderation",
    "whisper",
    "transcribe",
    "tts",
    "-stt",
    "asr",
    "dall-e",
    "dalle",
    "gpt-image",
    "imagen",
    "image-",
    "wanx",
    "wan2",
    "video",
    "veo",
    "sora",
    "realtime",
    "live-audio",
    "audio-preview",
    "search-preview",
    "seedream",
    "seedance",
    "-image",
    "-live",
)

_OPENAI_CHAT_PREFIXES = (
    "gpt-",
    "o1",
    "o3",
    "o4",
    "chatgpt-",
)

_DATED_SNAPSHOT = re.compile(r"^(.+)-(?:\d{4}-\d{2}-\d{2}|\d{8})$")

_siliconflow = get_provider("siliconflow")
SILICONFLOW_BASE_URL = _siliconflow.base_url if _siliconflow else ""
_gemini = get_provider("gemini")
GEMINI_MODELS_URL = f"{_gemini.base_url.rstrip('/')}/models" if _gemini and _gemini.base_url else ""

_CACHE_TTL_SECONDS = 300.0
_cache: Dict[Tuple[str, str, str], Tuple[float, List[str]]] = {}


@dataclass
class ModelListResult:
    provider: str
    source: str  # catalog | live
    reachable: bool
    default_model: str
    models: List[str]
    catalog: Dict[str, List[str]] = field(default_factory=dict)
    error: Optional[str] = None
    image_models: List[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        payload = {
            "provider": self.provider,
            "source": self.source,
            "reachable": self.reachable,
            "default_model": self.default_model,
            "models": self.models,
            "catalog": self.catalog,
            # 드롭다운에서 어느 것이 다중 모달인지. 나열되지 않은 것은 텍스트 전용으로 처리
            "vision_models": [m for m in self.models if supports_vision(m)],
            # 이 서비스 제공자가 커버를 생성할 수 있는지, 선택 가능한 이미지 생성 모델은 무엇인지(비어 있으면 영상 프레임 캡처 사용)
            "image_models": self.image_models,
        }
        if self.error:
            payload["error"] = self.error
        return payload


def curated_models(provider: Optional[str] = None) -> List[str]:
    if not provider:
        return [name for names in CURATED_MODELS.values() for name in names]
    return list(CURATED_MODELS.get(provider, []))


def default_model_for(provider: str) -> str:
    return DEFAULT_MODELS.get(provider, "qwen-plus")


# 대화 완성 이외의 계열. search / tts는 단어 단위로 잘라, research, attestation 같은 이름을 잘못 걸러내지 않게 한다.
_NON_CHAT_FAMILY = re.compile(
    r"(?:^|[-_/])(?:realtime|transcribe|tts|moderation|embedding|embed|search)(?:$|[-_/])"
    r"|deep[-_]research"
    r"|(?:^|[-_/])(?:magi|kling|runway|vidu|hailuo|pika)(?:$|[-_/]|\d)"
    r"|(?:^|[-_/])(?:babbage|davinci)(?:$|[-_/]|\d)"
    r"|(?:^|[-_/])text-[a-z0-9][a-z0-9._-]*-001$"
)
_NON_CHAT_SUBSTRINGS = (
    "embedding", "whisper", "moderation", "transcribe", "realtime",
    "deep-research", "deep_research", "seedance", "veo", "sora", "wanx",
)


def is_non_chat_family(name: str) -> bool:
    """Realtime, speech, moderation, search, embeddings, and legacy completion models.

    A Vision tag must not make these selectable chat or vision models.
    """
    lowered = (name or "").strip().lower()
    if not lowered:
        return False
    if any(token in lowered for token in _NON_CHAT_SUBSTRINGS):
        return True
    return _NON_CHAT_FAMILY.search(lowered) is not None


def is_chat_model(name: str, provider: str = "", official: bool = True) -> bool:
    """임베딩 / 음성 / 이미지 생성 등 비대화형 모델을 걸러낸다. 자체 구축 호환 인터페이스는 접두사를 거르지 않고 명백히 텍스트가 아닌 항목만 제거한다."""
    raw = (name or "").strip()
    if not raw:
        return False
    lowered = raw.lower()
    if is_non_chat_family(lowered) or any(token in lowered for token in _SKIP_SUBSTR):
        return False
    if provider == "openai" and official:
        return lowered.startswith(_OPENAI_CHAT_PREFIXES)
    if provider == "gemini":
        return "gemini" in lowered
    return True


def drop_dated_snapshots(names: Iterable[str], known: Optional[Iterable[str]] = None) -> List[str]:
    """`gpt-5`가 있으면 `gpt-5-2025-08-07` 같은 날짜 스냅샷을 버려 드롭다운을 더 깔끔하게 한다."""
    items = [n for n in names if n]
    bases = set(items)
    if known:
        bases.update(n for n in known if n)
    kept: List[str] = []
    for name in items:
        match = _DATED_SNAPSHOT.match(name)
        if match and match.group(1) in bases:
            continue
        kept.append(name)
    return kept


def merge_models(curated: Iterable[str], live: Iterable[str]) -> List[str]:
    """상용 별칭을 앞에 두고, 실시간으로 추가된 모델을 뒤에 붙인다(날짜 스냅샷 제거)."""
    seen = set()
    out: List[str] = []
    for name in curated:
        if name and name not in seen:
            seen.add(name)
            out.append(name)
    extras = drop_dated_snapshots((name for name in live if name and name not in seen), known=seen)
    for name in extras:
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _cache_key(provider: str, base_url: str, api_key: str) -> Tuple[str, str, str]:
    fingerprint = f"{len(api_key)}:{api_key[:4]}:{api_key[-2:]}" if api_key else ""
    return (provider, base_url, fingerprint)


def _cache_get(key: Tuple[str, str, str]) -> Optional[List[str]]:
    hit = _cache.get(key)
    if not hit:
        return None
    ts, models = hit
    if time.monotonic() - ts > _CACHE_TTL_SECONDS:
        _cache.pop(key, None)
        return None
    return list(models)


def _cache_set(key: Tuple[str, str, str], models: List[str]) -> None:
    _cache[key] = (time.monotonic(), list(models))


def clear_model_list_cache() -> None:
    _cache.clear()


def _extract_openai_model_ids(payload) -> List[str]:
    items = payload.get("data", payload) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []
    names = []
    for item in items:
        if isinstance(item, dict):
            name = item.get("id") or item.get("name")
            if name:
                names.append(str(name))
        elif isinstance(item, str):
            names.append(item)
    return names


def _extract_gemini_model_ids(payload: dict) -> List[str]:
    names = []
    for item in payload.get("models") or []:
        if not isinstance(item, dict):
            continue
        methods = item.get("supportedGenerationMethods") or item.get("supported_generation_methods") or []
        if methods and "generateContent" not in methods:
            continue
        name = str(item.get("name") or "")
        if name.startswith("models/"):
            name = name[len("models/"):]
        if name:
            names.append(name)
    return names


async def _http_get_json(url: str, *, headers: Optional[dict] = None, params: Optional[dict] = None, trust_env: bool = True):
    import httpx
    async with httpx.AsyncClient(timeout=8.0, trust_env=trust_env) as client:
        resp = await client.get(url, headers=headers or {}, params=params)
        resp.raise_for_status()
        return resp.json()


async def fetch_openai_compatible_models(base_url: str, api_key: str) -> List[str]:
    from backend.core.llm_providers import OPENAI_COMPATIBLE_PLACEHOLDER_KEY, is_local_url, normalize_base_url

    url = normalize_base_url(base_url)
    if not url:
        raise ValueError("base_url 이 없음")
    headers = {"Authorization": f"Bearer {api_key or OPENAI_COMPATIBLE_PLACEHOLDER_KEY}"}
    data = await _http_get_json(f"{url}/models", headers=headers, trust_env=not is_local_url(url))
    return _extract_openai_model_ids(data)


async def fetch_gemini_models(api_key: str) -> List[str]:
    if not api_key:
        raise ValueError("Gemini API Key가 없습니다")
    names: List[str] = []
    params: dict = {"key": api_key, "pageSize": 200}
    while True:
        data = await _http_get_json(GEMINI_MODELS_URL, params=params)
        if not isinstance(data, dict):
            break
        names.extend(_extract_gemini_model_ids(data))
        token = data.get("nextPageToken")
        if not token:
            break
        params = {**params, "pageToken": token}
    return names


def _official_base_url(provider: str, base_url: str) -> str:
    from backend.core.llm_providers import (
        DASHSCOPE_CN_COMPATIBLE_BASE_URL,
        OPENAI_OFFICIAL_BASE_URL,
        normalize_base_url,
    )

    url = normalize_base_url(base_url)
    if provider == "dashscope":
        return url or DASHSCOPE_CN_COMPATIBLE_BASE_URL
    if provider == "openai":
        return url or OPENAI_OFFICIAL_BASE_URL
    if provider == "siliconflow":
        return url or SILICONFLOW_BASE_URL
    from backend.core.cloud_presets import CLOUD_PRESETS
    if provider in CLOUD_PRESETS:
        return url or CLOUD_PRESETS[provider].base_url
    return url


def _is_official_openai(base_url: str) -> bool:
    from backend.core.llm_providers import OPENAI_OFFICIAL_BASE_URL, normalize_base_url
    url = normalize_base_url(base_url)
    return not url or url == OPENAI_OFFICIAL_BASE_URL


async def fetch_live_models(provider: str, api_key: str = "", base_url: str = "") -> List[str]:
    if provider == "gemini":
        return await fetch_gemini_models(api_key)
    url = _official_base_url(provider, base_url)
    return await fetch_openai_compatible_models(url, api_key)


def should_fetch_live(provider: str, api_key: str, base_url: str) -> bool:
    """공식 인터페이스는 키가 없으면 호출하지 않는다(401이 난다). 자체 구축 호환 주소는 빈 key로 시도해 볼 수 있다."""
    if provider not in CLOUD_PROVIDERS:
        return False
    if api_key.strip():
        return True
    from backend.core.llm_providers import OPENAI_OFFICIAL_BASE_URL, normalize_base_url
    if provider == "openai":
        url = normalize_base_url(base_url)
        return bool(url) and url != OPENAI_OFFICIAL_BASE_URL
    return False


async def list_available_models(
    provider: str = "",
    api_key: str = "",
    base_url: str = "",
    refresh: bool = False,
) -> ModelListResult:
    """
    특정 제공자의 드롭다운 목록을 반환한다.

    - 키 없음 / 조회 실패: 내장 상용 목록(source=catalog)
    - 조회 성공: 상용 별칭 + 계정 실시간 모델(source=live)
    """
    key = (provider or "").strip().lower() or "dashscope"
    catalog = {name: list(models) for name, models in CURATED_MODELS.items()}
    curated = curated_models(key if key in CURATED_MODELS else None) if key in CURATED_MODELS else []
    result = ModelListResult(
        provider=key,
        source="catalog",
        reachable=False,
        default_model=default_model_for(key),
        # 알려진 제공자의 내장 목록이 비어 있으면(예: infistar) 비워 둔다. 통의천문 모델로 대신하지 않는다
        models=curated if key in CURATED_MODELS else curated_models("dashscope"),
        image_models=list(IMAGE_MODELS.get(key, [])),
        catalog=catalog,
    )

    if key not in CLOUD_PROVIDERS or not should_fetch_live(key, api_key, base_url):
        return result

    cache_key = _cache_key(key, base_url, api_key)
    official = key != "openai" or _is_official_openai(base_url)

    def apply(raw: List[str]) -> ModelListResult:
        # 원본 목록을 캐시한다: 대화 모델은 드롭다운으로, 이미지 생성 모델은 커버 이미지 생성 옵션으로
        if result.image_models:
            result.image_models = merge_models(result.image_models, [n for n in raw if is_image_model(n)])
        result.source = "live"
        result.reachable = True
        result.models = merge_models(curated, [n for n in raw if is_chat_model(n, key, official=official)])
        return result

    cached = None if refresh else _cache_get(cache_key)
    if cached is not None:
        return apply(cached)

    try:
        live = await fetch_live_models(key, api_key=api_key, base_url=base_url)
        _cache_set(cache_key, live)
        return apply(live)
    except Exception as exc:  # noqa: BLE001
        result.error = sanitize_exception_text(exc)
        logger.info("%s 모델 목록 조회 실패: %s", key, result.error)
        return result
