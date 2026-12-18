"""
「실패는 실패답게」 회귀 테스트: LLM 사용 불가 / 자막 없음 / 빈 개요 / 빈 점수 / 클립이 나오지 않았을 때
파이프라인은 `Completed · 0 클립`까지 succeeded로 흘러가지 말고, 단계와 사용자 안내를 담아 failed를 반환해야 한다(#100 #11 #24).
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.pipeline.failures import PipelineFailure

SRT = """1
00:00:01,000 --> 00:00:05,000
첫 번째 내용, 제품 포지셔닝을 이야기합니다

2
00:00:05,000 --> 00:00:12,000
두 번째 내용, 사용자 페르소나를 이야기합니다
"""


@pytest.fixture
def prompt_files(tmp_path):
    p = tmp_path / "outline.txt"
    p.write_text("개요 추출", encoding="utf-8")
    return {"outline": p}


def _extractor(tmp_path, prompt_files, monkeypatch, responses):
    """responses: 텍스트 블록별 반환값. 예외 인스턴스는 그 블록의 호출 실패를 뜻한다"""
    from backend.pipeline import step1_outline as step1

    calls = iter(responses)

    class FakeLLM:
        def call_with_retry(self, prompt, input_data=None, **kw):
            r = next(calls)
            if isinstance(r, BaseException):
                raise r
            return r

    monkeypatch.setattr(step1, "LLMClient", lambda: FakeLLM())
    return step1.OutlineExtractor(metadata_dir=tmp_path / "meta", prompt_files=prompt_files)


def test_step1_empty_srt_is_a_subtitle_failure(tmp_path, prompt_files, monkeypatch):
    srt = tmp_path / "empty.srt"
    srt.write_text("", encoding="utf-8")
    extractor = _extractor(tmp_path, prompt_files, monkeypatch, [])

    with pytest.raises(PipelineFailure) as exc:
        extractor.extract_outline(srt)

    assert exc.value.stage == "SUBTITLE"
    assert "비어 있" in exc.value.message
    assert "받아쓰" in exc.value.hint


def test_step1_all_chunks_failing_surfaces_llm_error(tmp_path, prompt_files, monkeypatch):
    srt = tmp_path / "a.srt"
    srt.write_text(SRT, encoding="utf-8")
    extractor = _extractor(tmp_path, prompt_files, monkeypatch,
                           [ValueError("LLM 제공업체가 설정되지 않았습니다. 설정 페이지에서 API 키를 입력하세요")])

    with pytest.raises(PipelineFailure) as exc:
        extractor.extract_outline(srt)

    assert exc.value.stage == "ANALYZE"
    assert "1/1" in exc.value.message
    assert "LLM 제공업체가 설정되지 않았습니다" not in exc.value.message  # provider/raw text is logged, never shown (RC156 c5)
    assert exc.value.code == "llm_not_configured"
    assert "직접 마련한" in exc.value.hint
    assert "설정 → 서비스 제공자 및 모델" in exc.value.hint
    assert "연결 테스트" in exc.value.hint


@pytest.mark.parametrize('status', [401, 403])
def test_auth_failure_survives_outline_and_generation_result(adapter, tmp_path, prompt_files, monkeypatch, status):
    from backend.core import sentry_setup
    from backend.services import simple_pipeline_adapter as mod

    srt = tmp_path / 'input.srt'
    srt.write_text(SRT, encoding='utf-8')
    error = RuntimeError('invalid api key')
    error.status_code = status
    extractor = _extractor(tmp_path, prompt_files, monkeypatch, [error])
    with pytest.raises(PipelineFailure) as caught:
        extractor.extract_outline(srt)
    failure = caught.value
    assert failure.code == 'llm_auth_invalid'
    assert sentry_setup.studio_error_code(failure) == 'llm_auth_invalid'
    assert failure.http_status == status
    assert "직접 마련한" not in failure.user_message()

    _fake_manager(monkeypatch, available=True)
    def fail(*args, **kwargs):
        raise failure
    monkeypatch.setattr(mod, 'run_step1_outline', fail)
    result = asyncio.run(adapter.process_project_sync(str(tmp_path / 'input.mp4'), str(srt)))
    assert result['status'] == 'failed'
    assert result['error_code'] == 'llm_auth_invalid'
    assert result['http_status'] == status


def test_step1_unparseable_response_is_a_failure_not_empty_list(tmp_path, prompt_files, monkeypatch):
    srt = tmp_path / "a.srt"
    srt.write_text(SRT, encoding="utf-8")
    extractor = _extractor(tmp_path, prompt_files, monkeypatch, ["죄송합니다. 이 작업을 완료할 수 없습니다."] * 3)

    with pytest.raises(PipelineFailure) as exc:
        extractor.extract_outline(srt)

    assert exc.value.stage == "ANALYZE"
    assert "해석할 수 없습니다" in exc.value.message
    assert exc.value.code == "invalid_response"


def test_outline_quota_failure_uses_classified_user_copy(tmp_path, prompt_files, monkeypatch):
    from backend.core.upstream_errors import HINT_KEYS, UpstreamErrorType
    from backend.pipeline.failures import MODEL_CALL_MESSAGES
    srt = tmp_path / 'input.srt'
    srt.write_text(SRT, encoding='utf-8')
    error = type('PermissionDeniedError', (Exception,), {'status_code': 403})('Error code: 403 - insufficient_user_quota')
    extractor = _extractor(tmp_path, prompt_files, monkeypatch, [error])
    with pytest.raises(PipelineFailure) as caught:
        extractor.extract_outline(srt)
    assert caught.value.code == 'provider_error'
    assert caught.value.code != 'llm_auth_invalid'
    assert caught.value.upstream_error_type == 'insufficient_quota'
    assert caught.value.user_message() == HINT_KEYS[UpstreamErrorType.INSUFFICIENT_QUOTA]
    assert MODEL_CALL_MESSAGES['llm_auth_invalid'] not in caught.value.user_message()
    assert 'insufficient_user_quota' not in caught.value.user_message()


@pytest.mark.parametrize('error, expected_code', [
    (RuntimeError('HTTP 429'), 'rate_limited'),
    (RuntimeError('HTTP 500'), 'provider_error'),
    (TimeoutError('synthetic timeout'), 'timeout'),
    (ConnectionError('synthetic offline'), 'connection'),
])
def test_outline_provider_failure_retains_recoverable_code(tmp_path, prompt_files, monkeypatch, error, expected_code):
    srt = tmp_path / 'input.srt'
    srt.write_text(SRT, encoding='utf-8')
    extractor = _extractor(tmp_path, prompt_files, monkeypatch, [error])
    with pytest.raises(PipelineFailure) as caught:
        extractor.extract_outline(srt)
    assert caught.value.stage == 'ANALYZE'
    assert caught.value.code == expected_code
    from backend.core.upstream_errors import classify_exception
    assert classify_exception(caught.value.__cause__) == classify_exception(error)
    assert str(error) not in str(caught.value.__cause__)


def test_step1_partial_chunk_failure_still_returns_outline(tmp_path, prompt_files, monkeypatch):
    """긴 영상에서 블록 하나가 시간 초과돼도 전체를 망치면 안 된다. 모두 실패했을 때만 오류를 낸다"""
    from backend.pipeline import step1_outline as step1

    srt = tmp_path / "a.srt"
    srt.write_text(SRT, encoding="utf-8")
    extractor = _extractor(tmp_path, prompt_files, monkeypatch,
                           [TimeoutError("read timeout"), "1. **제품 포지셔닝**\n- 크리에이터 대상"])
    # 강제로 두 블록으로 나눈다
    monkeypatch.setattr(extractor.text_processor, "chunk_srt_data",
                        lambda data, interval_minutes: [
                            {"chunk_index": 0, "text": "블록0", "srt_entries": data[:1]},
                            {"chunk_index": 1, "text": "블록1", "srt_entries": data[1:]},
                        ])

    outlines = extractor.extract_outline(srt)

    assert [o["title"] for o in outlines] == ["제품 포지셔닝"]
    assert step1  # keep import used


# ----------------------------------------------------------------- adapter ---

@pytest.fixture
def adapter(tmp_path, monkeypatch):
    from backend.core import path_utils
    from backend.services import simple_pipeline_adapter as mod

    monkeypatch.delenv("AUTOCLIP_LLM_CACHE_DIR", raising=False)
    monkeypatch.setattr(path_utils, "get_project_directory", lambda pid: tmp_path / "projects" / pid)
    monkeypatch.setattr(mod, "clear_progress", lambda pid: None)
    events = []
    monkeypatch.setattr(mod, "emit_progress", lambda pid, stage, message="", subpercent=None: events.append((stage, message)))
    monkeypatch.setattr(mod.SimplePipelineAdapter, "_prompt_files", lambda self, project_dir: {})
    # Fixture videos are placeholders: treat them as readable (#231 classifies real unreadable sources).
    from backend.pipeline import media_precheck
    from backend.services.studio import preflight as _pf; monkeypatch.setattr(_pf, 'probe_material', lambda v: _pf.MaterialProbe(_pf.ProbeState.READABLE, v, 60.0, True))
    a = mod.SimplePipelineAdapter("proj-1", "task-1")
    a._events = events
    return a


def _fake_manager(monkeypatch, available: bool, display_name="Google Gemini", model="gemini-2.5-flash"):
    from backend.core import llm_manager
    info = {"provider": "gemini", "model": model, "available": available, "display_name": display_name}
    monkeypatch.setattr(llm_manager, "get_llm_manager",
                        lambda: SimpleNamespace(get_current_provider_info=lambda: info))


def test_adapter_fails_fast_when_llm_not_configured(adapter, monkeypatch, tmp_path):
    _fake_manager(monkeypatch, available=False)
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt)))

    assert result["status"] == "failed"
    assert result["stage"] == "ANALYZE"
    assert result["error_code"] == "llm_not_configured"
    assert "Google Gemini · gemini-2.5-flash" in result["error"]
    assert "설정 → 서비스 제공자 및 모델" in result["error"]
    assert "직접 마련한 API Key" in result["error"]
    assert "콘솔" in result["error"]
    assert result["message"] == result["error"]
    # 진행 이벤트에 실패 단계가 실려 프런트엔드 실패 상태 / 의견 보내기 창에서 쓸 수 있다
    assert adapter._events[-1][0] == "ANALYZE"
    assert adapter._events[-1][1].startswith("처리 실패: ")


def _whisper_status(monkeypatch, status: str, message: str = ""):
    monkeypatch.setattr(
        "backend.services.whisper_runtime.get_status",
        lambda: {"status": status, "message": message},
    )


def test_adapter_fails_when_no_subtitle_and_auto_transcribe_yields_nothing(adapter, monkeypatch, tmp_path):
    _fake_manager(monkeypatch, available=True)
    _whisper_status(monkeypatch, "not_installed")

    async def no_srt(self, video, metadata_dir):
        return None

    monkeypatch.setattr(type(adapter), "_generate_subtitle_automatically", no_srt)

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), ""))

    assert result["status"] == "failed"
    assert result["stage"] == "SUBTITLE"
    assert result["error_code"] == "whisper_not_installed"
    assert "아직 설치되지 않았" in result["error"]
    assert "설정 → 기본 모델 → 음성을 자막으로" in result["error"]
    assert ".srt" in result["error"]
    # 예전에는 빈 개요를 쓰고 「성공」했다. 이제는 step1_outline.json을 만들면 안 된다
    assert not (tmp_path / "projects" / "proj-1" / "metadata" / "step1_outline.json").exists()


def test_adapter_distinguishes_install_failure_from_empty_transcript(adapter, monkeypatch, tmp_path):
    _fake_manager(monkeypatch, available=True)

    async def no_srt(self, video, metadata_dir):
        return None

    monkeypatch.setattr(type(adapter), "_generate_subtitle_automatically", no_srt)

    _whisper_status(monkeypatch, "error", "설치 실패(pip 종료 코드 1)")
    failed = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), ""))
    assert failed["error_code"] == "whisper_install_failed"
    assert "지난 설치가 성공하지 못했" in failed["error"]
    assert ".srt" in failed["error"]

    _whisper_status(monkeypatch, "installed")
    monkeypatch.setattr(
        "backend.services.studio.readiness.transcription_check",
        lambda: {"ok": True, "code": "whisper_installed", "repair": "none"},
    )
    empty = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), ""))
    assert empty["error_code"] == "transcription_empty"
    assert "설치되어 있" in empty["error"]
    assert ".srt" in empty["error"]


def test_adapter_surfaces_whisper_error_on_the_subtitle_stage(adapter, monkeypatch, tmp_path):
    """전사에 실패하면 「자막 없음」만 남기지 말고 읽을 수 있는 원인을 실패 상태에 담아야 한다."""
    from backend.utils.speech_recognizer import SpeechRecognitionError

    _fake_manager(monkeypatch, available=True)
    monkeypatch.setattr(
        "backend.services.studio.readiness.transcription_check",
        lambda: {"ok": True, "code": "whisper_installed", "repair": "none"},
    )
    video = tmp_path / "in.mp4"
    video.write_bytes(b"x")

    def fail(*_args, **_kwargs):
        raise SpeechRecognitionError("로컬 Whisper가 GPU에서 전사하지 못했습니다. 다시 시도하세요.")

    monkeypatch.setattr("backend.utils.speech_recognizer.generate_subtitle_for_video", fail)

    result = asyncio.run(adapter.process_project_sync(str(video), ""))

    assert result["status"] == "failed"
    assert result["stage"] == "SUBTITLE"
    assert result["error_code"] == "subtitle_setup"
    assert "GPU" in result["error"]
    assert "설정 → 기본 모델 → 음성을 자막으로" in result["error"]
    assert result["message"] == result["error"]


def test_adapter_records_local_whisper_wall_clock_as_timeout(adapter, monkeypatch, tmp_path):
    """C2: a local Whisper cap is a subtitle timeout, not subtitle_setup."""
    from backend.utils.speech_recognizer import SpeechRecognitionError, WHISPER_TIMEOUT_MESSAGE

    _fake_manager(monkeypatch, available=True)
    monkeypatch.setattr(
        "backend.services.studio.readiness.transcription_check",
        lambda: {"ok": True, "code": "whisper_installed", "repair": "none"},
    )
    video = tmp_path / "in.mp4"
    video.write_bytes(b"x")

    def fail(*_args, **_kwargs):
        raise SpeechRecognitionError(WHISPER_TIMEOUT_MESSAGE)

    monkeypatch.setattr("backend.utils.speech_recognizer.generate_subtitle_for_video", fail)
    result = asyncio.run(adapter.process_project_sync(str(video), ""))
    assert result["status"] == "failed"
    assert result["stage"] == "SUBTITLE"
    assert result["error_code"] == "timeout"
    assert "시간 제한" in result["error"]
    assert "중지되었" in result["error"]


def test_adapter_empty_timeline_does_not_send_user_to_model_settings(adapter, monkeypatch, tmp_path):
    """연결에 이미 성공했다면 타임라인이 비어도 모델 / API Key를 바꾸라고 안내하지 않는다(#182)."""
    from backend.services import simple_pipeline_adapter as mod

    _fake_manager(monkeypatch, available=True, display_name="알리바바 통의천문", model="qwen-plus")
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    monkeypatch.setattr(mod, "run_step1_outline", lambda *a, **k: [{"title": f"t{i}"} for i in range(4)])
    monkeypatch.setattr(mod, "run_step2_timeline", lambda *a, **k: [])

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt)))

    assert result["status"] == "failed"
    assert result["stage"] == "ANALYZE"
    assert result["error_code"] == "timeline_empty"
    assert "4개 주제" in result["error"]
    assert "10초" in result["error"]
    assert "타임스탬프" in result["error"]
    assert "최소 길이" in result["error"]
    assert "설정 → 서비스 제공자 및 모델" not in result["error"]
    assert "API Key" not in result["error"]
    assert "연결 테스트" not in result["error"]
    assert result["message"] == result["error"]
    assert adapter._events[-1][0] == "ANALYZE"
    assert "타임라인 추출 결과가 비어" in adapter._events[-1][1]


def test_empty_timeline_hint_survives_last_error_metadata():
    """CLI가 본문만 last_error에 써도 오류 코드와 안내가 상세 페이지로 돌아온다."""
    from backend.pipeline.failures import empty_timeline_failure
    from backend.services.project_service import ProjectService

    class Q:
        def filter(self, *a, **k): return self
        def order_by(self, *a, **k): return self
        def first(self): return None

    failure = empty_timeline_failure(4)
    svc = ProjectService.__new__(ProjectService)
    svc.db = SimpleNamespace(query=lambda model: Q())
    project = SimpleNamespace(
        id="p1",
        status="failed",
        project_metadata={"last_error": failure.user_message(), "last_error_code": failure.code},
    )

    message = svc.latest_error_message(project)
    assert message == failure.user_message()
    assert svc.latest_error_code(project) == "timeline_empty"
    assert "설정 → 서비스 제공자 및 모델" not in message
    assert "API Key" not in message


def test_adapter_fails_when_scoring_keeps_nothing(adapter, monkeypatch, tmp_path):
    from backend.services import simple_pipeline_adapter as mod

    _fake_manager(monkeypatch, available=True)
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    monkeypatch.setattr(mod, "run_step1_outline", lambda *a, **k: [{"title": "t"}])
    monkeypatch.setattr(mod, "run_step2_timeline", lambda *a, **k: [{"id": 1}, {"id": 2}])
    monkeypatch.setattr(mod, "run_step3_scoring", lambda *a, **k: [])

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt)))

    assert result["status"] == "failed"
    assert result["stage"] == "ANALYZE"
    assert "후보 2개" in result["error"]
    assert "최소 점수" in result["error"]


def test_adapter_fails_when_ffmpeg_produced_no_clip(adapter, monkeypatch, tmp_path):
    from backend.services import simple_pipeline_adapter as mod

    _fake_manager(monkeypatch, available=True)
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    monkeypatch.setattr(mod, "run_step1_outline", lambda *a, **k: [{"title": "t"}])
    monkeypatch.setattr(mod, "run_step2_timeline", lambda *a, **k: [{"id": 1}])
    monkeypatch.setattr(mod, "run_step3_scoring", lambda *a, **k: [{"id": 1, "final_score": 0.9}])
    monkeypatch.setattr(mod, "run_step4_title", lambda *a, **k: [{"id": 1, "generated_title": "x"}])
    monkeypatch.setattr(mod, "run_step5_clustering", lambda *a, **k: [])
    monkeypatch.setattr(mod, "run_step6_video", lambda *a, **k: {"clips_generated": 0, "clip_paths": []})

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt)))

    assert result["status"] == "failed"
    assert result["stage"] == "EXPORT"
    assert "ffmpeg" in result["error"]


def test_fast_output_skips_clustering_and_clip_encoding(adapter, monkeypatch, tmp_path):
    import pytest
    from backend.services import simple_pipeline_adapter as mod

    _fake_manager(monkeypatch, available=True)
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    monkeypatch.setattr(mod, "run_step1_outline", lambda *a, **k: [{"title": "t"}])
    monkeypatch.setattr(mod, "run_step2_timeline", lambda *a, **k: [{"id": 1}])
    monkeypatch.setattr(mod, "run_step3_scoring", lambda *a, **k: [{"id": 1, "final_score": 0.9}])
    monkeypatch.setattr(mod, "run_step4_title", lambda *a, **k: [{"id": 1, "generated_title": "x"}])
    monkeypatch.setattr(mod, "run_step5_clustering", lambda *a, **k: pytest.fail("studio never reads collections"))
    monkeypatch.setattr(mod, "run_step6_video", lambda *a, **k: pytest.fail("studio renders from the source"))
    monkeypatch.setattr(mod.SimplePipelineAdapter, "_find_clips_in_one_pass", lambda *a: None)  # one pass unavailable: legacy steps

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt), clips_only=True))

    assert result["status"] == "succeeded"
    assert result["result"]["titled_clips"] == [{"id": 1, "generated_title": "x"}]


def test_fast_output_uses_the_one_pass_clip_finder_when_it_works(adapter, monkeypatch, tmp_path):
    import pytest
    from backend.services import simple_pipeline_adapter as mod

    _fake_manager(monkeypatch, available=True)
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    for step in ("run_step1_outline", "run_step2_timeline", "run_step3_scoring", "run_step4_title"):
        monkeypatch.setattr(mod, step, lambda *a, **k: pytest.fail("the one pass replaces the four legacy steps"))
    clips = [{"id": "1", "generated_title": "한 번에 고른 클립", "start_time": "00:00:01,000", "end_time": "00:01:40,000"}]
    monkeypatch.setattr(mod.SimplePipelineAdapter, "_find_clips_in_one_pass", lambda *a: clips)

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt), clips_only=True))

    assert result["status"] == "succeeded" and result["result"]["titled_clips"] == clips


def test_adapter_happy_path_still_succeeds(adapter, monkeypatch, tmp_path):
    from backend.services import simple_pipeline_adapter as mod

    _fake_manager(monkeypatch, available=True)
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    monkeypatch.setattr(mod, "run_step1_outline", lambda *a, **k: [{"title": "t"}])
    monkeypatch.setattr(mod, "run_step2_timeline", lambda *a, **k: [{"id": 1}])
    monkeypatch.setattr(mod, "run_step3_scoring", lambda *a, **k: [{"id": 1, "final_score": 0.9}])
    monkeypatch.setattr(mod, "run_step4_title", lambda *a, **k: [{"id": 1, "generated_title": "x"}])
    monkeypatch.setattr(mod, "run_step5_clustering", lambda *a, **k: [{"id": "c1"}])
    monkeypatch.setattr(mod, "run_step6_video", lambda *a, **k: {"clips_generated": 1, "clip_paths": ["/x/1.mp4"]})

    class _DB:
        def close(self): pass

    monkeypatch.setattr("backend.core.database.SessionLocal", lambda: _DB())
    monkeypatch.setattr("backend.services.data_sync_service.DataSyncService",
                        lambda db: SimpleNamespace(sync_project_from_filesystem=lambda pid, d: {"success": True}))

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt)))

    assert result["status"] == "succeeded"
    assert result["result"]["video_result"]["clips_generated"] == 1
    assert adapter._events[-1] == ("DONE", "처리 완료")


def test_adapter_replay_mode_skips_llm_preflight(adapter, monkeypatch, tmp_path):
    """backend/eval은 AUTOCLIP_LLM_CACHE_DIR로 재생하므로 실제 제공업체가 필요 없다"""
    from backend.services import simple_pipeline_adapter as mod

    monkeypatch.setenv("AUTOCLIP_LLM_CACHE_DIR", str(tmp_path / "cache"))
    _fake_manager(monkeypatch, available=False)
    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    monkeypatch.setattr(mod, "run_step1_outline", lambda *a, **k: [{"title": "t"}])
    monkeypatch.setattr(mod, "run_step2_timeline", lambda *a, **k: [{"id": 1}])
    monkeypatch.setattr(mod, "run_step3_scoring", lambda *a, **k: [])

    result = asyncio.run(adapter.process_project_sync(str(tmp_path / "in.mp4"), str(srt)))

    # preflight를 지나 빈 점수에서 멈췄다면 preflight를 정말 건너뛴 것이다
    assert result["stage"] == "ANALYZE" and "후보" in result["error"]


# ------------------------------------------------------- error surfacing ---

def test_project_response_exposes_latest_task_error(monkeypatch):
    from backend.services.project_service import ProjectService

    class Q:
        def __init__(self, rows): self.rows = rows
        def filter(self, *a, **k): return self
        def order_by(self, *a, **k): return self
        def first(self): return self.rows[0] if self.rows else None

    task = SimpleNamespace(error_message="점수 기준을 통과한 클립이 없습니다(후보 3개, 임계값 0.7). 「설정 → 서비스 제공자 및 모델 → 최소 점수 임계값」을 낮춘 뒤 다시 시도하세요.")
    svc = ProjectService.__new__(ProjectService)
    svc.db = SimpleNamespace(query=lambda model: Q([task]))
    project = SimpleNamespace(id="p1", status="failed", project_metadata={})

    assert svc.latest_error_message(project) == task.error_message
    assert svc.latest_error_code(project) is None
    assert svc.latest_error_message(SimpleNamespace(id="p1", status="completed", project_metadata={})) is None

    keyed = SimpleNamespace(
        error_message="사용할 수 있는 LLM 제공업체가 없습니다. API Key가 없습니다.",
        result_data={"error_code": "llm_not_configured"},
    )
    svc.db = SimpleNamespace(query=lambda model: Q([keyed]))
    assert svc.latest_error_code(project) == "llm_not_configured"


def test_project_response_falls_back_to_metadata_for_cli_runs():
    from backend.services.project_service import ProjectService

    class Q:
        def filter(self, *a, **k): return self
        def order_by(self, *a, **k): return self
        def first(self): return None

    svc = ProjectService.__new__(ProjectService)
    svc.db = SimpleNamespace(query=lambda model: Q())
    project = SimpleNamespace(id="p1", status=SimpleNamespace(value="failed"),
                              project_metadata={"last_error": "사용할 수 있는 LLM 제공업체가 없습니다", "last_error_code": "llm_not_configured"})

    assert svc.latest_error_message(project) == "사용할 수 있는 LLM 제공업체가 없습니다"
    assert svc.latest_error_code(project) == "llm_not_configured"


def test_project_response_exposes_subtitle_error_code():
    from backend.services.project_service import ProjectService

    class Q:
        def __init__(self, row): self.row = row
        def filter(self, *a, **k): return self
        def order_by(self, *a, **k): return self
        def first(self): return self.row

    task = SimpleNamespace(
        error_message="분석할 자막이 없습니다",
        result_data={"error_code": "whisper_not_installed"},
    )
    svc = ProjectService.__new__(ProjectService)
    svc.db = SimpleNamespace(query=lambda model: Q(task))
    project = SimpleNamespace(id="p1", status="failed", project_metadata={})

    assert svc.latest_error_code(project) == "whisper_not_installed"

    svc.db = SimpleNamespace(query=lambda model: Q(None))
    cli_project = SimpleNamespace(
        id="p1",
        status="failed",
        project_metadata={"last_error": "자막이 없습니다", "last_error_code": "transcription_empty"},
    )
    assert svc.latest_error_code(cli_project) == "transcription_empty"


def test_processing_task_reads_error_field_from_adapter_result():
    """pipeline/runner.py는 adapter가 반환한 error 필드를 읽어, 기본 문구 「처리 실패」만 보이지 않게 해야 한다"""
    src = (Path(__file__).resolve().parents[1] / "pipeline" / "runner.py").read_text(encoding="utf-8")
    assert 'result.get("error") or result.get("message")' in src


class _ProviderStatusError(Exception):
    """Mimics openai.InternalServerError (status_code=500) raised by the LLM client."""

    def __init__(self, status_code):
        super().__init__(f"Error code: {status_code} - private provider body")
        self.status_code = status_code


def test_step1_provider_500_reaches_failure_context_http_status(tmp_path, prompt_files, monkeypatch):
    # RC156 Win QA #1: analysis 500 recorded failure_stage=analyze but http_status=null.
    from backend.core.sentry_setup import studio_error_code, studio_failure_context

    srt = tmp_path / "in.srt"
    srt.write_text(SRT, encoding="utf-8")
    extractor = _extractor(tmp_path, prompt_files, monkeypatch, [_ProviderStatusError(500)] * 8)

    with pytest.raises(PipelineFailure) as exc:
        extractor.extract_outline(srt)

    assert exc.value.stage == "ANALYZE"
    assert studio_error_code(exc.value) == "provider_error"
    assert studio_failure_context(exc.value, "production") == {"failure_stage": "analyze", "http_status": 500, "upstream_error_type": "upstream_unavailable"}


def test_timeline_call_failure_report_carries_http_status():
    # The timeline stage aggregates chunk reports and has no exception chain to walk.
    from backend.core.sentry_setup import studio_failure_context
    from backend.pipeline.failures import timeline_failure_from_report

    report = {"parsed": 0, "chunks": [
        {"outcome": "call_failed", "error_code": "provider_error", "http_status": 503},
    ]}
    failure = timeline_failure_from_report(2, report)
    assert failure.code == "provider_error"
    assert studio_failure_context(failure, "production") == {"failure_stage": "analyze", "http_status": 503, "upstream_error_type": "upstream_unavailable"}

    no_status = timeline_failure_from_report(2, {"parsed": 0, "chunks": [
        {"outcome": "call_failed", "error_code": "connection"},
    ]})
    assert studio_failure_context(no_status, "production") == {"failure_stage": "analyze"}

    from backend.core.upstream_errors import HINT_KEYS, UpstreamErrorType
    quota = timeline_failure_from_report(2, {"parsed": 0, "chunks": [
        {"outcome": "call_failed", "error_code": "authentication",
         "upstream_error_type": "insufficient_quota", "http_status": 403},
    ]})
    assert quota.upstream_error_type == "insufficient_quota"
    assert HINT_KEYS[UpstreamErrorType.INSUFFICIENT_QUOTA] in quota.user_message()
    assert "insufficient_user_quota" not in quota.user_message()


@pytest.mark.parametrize('error, code', [
    (ConnectionError('Connection error.'), 'connection'),
    (TimeoutError('Request timed out.'), 'timeout'),
    (type('RateLimitError', (Exception,), {'status_code': 429})('Error code: 429 - rate limit'), 'rate_limited'),
])
def test_offline_failure_shows_one_fixed_translatable_sentence(tmp_path, prompt_files, monkeypatch, caplog, error, code):
    """RC156 Win QA c5: 「모델 서비스에 연결할 수 없습니다…」 used to end with the provider's English 「Connection error.」."""
    from backend.pipeline.failures import MODEL_CALL_MESSAGES
    srt = tmp_path / 'input.srt'
    srt.write_text(SRT, encoding='utf-8')
    extractor = _extractor(tmp_path, prompt_files, monkeypatch, [error])
    with pytest.raises(PipelineFailure) as caught:
        extractor.extract_outline(srt)
    assert caught.value.code == code
    assert caught.value.user_message() == MODEL_CALL_MESSAGES[code]
    assert str(error) not in caught.value.user_message()
    assert str(error) not in caplog.text
    assert code in caplog.text  # only the stable error type is retained
