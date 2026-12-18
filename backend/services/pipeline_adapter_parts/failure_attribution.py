"""LLM preflight, local fallback slicer guard, and coded failure attribution helpers."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from backend.core.job_budget import JobDurationExceeded
from backend.core.project_cancellation import (
    JobStopped,
    ProjectDeleted,
    ServiceRestarted,
)
from backend.pipeline.failures import (
    HINT_LOWER_THRESHOLD,
    PipelineFailure,
    http_status_of,
    llm_key_failure,
)


def preflight_llm() -> None:
    """LLM 단계를 실행하기 전에 먼저 제공업체를 사용할 수 있는지 확인합니다. 그렇지 않으면 step1이 모든 블록에서 오류를 내고 빈 개요를 내보냅니다.
    AUTOCLIP_LLM_CACHE_DIR 재생 모드에서는 실제 제공업체가 필요 없습니다(backend/eval)."""
    if os.getenv("AUTOCLIP_LLM_CACHE_DIR"):
        return
    from backend.core.llm_manager import get_llm_manager
    try:
        info = get_llm_manager().get_current_provider_info()
    except ValueError as exc:
        raise llm_key_failure(
            "ANALYZE",
            str(exc) or "분석 모델 설정을 복구해야 합니다. 「설정 → 서비스 제공자 및 모델」에서 서비스 연결과 모델을 선택하고 저장한 뒤 생성해 주세요.",
        ) from None
    if info.get("available"):
        return
    name = info.get("display_name") or info.get("provider") or "선택 안 함"
    model = info.get("model") or "-"
    raise llm_key_failure(
        "ANALYZE",
        f"사용할 수 있는 LLM 제공업체가 없습니다(현재 선택: {name} · {model}). API Key 또는 로컬 서비스 주소가 없습니다.",
    )


def run_local_fallback_slicer(
    srt_path: Path,
    video_path: Path,
    metadata_dir: Path,
    platform_min_sec: float | None = None,
) -> list[dict[str, Any]]:
    """Last-resort deterministic slicer when LLM output is repeatedly invalid/empty."""
    from backend.pipeline.local_fallback_slicer import slice_locally
    from backend.utils.text_processor import TextProcessor

    entries = TextProcessor.parse_srt(Path(srt_path))
    if not entries:
        return []
    return slice_locally(
        entries,
        video_path=video_path if Path(video_path).is_file() else None,
        platform_min_sec=platform_min_sec,
        metadata_dir=metadata_dir,
    )


def is_local_fallback_eligible(error: BaseException) -> bool:
    """True only for LLM format/empty-selection failures; never auth, quota, transport, budget, or cancel."""
    from backend.core.failure_attribution import ModelResponseInvalid
    from backend.pipeline.clip_finder import ClipFinderError

    if isinstance(error, (ProjectDeleted, JobStopped, ServiceRestarted, JobDurationExceeded)):
        return False
    if isinstance(error, (ModelResponseInvalid, ClipFinderError)):
        return True
    if isinstance(error, PipelineFailure):
        if getattr(error, 'http_status', None) is not None or getattr(error, 'upstream_error_type', None):
            return False
        stage = (error.stage or '').upper()
        code = (error.code or '').strip().lower()
        if stage not in ('OUTLINE', 'ANALYZE'):
            return False
        if code in ('invalid_response', 'outline_empty', 'timeline_empty', 'score_empty'):
            return True
        return not code and getattr(error, 'hint', '') == HINT_LOWER_THRESHOLD
    return False


def _one_pass_pipeline_failure(error: Exception) -> PipelineFailure | None:
    """Wrap a one-pass clip_finder provider failure into a coded ANALYZE PipelineFailure.

    `_find_clips_in_one_pass` keeps raising the raw request error for boundary/retry callers.
    Converting it here prevents `process_project_sync`'s catch-all `logger.exception` from
    leaking expected upstream `_LogSafeLLMError`s into Sentry via LoggingIntegration
    (PYTHON-FASTAPI-67) and keeps stage/error_code/user message intact.
    """
    from backend.core.failure_attribution import (
        FailureKind,
        attributed,
        classify_failure,
        frozen_error_code,
    )
    from backend.core.llm_emit import attribution_snapshot
    from backend.core.llm_retry import studio_code_for
    from backend.core.llm_telemetry import _LogSafeLLMError
    from backend.core.upstream_errors import (
        UpstreamErrorType,
        classify_exception,
        http_error_parts,
    )
    from backend.pipeline.failures import MODEL_CALL_MESSAGES, AttributedPipelineFailure

    if not (isinstance(error, _LogSafeLLMError) or classify_failure(error).kind is FailureKind.MODEL):
        return None
    info = classify_exception(error)
    status = http_status_of(error) or http_error_parts(error)[0]
    snap = getattr(error, "attribution", None) or attribution_snapshot(error)
    kind = (
        info.error_type.value
        if info.error_type is not UpstreamErrorType.UNKNOWN
        else (getattr(snap, "upstream_error_type", "") or "")
    )
    code = frozen_error_code(error) or studio_code_for(info.error_type, status)
    if info.error_type is UpstreamErrorType.INVALID_KEY:
        message = MODEL_CALL_MESSAGES["llm_auth_invalid"]
    elif info.error_type is not UpstreamErrorType.UNKNOWN:
        message = info.hint_key
    else:
        message = MODEL_CALL_MESSAGES.get(code) or info.hint_key
    failure = AttributedPipelineFailure(
        "ANALYZE",
        message,
        "",
        code=code,
        http_status=status,
        upstream_error_type=kind,
    )
    return attributed(failure, snap, http_status=status, error_code=code)


def _carry_attribution(failed: dict, error: BaseException) -> None:
    from backend.core.llm_emit import attribution_snapshot
    snap = attribution_snapshot(error)
    if snap is not None:
        failed["attribution"] = snap.to_fields()
