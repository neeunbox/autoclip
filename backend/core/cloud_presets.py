"""
클라우드 OpenAI 호환 프리셋: DeepSeek / Seed / Kimi / GLM / Grok / Infistar / 88API / APIMart(후원).

내부적으로는 여전히 openai + 공식 base_url이며 Ollama 프리셋과 같은 방식이지만, 각 업체 자체 key를 반드시 넣어야 하고
사용자의 OpenAI key를 재사용할 수 없다. 설정 페이지, CLI, MCP 모두 `--provider deepseek` 같은 이름을 쓴다.

제품 의미 정보(주소, 기본 모델, 표시 이름)는 다음에서 가져온다: ``backend/presets/provider_presets.json``。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from backend.core.provider_presets import get_catalog, get_provider, resolve_provider_id
from backend.core.provider_quality import quality_for


@dataclass(frozen=True)
class CloudPreset:
    key: str
    display_name: str
    base_url: str
    default_model: str
    api_key_setting: str
    docs_url: str
    hint: str
    success_tier: Optional[str] = None
    latency_tier: Optional[str] = None
    caveat_key: Optional[str] = None


def _cloud_presets() -> Dict[str, CloudPreset]:
    presets: Dict[str, CloudPreset] = {}
    for item in get_catalog().providers.values():
        if not item.openai_compat_remap:
            continue
        measured = quality_for(item.id)
        presets[item.id] = CloudPreset(
            key=item.id,
            display_name=item.display_name,
            base_url=item.base_url,
            default_model=item.default_model,
            api_key_setting=item.api_key_setting,
            docs_url=item.docs_url,
            hint=item.cloud_hint,
            success_tier=measured.success_tier if measured else None,
            latency_tier=measured.latency_tier if measured else None,
            caveat_key=measured.caveat_key if measured else None,
        )
    return presets


CLOUD_PRESETS: Dict[str, CloudPreset] = _cloud_presets()

# Official 88API host lives in the JSON catalog. Saved configs may still use the
# previous host; both stay valid. Do not rewrite a stored URL to the new host.
_api88 = get_provider("api88")
API88_HOSTS = frozenset(_api88.accepted_hosts if _api88 else ())


def is_api88_host(host: Optional[str]) -> bool:
    return (host or "").lower() in API88_HOSTS


def normalize_cloud_preset_key(name: Optional[str]) -> Optional[str]:
    key = resolve_provider_id(name)
    return key if key in CLOUD_PRESETS else None


def resolve_cloud_preset(provider: Optional[str], base_url: Optional[str] = None) -> Optional[Tuple[str, str, CloudPreset]]:
    """
    provider가 deepseek / seed / kimi / glm / grok / infistar / api88(또는 별칭)이면 (openai, base_url, preset)을 반환한다.
    클라우드 프리셋이 아니면 None을 반환한다.
    """
    key = normalize_cloud_preset_key(provider)
    if not key:
        return None
    preset = CLOUD_PRESETS[key]
    return "openai", (base_url or "").strip() or preset.base_url, preset


def cloud_preset_display_name(key: Optional[str]) -> Optional[str]:
    p = CLOUD_PRESETS.get(key or "")
    return p.display_name if p else None


def sponsor_topup_url(provider: Optional[str]) -> Optional[str]:
    """X3: sponsor recharge URL (topup_url, else register_url). None if not a sponsor."""
    key = normalize_cloud_preset_key(provider)
    if key not in {"api88", "apimart"}:
        return None
    row = get_provider(key)
    if not row or not row.sponsor:
        return None
    return (row.sponsor.get("topup_url") or row.sponsor.get("register_url") or "").strip() or None

