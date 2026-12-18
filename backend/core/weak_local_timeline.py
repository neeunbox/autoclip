"""Guidance for known-weak local timeline models (#428).

Ollama ``qwen2.5:7b`` and similar small local chat models often return topics
without usable time ranges. This module only decides when to say so. It does
not change prompts, schemas, or retry budgets, and it does not claim those
models can produce a timeline.
"""
from __future__ import annotations

import re

LOCAL_TIMELINE_PROVIDERS = frozenset({"ollama", "lmstudio"})
# Explicit parameter size wins. 7B/8B is the class that fails structured intervals.
_MAX_WEAK_BILLIONS = 8.0
_SIZE = re.compile(r"(?:^|[^0-9a-z])(\d+(?:\.\d+)?)b(?:[^0-9a-z]|$)")
# Small chat names that often omit a ``:7b`` tag. A size token still wins.
_SMALL_ALIASES = ("phi3", "phi-3", "phi4-mini", "phi-4-mini", "tinyllama", "smollm")
_NOT_TIMELINE = ("embed", "whisper", "rerank")

# The only user-facing sentence for this failure. No topic counts, no retry essay.
WEAK_LOCAL_TIMELINE_REASON = "현재 로컬 모델이 쓸 수 있는 타임라인을 반환하지 못했습니다."


def _clean(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def is_known_weak_local_timeline_model(provider, model, base_url=None) -> bool:
    """True for a small local chat model used as the Studio timeline model.

    Cloud providers stay false even when the id looks small. A local 14B/32B
    model stays false: this is not a claim that every local model fails.
    """
    name = _clean(model).lower()
    if not name or any(token in name for token in _NOT_TIMELINE):
        return False
    preset = _clean(provider).lower()
    local = preset in LOCAL_TIMELINE_PROVIDERS
    if not local and preset in {"compatible", "openai", "other"}:
        from backend.core.llm_providers import is_local_url
        local = is_local_url(base_url if isinstance(base_url, str) else None)
    if not local:
        return False
    sizes = [float(match) for match in _SIZE.findall(name)]
    if sizes:
        return sizes[-1] <= _MAX_WEAK_BILLIONS
    return any(alias in name for alias in _SMALL_ALIASES)


def note_weak_local_timeline(report: dict, info) -> None:
    """Stamp the extraction report when this run's model is known-weak and local.

    Provider, model id and base URL stay out of the report. The flag is enough
    for the failure sentence and is safe to keep next to the chunk counts.
    """
    if not isinstance(report, dict) or not isinstance(info, dict):
        return
    if is_known_weak_local_timeline_model(info.get("provider"), info.get("model"), info.get("base_url")):
        report["weak_local_timeline"] = True


def empty_interval_hint(report: dict, chunks: list) -> str:
    """Hint before the shared 「아직 점수 매기기에 들어가지 않음」 sentence.

    A known-weak local model does not use this hint: the failure is the one
    short sentence in ``failures.timeline_failure_from_report``. Cache replay
    and every other model keep their existing next step.
    """
    if any(isinstance(chunk, dict) and chunk.get("source") == "cache" for chunk in chunks):
        return "이번에는 프로젝트의 모델 캐시를 재생했고 모델을 다시 요청하지 않았습니다. 소재를 다시 가져와 새 프로젝트를 만든 뒤 시도하세요."
    return "구조화된 타임라인을 안정적으로 반환하는 모델로 바꾼 뒤 다시 시도하세요. 로컬 모델은 현재 자막 길이를 지원해야 합니다."
