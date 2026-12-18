"""Local faster-whisper engine (in-process + isolated worker subprocess)."""
import contextvars
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List

from backend.utils.speech_parts.types_and_audio import (
    SIMPLIFIED_ZH_INITIAL_PROMPT,
    LanguageCode,
    SpeechRecognitionConfig,
    SpeechRecognitionError,
    _should_decode_with_ffmpeg,
    describe_whisper_failure,
    resolve_local_whisper_backend,
    srt_body_has_cue_text,
    srt_has_cue_text,
    vad_backend_failed,
)
from backend.utils.speech_parts.whisper_clock import (
    WHISPER_TIMEOUT_MESSAGE,
    WHISPER_WORKER_CRASH_MESSAGE,
    _await_whisper,
    _close_segments,
    _emit_whisper_progress,
    _emit_worker_event,
    _ensure_whisper_clock,
    _fail_whisper_clock,
    _positive_duration,
    _pulse_whisper_progress,
    _stop_whisper_worker,
    _WhisperClock,
    local_whisper_budget_seconds,
)

logger = logging.getLogger("backend.utils.speech_recognizer")


def _sr():
    from backend.utils import speech_recognizer

    return speech_recognizer


def run_whisper_local_subprocess(
    video_path: Path,
    output_path: Path,
    config: SpeechRecognitionConfig,
    stop_errors: tuple,
) -> Path:
    """Execute faster-whisper in an isolated child process with live progress, timeout, and cancellation."""
    from backend.core import project_cancellation
    from backend.core.job_budget import pause_clip_job_budget
    from backend.core.memory_guard import recommended_whisper_cpu_threads
    from backend.utils import transcription_progress

    sr = _sr()
    cpu_threads = str(max(1, int(recommended_whisper_cpu_threads())))
    env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONFAULTHANDLER": "1",
        "AUTOCLIP_WHISPER_IN_PROCESS": "1",
        "OMP_NUM_THREADS": cpu_threads,
        "MKL_NUM_THREADS": cpu_threads,
        "OPENBLAS_NUM_THREADS": cpu_threads,
        "CT2_NUM_THREADS": cpu_threads,
    }
    with pause_clip_job_budget(), tempfile.TemporaryDirectory(
        prefix="autoclip-whisper-worker-", ignore_cleanup_errors=True
    ) as tmp_dir, tempfile.TemporaryFile() as stderr_log:
        # Probe inside pause_clip_job_budget() so up-to-30s ffprobe never consumes clip-job budget.
        probed_duration = _positive_duration(sr.probe_media_duration(video_path))
        state_lock = threading.Lock()
        budget_state: dict[str, Any] = {"clock": None, "total": probed_duration, "settled": True, "heartbeats": 0}
        error_file = Path(tmp_dir) / "error.json"
        cmd = [
            sys.executable,
            str(sr._WHISPER_WORKER_SCRIPT),
            "--video", str(video_path),
            "--output", str(output_path),
            "--model", str(config.model),
            "--language", str(config.language.value),
            "--timeout", str(int(config.timeout or 0)),
            "--error-file", str(error_file),
        ]
        try:
            proc = sr._spawn_whisper_worker(cmd, env=env, stderr_file=stderr_log)
        except TypeError:
            # Test doubles may stub `_spawn_whisper_worker(cmd, **kwargs)` without `stderr_file`.
            proc = sr._spawn_whisper_worker(cmd, env=env)
        ctx = contextvars.copy_context()

        def _ensure_transcribe_clock() -> _WhisperClock:
            with state_lock:
                clock = budget_state["clock"]
                if clock is None:
                    known = budget_state.get("total")
                    explicit = bool(config.timeout and float(config.timeout) > 0)
                    clock = _WhisperClock(
                        local_whisper_budget_seconds(config.timeout, known),
                        unknown_provisional=(not explicit and known is None),
                    )
                    budget_state["clock"] = clock
                return clock

        def _drain_progress() -> None:
            stream = getattr(proc, "stdout", None)
            if stream is None:
                return
            try:
                for raw_line in stream:
                    line = (raw_line or "").strip()
                    if not line or not line.startswith("{"):
                        continue
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    kind = msg.get("type")
                    if kind == "stage" and msg.get("stage") == "transcribing":
                        _ensure_transcribe_clock()
                    elif kind == "duration":
                        heard = _positive_duration(msg.get("duration"))
                        if heard is not None:
                            clock = _ensure_transcribe_clock()
                            with state_lock:
                                budget_state["total"] = heard
                            clock.adopt_duration(config.timeout, heard)
                    elif kind == "heartbeat":
                        with state_lock:
                            budget_state["heartbeats"] = int(budget_state.get("heartbeats") or 0) + 1
                    elif kind == "progress":
                        processed = msg.get("processed")
                        total = msg.get("total")
                        if isinstance(processed, (int, float)) and isinstance(total, (int, float)):
                            _ensure_transcribe_clock()
                            # Never adopt synthetic heartbeat totals as audio duration;
                            # genuine audio length arrives via the explicit "duration" event.
                            ctx.run(transcription_progress.report, float(processed), float(total))
            except Exception as exc:  # noqa: BLE001
                logger.debug("whisper progress line parse skipped (%s)", type(exc).__name__)

        reader = threading.Thread(target=_drain_progress, name="whisper-worker-progress", daemon=True)
        reader.start()
        startup_deadline = sr.time.monotonic() + float(sr.WHISPER_WORKER_STARTUP_TIMEOUT_SEC)
        try:
            while proc.poll() is None:
                project_cancellation.checkpoint()
                with state_lock:
                    clock = budget_state["clock"]
                if clock is None:
                    startup_left = startup_deadline - sr.time.monotonic()
                    if startup_left <= 0:
                        _stop_whisper_worker(proc, kill_tree=True)
                        raise SpeechRecognitionError(WHISPER_TIMEOUT_MESSAGE)
                    wait_slice = min(sr.WHISPER_POLL_SEC, max(0.01, startup_left))
                else:
                    rem = clock.remaining()
                    if rem <= 0:
                        _stop_whisper_worker(proc, kill_tree=True)
                        _fail_whisper_clock(clock)
                    _pulse_whisper_progress(clock, budget_state)
                    wait_slice = min(sr.WHISPER_POLL_SEC, max(0.01, rem))
                try:
                    proc.wait(timeout=wait_slice)
                except subprocess.TimeoutExpired:
                    pass
            project_cancellation.checkpoint()
        except stop_errors:
            _stop_whisper_worker(proc, kill_tree=True)
            raise
        finally:
            _stop_whisper_worker(proc, kill_tree=(proc.poll() is None))
            reader.join(timeout=2.0)
            stream = getattr(proc, "stdout", None)
            if stream is not None:
                try:
                    stream.close()
                except Exception as exc:  # noqa: BLE001
                    logger.debug("subprocess stream close skipped (%s)", type(exc).__name__)

        rc = proc.poll()
        if rc == 0 and output_path.exists() and srt_has_cue_text(output_path):
            return output_path
        if error_file.is_file():
            try:
                err_payload = json.loads(error_file.read_text(encoding="utf-8"))
                message = str(err_payload.get("message") or "").strip()
                if message:
                    raise SpeechRecognitionError(message)
            except (OSError, ValueError):
                pass
        stderr_tail = ""
        try:
            stderr_log.seek(0, os.SEEK_END)
            stderr_log.seek(max(0, stderr_log.tell() - 2048))
            stderr_tail = stderr_log.read().decode("utf-8", errors="replace").strip()[-300:]
        except OSError:
            pass
        logger.warning("로컬 Whisper 서브프로세스 비정상 종료: returncode=%s tail=%s", rc, stderr_tail or "<empty>")
        raise SpeechRecognitionError(WHISPER_WORKER_CRASH_MESSAGE)


def run_whisper_local(
    video_path: Path,
    output_path: Path,
    config: SpeechRecognitionConfig,
    *,
    segments_to_srt_fn: Callable[[List[Dict[str, Any]]], str],
    subprocess_runner: Callable[[Path, Path, SpeechRecognitionConfig, tuple], Path],
) -> Path:
    """로컬 faster-whisper로 자막을 생성합니다(데스크톱에서 필요 시 설치되는 런타임)."""
    from backend.core.job_budget import JobDurationExceeded
    from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted
    from backend.services import whisper_runtime

    sr = _sr()
    stop_errors = (JobStopped, ProjectDeleted, ServiceRestarted, JobDurationExceeded)

    if not whisper_runtime.is_installed():
        raise SpeechRecognitionError(
            "로컬 Whisper 런타임이 설치되지 않았습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 설치하고 "
            "모델을 하나 내려받은 뒤 다시 시도하세요. .srt 자막과 함께 다시 가져와도 됩니다."
        )

    if not video_path.exists():
        raise SpeechRecognitionError(f"동영상 파일이 존재하지 않습니다: {video_path}")
    if video_path.stat().st_size == 0:
        raise SpeechRecognitionError(f"동영상 파일이 비어 있습니다: {video_path}")
    if output_path.exists() and srt_has_cue_text(output_path):
        logger.info(f"자막 파일이 이미 있어 Whisper 처리를 건너뜁니다: {output_path}")
        return output_path
    if output_path.exists():
        # 지난번에 빈 파일만 써 놓은 경우는 전사 성공으로 보면 안 됩니다. 그러면 재시도할 때마다 Whisper를 계속 건너뜁니다.
        try:
            output_path.unlink()
        except OSError:
            logger.warning("빈 자막 파일을 삭제할 수 없어 덮어쓰기를 시도합니다: %s", output_path)

    try:
        language = None if config.language == LanguageCode.AUTO else config.language.value.split("-")[0]
        models_dir = str(whisper_runtime.get_models_dir() / "hub")
        device, compute_type = resolve_local_whisper_backend()
        from backend.services.whisper_model_manager import canonical_model_name, get_model_manager

        manager = get_model_manager()
        cached_model = manager.get_local_model_path(config.model)
        if cached_model is None and canonical_model_name(config.model) in manager.model_configs:
            # Never hand a bare model name to faster-whisper: its own download ignores the
            # mirror fallback and shows no status (RC156 Win QA #6). Download via the manager.
            try:
                from backend.core.job_budget import pause_clip_job_budget

                with pause_clip_job_budget():
                    cached_model = manager.ensure_downloaded(config.model)
            except stop_errors:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("Whisper 모델 %s 다운로드 실패: %s: %s", config.model, type(exc).__name__, exc)
                raise SpeechRecognitionError(
                    f"Whisper 모델 {config.model} 다운로드에 실패했습니다. "
                    "네트워크를 확인한 뒤 「설정 → 기본 모델 → 음성을 자막으로」에서 모델을 다시 내려받거나 .srt 자막과 함께 다시 가져오세요."
                ) from exc
        logger.info(
            "faster-whisper로 자막 생성: model=%s lang=%s device=%s compute=%s",
            config.model, language or "auto", device, compute_type,
        )

        if sr._use_whisper_subprocess():
            return subprocess_runner(video_path, output_path, config, stop_errors)

        whisper_runtime.ensure_on_path()  # faster_whisper를 가져올 수 있게 함
        from faster_whisper import WhisperModel  # 지연 가져오기: 런타임 설치 디렉터리에 있는 패키지

        def load_model(use_device: str, use_compute: str):
            from backend.core.memory_guard import recommended_whisper_cpu_threads

            return WhisperModel(
                str(cached_model) if cached_model else config.model,
                device=use_device,
                compute_type=use_compute,
                download_root=models_dir,
                cpu_threads=recommended_whisper_cpu_threads(),
                num_workers=1,
            )

        audio_input = str(video_path)
        # One clock for VAD retry and the CPU retry below. Download and
        # model load stay outside it.
        budget_state: dict = {"clock": None, "total": None, "settled": False}

        def transcribe(model, *, vad_filter: bool):
            nonlocal audio_input
            clock = _ensure_whisper_clock(budget_state, video_path, config.timeout)
            _emit_worker_event({"type": "stage", "stage": "transcribing"})

            def collect():
                nonlocal audio_input
                clock.check()
                seg_iter = None
                try:
                    transcribe_kwargs: Dict[str, Any] = {
                        "language": language,
                        "vad_filter": vad_filter,
                        "word_timestamps": True,
                    }
                    if language == "zh" and config.language != LanguageCode.CHINESE_TRADITIONAL:
                        transcribe_kwargs["initial_prompt"] = SIMPLIFIED_ZH_INITIAL_PROMPT
                    try:
                        seg_iter, info = model.transcribe(audio_input, **transcribe_kwargs)
                    except stop_errors:
                        raise
                    except Exception as exc:  # noqa: BLE001
                        if not isinstance(audio_input, str) or not _should_decode_with_ffmpeg(exc, video_path):
                            raise
                        logger.warning(
                            "Whisper PyAV 디코딩 실패(%s), 내장 ffmpeg로 오디오 트랙을 추출해 재시도합니다",
                            type(exc).__name__,
                        )
                        audio_input = sr._decode_audio_via_ffmpeg(video_path, clock, exc)
                        clock.check()
                        seg_iter, info = model.transcribe(audio_input, **transcribe_kwargs)
                    heard = _positive_duration(getattr(info, "duration", None))
                    if heard is not None:
                        budget_state["total"] = heard
                        clock.adopt_duration(config.timeout, heard)
                        _emit_worker_event({"type": "duration", "duration": heard})
                    budget_state["settled"] = True
                    total = budget_state.get("total")
                    collected = []
                    for segment in seg_iter:
                        clock.check()
                        collected.append({
                            "start": segment.start,
                            "end": segment.end,
                            "text": segment.text,
                            "words": [
                                {"text": word.word, "start": word.start, "end": word.end}
                                for word in (getattr(segment, "words", None) or [])
                            ],
                        })
                        _emit_whisper_progress(clock, segment.end, total)
                    clock.check()
                    _emit_whisper_progress(clock, total, total, done=True)
                    return collected, info
                finally:
                    _close_segments(seg_iter)

            return _await_whisper(
                clock, collect, pulse=lambda: _pulse_whisper_progress(clock, budget_state),
            )

        def transcribe_with_vad_fallback(model):
            try:
                collected, info = transcribe(model, vad_filter=True)
            except stop_errors:
                raise
            except Exception as exc:  # noqa: BLE001
                if not vad_backend_failed(exc):
                    raise
                logger.warning(
                    "음성 활동 감지 실패(%s), 무음 필터링 없이 다시 전사합니다",
                    type(exc).__name__,
                )
                return transcribe(model, vad_filter=False)
            if any((seg.get("text") or "").strip() for seg in collected):
                return collected, info
            logger.info("무음 필터링을 켠 상태에서 음성이 인식되지 않아, 무음 필터링을 끄고 한 번 더 시도합니다")
            return transcribe(model, vad_filter=False)

        try:
            model = load_model(device, compute_type)
        except stop_errors:
            raise
        except Exception as exc:  # noqa: BLE001
            if device == "cpu":
                raise
            logger.warning("Whisper를 %s에서 로드할 수 없어(%s) CPU로 전환합니다", device, type(exc).__name__)
            device = "cpu"
            model = load_model("cpu", "int8")

        try:
            from backend.core.job_budget import pause_clip_job_budget

            with pause_clip_job_budget():
                segments, _info = transcribe_with_vad_fallback(model)
        except stop_errors:
            raise
        except RuntimeError as exc:
            if device == "cpu":
                raise
            logger.warning(
                "Whisper가 %s에서 전사에 실패해(%s) CPU로 재시도합니다",
                device, type(exc).__name__,
            )
            from backend.core.job_budget import pause_clip_job_budget

            with pause_clip_job_budget():
                segments, _info = transcribe_with_vad_fallback(load_model("cpu", "int8"))

        cues = [seg for seg in segments if (seg.get("text") or "").strip()]
        if not cues:
            raise SpeechRecognitionError("Whisper가 음성을 인식하지 못했습니다")

        body = segments_to_srt_fn(cues)
        if not srt_body_has_cue_text(body):
            raise SpeechRecognitionError("Whisper가 음성을 인식하지 못했습니다")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(body, encoding="utf-8")
        from backend.utils.word_timing import sidecar_path, write_word_timing

        try:
            write_word_timing(output_path, cues, getattr(_info, "language", language))
        except (ValueError, OSError):
            sidecar_path(output_path).unlink(missing_ok=True)
            logger.warning("단어 단위 시간을 사용할 수 없어 일반 자막을 유지합니다")
        logger.info(f"로컬 faster-whisper 자막 생성 성공: {output_path}")
        return output_path

    except (SpeechRecognitionError, *stop_errors):
        raise
    except ModuleNotFoundError as e:
        raise SpeechRecognitionError(
            f"Whisper 런타임에 의존성이 없습니다({e}). 「설정 → 기본 모델 → 음성을 자막으로」에서 Whisper를 다시 설치하세요."
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("로컬 faster-whisper 자막 생성 실패: %s: %s", type(e).__name__, e)
        raise SpeechRecognitionError(describe_whisper_failure(e)) from e
