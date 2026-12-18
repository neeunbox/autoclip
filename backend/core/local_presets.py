"""
로컬 모델 프리셋(Ollama / LM Studio).

내부적으로는 모두 OpenAI 호환 인터페이스(provider=openai + base_url)이며, 여기서는 「provider 이름 → 기본 주소 /
기본 모델 / 표시 이름」을 고정해 둘 뿐이다. 그래서 설정 페이지, CLI, MCP 모두 `--provider ollama` 같은 표현을 쓸 수 있고,
로컬 기본 포트를 외울 필요가 없다.

설정 파일에서는 `api_provider`를 곧바로 `ollama` / `lmstudio`로 쓸 수 있으며, `LLMManager`가 불러올 때
`resolve_provider()`를 통해 openai + base_url로 복원한다.

제품 의미는 ``backend/presets/provider_presets.json``에서 온다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

from backend.core.provider_presets import get_catalog, resolve_provider_id
from backend.core.provider_quality import public_fields


@dataclass(frozen=True)
class LocalPreset:
    key: str
    display_name: str
    base_url: str
    default_model: str
    docs_url: str
    hint: str
    context_hint: str = ""


def _local_presets() -> Dict[str, LocalPreset]:
    return {
        item.id: LocalPreset(
            key=item.id,
            display_name=item.display_name,
            base_url=item.base_url,
            default_model=item.default_model,
            docs_url=item.docs_url,
            hint=item.hint,
            context_hint=item.context_hint,
        )
        for item in get_catalog().providers.values()
        if item.local_compat_remap
    }


LOCAL_PRESETS: Dict[str, LocalPreset] = _local_presets()

# 로컬 / LAN의 다른 OpenAI 호환 서비스(vLLM, llama.cpp server …)에는 이 범용 안내를 쓴다.
LOCAL_CONTEXT_HINT = get_catalog().local_context_hint


def normalize_preset_key(name: Optional[str]) -> Optional[str]:
    """정규화된 프리셋 key를 반환한다. 프리셋이 아니면 None을 반환한다."""
    key = resolve_provider_id(name)
    return key if key in LOCAL_PRESETS else None


def resolve_provider(provider: Optional[str], base_url: Optional[str] = None) -> Tuple[str, str, Optional[str]]:
    """
    사용자가 쓴 provider(`ollama` / `lmstudio`일 수 있음)를 실제 provider와 base_url로 복원한다.

    (provider_value, base_url, preset_key)를 반환한다. 프리셋이 아니면 (provider, base_url or "", None)을 그대로 반환한다.
    """
    preset_key = normalize_preset_key(provider)
    if not preset_key:
        return (provider or "dashscope").strip().lower(), (base_url or "").strip(), None
    preset = LOCAL_PRESETS[preset_key]
    return "openai", (base_url or "").strip() or preset.base_url, preset_key


def is_local_model(settings: Mapping[str, Any]) -> bool:
    """현재 분석 모델이 로컬 PC / LAN에서 실행되는지 여부(로컬 프리셋, ollama / lmstudio 연결, 또는 로컬 주소를 가리키는 호환 인터페이스).

    로컬 서비스는 컨텍스트가 보통 작아서 긴 자막은 작은 블록으로 나눠야 한다(pipeline/clip_finder.py). 클라우드 서비스는 항상 False를 반환한다.
    """
    if normalize_preset_key(settings.get("llm_provider_preset")) or normalize_preset_key(settings.get("connection_provider")):
        return True
    if str(settings.get("llm_provider") or "").lower() != "openai":
        return False
    from backend.core.llm_providers import is_local_url
    return is_local_url(settings.get("openai_base_url"))


def context_hint_for(settings: Mapping[str, Any]) -> str:
    """로컬 모델의 컨텍스트 안내(프리셋 고유 항목 또는 범용 항목). 클라우드는 빈 문자열을 반환한다."""
    if not is_local_model(settings):
        return ""
    preset = LOCAL_PRESETS.get(normalize_preset_key(settings.get("llm_provider_preset"))
                               or normalize_preset_key(settings.get("connection_provider")) or "")
    return preset.context_hint if preset and preset.context_hint else LOCAL_CONTEXT_HINT


def preset_display_name(preset_key: Optional[str]) -> Optional[str]:
    p = LOCAL_PRESETS.get(preset_key or "")
    return p.display_name if p else None


def presets_as_dicts() -> list[dict]:
    rows = []
    for p in LOCAL_PRESETS.values():
        rows.append({
            "key": p.key,
            "display_name": p.display_name,
            "base_url": p.base_url,
            "default_model": p.default_model,
            "docs_url": p.docs_url,
            "hint": p.hint,
            "context_hint": p.context_hint,
            **public_fields(p.key),
        })
    return rows
