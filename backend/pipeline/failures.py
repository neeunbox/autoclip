"""
파이프라인의 「명확한 실패」 예외.

원칙: LLM 사용 불가, 자막 누락, 개요 / 점수가 비어 있음, 클립이 파일을 만들지 못함 — 이런 경우는 모두 프로젝트를 failed 상태로 만들어야 합니다.
단계와, 사용자가 따라 할 수 있는 한 줄 안내를 붙입니다. 이를 삼키고 계속 진행해 `Completed · 0 클립`이 되면 안 됩니다(#100 #11 #24의 공통 증상).
"""

from __future__ import annotations


class PipelineFailure(RuntimeError):
    """단계와 사용자 안내를 가진 파이프라인 실패.

    stage: simple_progress의 단계 이름과 같습니다(INGEST / SUBTITLE / ANALYZE / HIGHLIGHT / EXPORT).
                  프런트엔드의 실패 상태와 앱 내 피드백에 이 값이 붙습니다.
    hint:  사용자가 다음에 할 일(어느 설정 항목으로 갈지, 무엇을 설치할지). 오류 본문 뒤에 덧붙입니다.
    """

    def __init__(
        self,
        stage: str,
        message: str,
        hint: str = "",
        code: str = "",
        http_status: int | None = None,
        upstream_error_type: str = "",
    ):
        super().__init__(message)
        self.stage = stage
        self.hint = hint
        # 업스트림 HTTP 상태 코드(400–599 정수만). 원본 예외 체인이 없을 때(예: 타임라인 집계 실패) 상태 코드를 전달하는 데 씁니다.
        self.http_status = http_status
        # 안정적인 머신 코드. 프런트엔드가 해당 설정 페이지를 열거나, 엉뚱한 설정 페이지가 열리는 것을 막는 데 씁니다.
        # llm_not_configured: 사용 가능한 제공자 없음 / API Key 누락
        # llm_auth_invalid: 업스트림이 키 또는 권한을 거부함(401/403)
        # whisper_not_installed | whisper_install_failed | transcription_empty | subtitle_setup
        # timeline_empty: 유효한 후보가 길이 필터에 모두 걸러짐(더 이상 「설정 → 서비스 제공자 및 모델」를 가리키지 말 것)
        # source_too_short | source_no_audio: 원본 영상 자체가 자막 경로로 갈 수 없음(media_precheck). 사용자 입력이므로 보고하지 않음
        self.code = code
        # Fine-grained upstream kind (insufficient_quota / invalid_key / …). Not a studio
        # error_code — keep analytics on the coarse `code` until the #9 contract expands.
        self.upstream_error_type = upstream_error_type

    @property
    def message(self) -> str:
        return str(self.args[0]) if self.args else ""

    def user_message(self) -> str:
        return f"{self.message} {self.hint}".strip()


HINT_CHECK_LLM = "「설정 → 서비스 제공자 및 모델」에서 제공업체, API Key, 모델 이름을 확인하고 「연결 테스트」로 확인한 뒤 다시 시도하세요."
# 키 누락 / 제공자 사용 불가 / 연결 테스트 실패: 직접 키를 마련해야 함을 분명히 하고, 설정의 「모델」을 가리킵니다.
HINT_BRING_OWN_KEY = (
    "직접 마련한 API Key가 필요합니다(로컬 Ollama / LM Studio는 먼저 서비스를 시작하세요). "
    "「설정 → 서비스 제공자 및 모델」에서 제공업체, 키, 모델 이름을 입력하고 「연결 테스트」 후 다시 시도하세요. "
    "키는 해당 제공업체의 콘솔에서 발급받으며 이 컴퓨터에만 저장됩니다."
)
CODE_LLM_NOT_CONFIGURED = "llm_not_configured"
def _model_call_messages() -> dict[str, str]:
    from backend.core.failure_codes import sentence
    return {code: sentence(code) for code in ("llm_auth_invalid", "connection", "timeout", "rate_limited")}
MODEL_CALL_MESSAGES = _model_call_messages()


def looks_like_llm_setup_error(text: str) -> bool:
    """모델 호출이 실패한 이유가 콘텐츠가 아니라, 사용 가능한 키가 없거나 연결 테스트가 통과하지 못해서인지 판단합니다."""
    raw = (text or "").lower()
    needles = (
        "没有可用的 llm",
        "사용 가능한 llm이 없습니다",
        "api key가 없습니다",
        "llm이 설정되지 않았습니다",
        "api key가 설정되지 않았습니다",
        "api key가 비어 있습니다",
        "api 연결 테스트에 실패했습니다",
        "연결 테스트에 실패했습니다",
        "缺少 api key",
        "未配置llm",
        "未配置 api",
        "api key为空",
        "api key 为空",
        "invalid api key",
        "incorrect api key",
        "api连接测试失败",
        "连接测试失败",
        "authentication",
        "unauthorized",
        "missing api key",
        "no api key",
    )
    return any(n in raw for n in needles)


def llm_key_failure(stage: str, message: str) -> PipelineFailure:
    return PipelineFailure(stage, message, HINT_BRING_OWN_KEY, code=CODE_LLM_NOT_CONFIGURED)


HINT_SUBTITLE = "「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper 모델을 설치해 AutoClip이 자동으로 받아쓰게 하거나, .srt 자막을 가져온 뒤 다시 시도하세요."
HINT_LOWER_THRESHOLD = "「설정 → 서비스 제공자 및 모델 → 최소 점수」를 낮춘 뒤 다시 시도하거나 더 강한 모델로 바꾸세요."
HINT_CHECK_FFMPEG = "ffmpeg를 사용할 수 있는지 확인하세요(데스크톱 버전에는 내장, Docker / 스크립트 모드는 PATH 확인). 원본 영상 파일이 온전히 재생되는지도 확인하세요."
# Legacy fallback when a caller returns [] without Step 2 diagnostics.
# The extractor itself distinguishes request, response and duration failures.
CODE_TIMELINE_EMPTY = "timeline_empty"
HINT_EMPTY_TIMELINE = (
    "짧은 영상의 구간은 최소 길이 필터에 자주 걸리거나(짧은 영상은 약 10초부터), 모델이 준 타임스탬프가 자막과 맞지 않습니다. "
    "더 길고 말이 이어지는 소재로 바꿔 다시 시도하세요."
)


def empty_timeline_failure(topic_count: int) -> PipelineFailure:
    """이전 호출자가 빈 리스트만 돌려줄 때의 폴백. 정상적인 Step 2는 이번 회차 보고서의 분류를 사용합니다."""
    return PipelineFailure(
        "ANALYZE",
        f"타임라인 추출 결과가 비어 있습니다: {topic_count}개 주제가 정렬과 길이 필터를 거친 뒤 쓸 수 있는 구간이 남지 않았습니다.",
        HINT_EMPTY_TIMELINE,
        code=CODE_TIMELINE_EMPTY,
    )


def model_call_error_code(error: Exception) -> str:
    """Coarse studio code only. Fine type lives on ClassifiedUpstreamError / PipelineFailure.upstream_error_type."""
    from backend.core.failure_attribution import frozen_error_code
    from backend.core.llm_retry import studio_code_for
    from backend.core.upstream_errors import classify_exception, http_error_parts

    frozen = frozen_error_code(error)  # the redaction boundary already decided it
    if frozen:
        return frozen
    info = classify_exception(error)
    status, _body = http_error_parts(error)
    code = studio_code_for(info.error_type, status)
    if code == "provider_error" and looks_like_llm_setup_error(str(error)):
        return "authentication"
    return code


def http_status_of(error: BaseException | None) -> int | None:
    """첫 번째 400–599 정수 HTTP 상태 코드. 본문, URL, 키는 읽지 않습니다.

    （ 、와 동일한 순회 규칙）: 구현은 failure_attribution.http_status_of 한 곳뿐입니다.
    명시적 __cause__만 따라갑니다. 마스킹 경계에서 안전한 예외에 고정된 http_status를 우선하고, 더 이상 __context__는 따라가지 않습니다
    (예전 503을 처리하다 새로 생긴 오류가 예전 상태 코드를 새 요청으로 끌고 가면 안 되기 때문).
    """
    from backend.core.failure_attribution import http_status_of as _one_rule
    return _one_rule(error)


def timeline_failure_from_report(topic_count: int, report: dict) -> PipelineFailure:
    """Use current-run observations, not a guess that an empty timeline is short."""
    chunks = report.get("chunks", [])
    if report.get("parsed", 0):
        minimum = report.get("minimum_seconds")
        if minimum is not None:
            return PipelineFailure(
                "ANALYZE",
                f"타임라인 추출 결과가 비어 있습니다: 유효한 후보 {report['parsed']}개가 자막 경계 보정 후 모두 최소 길이({minimum:g}초)에 미치지 못했습니다.",
                "인접한 구간을 합치고 보충해도 길이가 부족합니다. 말이 끊기지 않고 하나의 완결된 주제를 이룰 수 있는 소재를 사용하세요. 점수 임계값을 낮춰도 길이 제한은 바뀌지 않습니다.",
                code=CODE_TIMELINE_EMPTY,
            )
        return empty_timeline_failure(topic_count)
    failed_calls = [chunk for chunk in chunks if chunk.get("outcome") == "call_failed"]
    if failed_calls:
        from backend.core.upstream_errors import hint_key_for

        last = failed_calls[-1]
        code = last["error_code"]
        kind = last.get("upstream_error_type") or ""
        hints = {
            "authentication": "「설정 → 서비스 제공자 및 모델」의 키, 모델 권한, 제공업체 설정을 확인한 뒤 연결을 다시 테스트하세요.",
            "rate_limited": MODEL_CALL_MESSAGES["rate_limited"],
            "timeout": MODEL_CALL_MESSAGES["timeout"],
            "connection": MODEL_CALL_MESSAGES["connection"],
            "provider_error": "제공업체가 타임라인 요청을 완료하지 못했습니다. 모델 사용 가능 여부와 API 호환성을 확인한 뒤 다시 시도하세요.",
        }
        classified = hint_key_for(kind) if kind else hints.get(code, hints["provider_error"])
        return PipelineFailure(
            "ANALYZE", f"타임라인 모델 호출 실패: 자막 블록 {len(failed_calls)}/{len(chunks)}개의 호출이 실패해 이번에는 쓸 수 있는 후보가 없습니다.",
            classified + " 개요 단계나 연결 테스트가 성공해도 이후의 긴 텍스트 요청이 성공한다는 보장은 없습니다.", code=code,
            http_status=last.get("http_status"), upstream_error_type=kind,
        )
    if chunks and all(chunk.get("outcome") == "missing_subtitles" for chunk in chunks):
        return PipelineFailure("ANALYZE", "타임라인에 필요한 자막 블록을 읽을 수 없습니다.",
                               "원본 영상과 SRT를 다시 가져오세요. 문제 확인을 위해 기존 프로젝트는 그대로 둡니다.", code="missing_resource")
    if any(chunk.get("outcome") == "chunk_error" for chunk in chunks):
        return PipelineFailure("ANALYZE", "타임라인 블록 처리에 실패해 이번에는 쓸 수 있는 후보가 없습니다.",
                               "프로젝트 데이터 폴더를 읽고 쓸 수 있는지 확인하고 실패 단계 피드백을 남겨 주세요. 점수 임계값 문제는 아닙니다.", code="unexpected")
    if chunks:
        rejected = {}
        for chunk in chunks:
            for reason, count in chunk.get("rejected", {}).items():
                rejected[reason] = rejected.get(reason, 0) + count
        invalid_ranges = rejected.get("invalid_time", 0) + rejected.get("outside_chunk_or_reversed", 0)
        detail = (f"그중 {invalid_ranges}개 후보는 타임스탬프가 잘못되었거나 역순이거나 현재 자막 블록 밖에 있습니다." if invalid_ranges else "")
        from backend.core.weak_local_timeline import WEAK_LOCAL_TIMELINE_REASON, empty_interval_hint

        cached = any(isinstance(chunk, dict) and chunk.get("source") == "cache" for chunk in chunks)
        if report.get("weak_local_timeline") and not cached:
            return PipelineFailure("ANALYZE", WEAK_LOCAL_TIMELINE_REASON, "", code="invalid_response")
        return PipelineFailure(
            "ANALYZE", f"타임라인 모델 응답에 유효한 시간 구간이 없습니다(주제 {topic_count}개, 자막 블록 {len(chunks)}개). {detail}",
            empty_interval_hint(report, chunks) + " 이 단계는 아직 점수 매기기나 최소 길이 필터에 들어가지 않았습니다.", code="invalid_response",
        )
    return empty_timeline_failure(topic_count)


from backend.core.failure_attribution import AttributedError  # noqa: E402 - no cycle


class AttributedPipelineFailure(AttributedError, PipelineFailure):
    """a PipelineFailure carrying the snapshot built where the chain was intact (``.attribution``)."""


def cloud_transcription_failure(message, error: BaseException | None = None, http_status: int | None = None,
                                upstream_error_type: str = "") -> PipelineFailure:
    """CloudTranscriptionError carries only our safe public text, never a provider body.

    the transcription boundary already built the snapshot (``error.attribution``); it is carried
    here as is and wins over this wrapper's code (which only picks the user hint), never re-judged.
    the code is the one the boundary froze (timeout / connection / llm_auth_invalid /...),
    else ``provider_error``. The fine user cause (``invalid_key`` / ``insufficient_quota``) stays on
    ``upstream_error_type``. The user text depends ONLY on the code and the frozen HTTP status.
    A non-str ``message`` is the safe error itself (callers pass the exception)."""
    from backend.core.failure_attribution import attributed, frozen_error_code
    if not isinstance(message, str):
        error = error or message
        message = str(message)
    if error is not None:
        http_status = http_status or getattr(error, "http_status", None)
        upstream_error_type = upstream_error_type or getattr(error, "upstream_error_type", "") or ""
    if upstream_error_type == "unknown":
        upstream_error_type = ""
    code = frozen_error_code(error) or "provider_error"
    failure = AttributedPipelineFailure(
        "SUBTITLE", f"클라우드 전사 실패: {message}",
        "「설정 → 기본 모델 → 음성을 자막으로」에서 선택한 클라우드 전사의 서비스, 키, 모델을 확인하고, 서비스가 정상이면 다시 시도하거나 .srt 자막을 가져오세요.",
        code=code, http_status=http_status if isinstance(http_status, int) else None,
        upstream_error_type=upstream_error_type,
    )
    return attributed(failure, getattr(error, "attribution", None), http_status=http_status,
                      error_code=code if code != "provider_error" else frozen_error_code(error))


def transcription_not_ready_failure(check: dict, stage: str = "SUBTITLE") -> PipelineFailure:
    """ASR is not ready: same codes the frontend import gate already uses, before any paid call."""
    code = (check or {}).get("code") or "whisper_not_installed"
    if code in {"whisper_installing", "whisper_model_downloading"}:
        return PipelineFailure(
            stage,
            "분석할 자막이 없습니다: 로컬 Whisper를 설치하거나 모델을 내려받는 중입니다.",
            "설치와 다운로드가 끝난 뒤 다시 시도하거나, .srt 자막과 함께 다시 가져오세요.",
            code="subtitle_setup",
        )
    if code in {"whisper_install_failed", "whisper_model_failed"}:
        return PipelineFailure(
            stage,
            "분석할 자막이 없습니다: 영상에 자막이 없고 Whisper의 지난 설치가 성공하지 못했습니다.",
            "「설정 → 기본 모델 → 음성을 자막으로」에서 설치를 다시 시도하거나, .srt 자막과 함께 다시 가져오세요.",
            code="whisper_install_failed",
        )
    if code == "sensevoice_not_ready":
        return PipelineFailure(
            stage,
            "분석할 자막이 없습니다: SenseVoice가 이번에는 쓸 수 있는 자막을 만들지 못했습니다.",
            "「설정 → 기본 모델 → 음성을 자막으로」에서 SenseVoiceSmall이 준비되었는지 확인하거나 .srt 자막을 가져온 뒤 다시 시도하세요.",
            code="subtitle_setup",
        )
    if code in {"validation_failed", "model_validation_failed"}:
        action = ("전사 설정에서 계정 키나 API 주소를 확인하세요." if code == "validation_failed"
                  else "전사 모델을 바꾸거나 다시 테스트하세요.")
        return PipelineFailure(stage, "선택한 클라우드 전사가 검증을 통과하지 못했습니다.", action, code="provider_error")
    if code == "cloud_not_configured":
        return PipelineFailure(
            stage,
            "클라우드 전사 실패: 이번에는 쓸 수 있는 전사 결과를 얻지 못했습니다.",
            "「설정 → 기본 모델 → 음성을 자막으로」에서 선택한 클라우드 전사의 서비스, 키, 모델을 확인하고, 서비스가 정상이면 다시 시도하거나 .srt 자막을 가져오세요.",
            code="provider_error",
        )
    return PipelineFailure(
        stage,
        "분석할 자막이 없습니다: 영상에 자막이 없고 로컬 Whisper가 아직 설치되지 않았습니다.",
        "「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 모델을 하나 내려받거나, .srt 자막과 함께 다시 가져오세요.",
        code="whisper_not_installed",
    )


def missing_subtitle_failure() -> PipelineFailure:
    """영상에 자막이 없고 자동 전사도 srt를 남기지 못했습니다. 선택한 전사 서비스에 따라 다음 단계를 구분합니다."""
    from backend.services import whisper_runtime
    from backend.services.ai_model_settings import load
    settings = load()
    if settings and settings.transcription and settings.transcription.provider == 'cloud':
        return cloud_transcription_failure("이번에는 쓸 수 있는 전사 결과를 얻지 못했습니다.")
    if settings and settings.transcription and settings.transcription.provider == 'sensevoice_local':
        return PipelineFailure('SUBTITLE', '분석할 자막이 없습니다: SenseVoice가 이번에는 쓸 수 있는 자막을 만들지 못했습니다.',
                               '「설정 → 기본 모델 → 음성을 자막으로」에서 SenseVoiceSmall이 준비되었는지 확인하거나 .srt 자막을 가져온 뒤 다시 시도하세요.',
                               code='subtitle_setup')

    status = whisper_runtime.get_status()
    state = status.get("status")
    if state == "error":
        return PipelineFailure(
            "SUBTITLE",
            "분석할 자막이 없습니다: 영상에 자막이 없고 Whisper의 지난 설치가 성공하지 못했습니다.",
            "「설정 → 기본 모델 → 음성을 자막으로」에서 설치를 다시 시도하거나, .srt 자막과 함께 다시 가져오세요.",
            code="whisper_install_failed",
        )
    if state != "installed":
        return PipelineFailure(
            "SUBTITLE",
            "분석할 자막이 없습니다: 영상에 자막이 없고 로컬 Whisper가 아직 설치되지 않았습니다.",
            "「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 모델을 하나 내려받거나, .srt 자막과 함께 다시 가져오세요.",
            code="whisper_not_installed",
        )
    return PipelineFailure(
        "SUBTITLE",
        "분석할 자막이 없습니다: 영상에 자막이 없고 Whisper는 설치되어 있지만 이번 전사에서 쓸 수 있는 자막이 생성되지 않았습니다.",
        "영상에 또렷한 음성이 있는지 확인한 뒤 다시 시도하거나, .srt 자막과 함께 다시 가져오세요.",
        code="transcription_empty",
    )


def failure_from_speech_error(message: str) -> PipelineFailure:
    """전사 예외를 하나의 실패 코드 체계로 모읍니다. 「설정 → 음성 인식」와 「설정 → 기본 모델 → 음성을 자막으로」가 겹쳐 나오지 않게 합니다."""
    text = (message or "").strip().replace("设置 → 语音识别", "设置 → 默认模型 → 语音转字幕").replace("设置 → 转写", "设置 → 默认模型 → 语音转字幕").replace("설정 → 음성 인식", "설정 → 기본 모델 → 음성을 자막으로").replace("설정 → 전사", "설정 → 기본 모델 → 음성을 자막으로")
    from backend.pipeline import media_precheck

    if media_precheck.is_no_audio_text(text):
        # 영상 자체에 오디오 트랙이 없음: 전사 설정 문제가 아니므로 「설정 → 기본 모델 → 음성을 자막으로」를 가리키지 마세요.
        return media_precheck.no_audio_failure("SUBTITLE")
    if "已超过时间上限" in text or "시간 제한을 넘어" in text:
        # Local Whisper wall clock (C2), same studio code as the clip-job cap.
        return PipelineFailure("SUBTITLE", text, code="timeout")
    if 'SenseVoice' in text:
        return PipelineFailure('SUBTITLE', text,
                               '' if ('设置 → 默认模型 → 语音转字幕' in text or '설정 → 기본 모델 → 음성을 자막으로' in text) else '「설정 → 기본 모델 → 음성을 자막으로」에서 SenseVoiceSmall을 확인하거나 .srt 자막을 가져오세요.',
                               code='subtitle_setup')
    from backend.services import whisper_runtime

    state = whisper_runtime.get_status().get("status")
    not_installed = any(token in text for token in ("未安装", "没有可用的语音识别", "설치되지 않았", "사용 가능한 음성 인식"))
    if not_installed:
        if state == "error":
            return missing_subtitle_failure()
        return PipelineFailure(
            "SUBTITLE",
            "분석할 자막이 없습니다: 영상에 자막이 없고 로컬 Whisper가 아직 설치되지 않았습니다.",
            "「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 모델을 하나 내려받거나, .srt 자막과 함께 다시 가져오세요.",
            code="whisper_not_installed",
        )
    if any(token in text for token in ("未识别出任何语音", "没有从这段视频", "可用语音", "음성을 인식하지 못했습니다", "사용 가능한 음성")):
        return PipelineFailure(
            "SUBTITLE",
            "분석할 자막이 없습니다: 영상에 자막이 없고 Whisper는 설치되어 있지만 이번 전사에서 쓸 수 있는 자막이 생성되지 않았습니다.",
            "영상에 또렷한 음성이 있는지 확인한 뒤 다시 시도하거나, .srt 자막과 함께 다시 가져오세요.",
            code="transcription_empty",
        )
    hint = "" if ("设置 → 默认模型 → 语音转字幕" in text or "설정 → 기본 모델 → 음성을 자막으로" in text) else HINT_SUBTITLE
    return PipelineFailure("SUBTITLE", text, hint, code="subtitle_setup")
