"""Optional, isolated CPU SenseVoice runtime. No FunASR imports in this process."""
from contextlib import contextmanager
import errno
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave

from backend.core.path_utils import get_data_directory
from backend.utils.ffmpeg_utils import get_ffmpeg_path

logger = logging.getLogger(__name__)
MODEL = 'SenseVoiceSmall'
VERSION = 1
LOCK_POLL_INTERVAL_SECONDS = 0.25
TRANSCRIBE_LOCK_WAIT_SECONDS = 30 * 60
_status_lock = threading.RLock()


def root():
    return get_data_directory() / 'sensevoice'


def packages():
    # FunASR leaves transformers unbounded; 5.x needs hub>=1, but this runtime
    # intentionally uses hub<1. Keep the version verified with real speech.
    cpu = '+cpu' if sys.platform != 'darwin' else ''
    return ['funasr==1.3.14', f'torch==2.8.0{cpu}', f'torchaudio==2.8.0{cpu}',
            'setuptools==80.9.0', 'huggingface-hub<1', 'transformers==4.57.6',
            'numpy<3', 'editdistance==0.8.1']


def status():
    try:
        with _status_lock:
            value = json.loads((root() / 'status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        value = {'status': 'not_installed', 'message': ''}
    if not isinstance(value, dict) or value.get('status') not in {'not_installed', 'installing', 'ready', 'error'}:
        value = {'status': 'not_installed', 'message': ''}
    # Validate paths without importing a large optional runtime on every poll.
    try:
        with _status_lock:
            ready = json.loads((root() / 'ready.json').read_text(encoding='utf-8'))
        valid = (isinstance(ready, dict) and isinstance(ready.get('paths'), dict)
                 and ready['version'] == VERSION and (root() / 'runtime' / 'funasr' / '__init__.py').exists()
                 and all(Path(p).resolve().is_relative_to((root() / 'models').resolve())
                         and (Path(p) / 'model.pt').exists() for p in ready['paths'].values())
                 and set(ready['paths']) == {'model', 'vad_model'})
    except (OSError, ValueError, KeyError, TypeError):
        valid = False
    if valid and value['status'] != 'installing':
        value = {'status': 'ready', 'message': ''}
    elif value.get('status') == 'ready':
        value = {'status': 'not_installed', 'message': '모델 파일이 없습니다. 모델을 다시 준비해 주세요'}
    if value.get('status') == 'installing':
        try:
            with operation():
                value = {'status': 'error', 'message': '지난 모델 준비가 중단되었습니다. 다시 시도해 주세요'}
        except RuntimeError:
            pass
    return {**value, 'model': MODEL}


def _state(state, message=''):
    # Windows can reject simultaneous replacements, and also replacing an open
    # status reader. Share this lock with status(), in addition to the operation
    # lock that excludes another process's installer/inference.
    with _status_lock:
        _write_state(state, message)


def _write_state(state, message):
    _write_document('status.json', {'status': state, 'message': message})


def _write_document(name, value):
    with _status_lock:
        _replace_document(name, value)


def _replace_document(name, value):
    base = root()
    base.mkdir(parents=True, exist_ok=True)
    # Never reuse an interrupted writer's file (which can be read-only on Windows).
    # Close the unique file before replacing: Windows cannot rename open files.
    pending = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=base,
                                         prefix=Path(name).stem + '-', suffix='.tmp', delete=False) as stream:
            pending = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False)
        os.replace(pending, base / name)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def _is_lock_contention(exc: OSError) -> bool:
    if isinstance(exc, BlockingIOError):
        return True
    err = getattr(exc, 'errno', None)
    winerr = getattr(exc, 'winerror', None)
    return err in {errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES, errno.EDEADLK} or winerr in {33, 36}


@contextmanager
def operation(*, wait_seconds: float = 0.0):
    """Cross-process lock: API installs and Celery inference share the data dir.

    UI/admin calls keep ``wait_seconds=0`` (fail fast on contention). Transcription calls pass
    a positive ``wait_seconds`` so concurrent batch jobs queue instead of failing (#856) while
    honoring cancellation checkpoints on every poll tick.
    """
    from contextlib import nullcontext
    from backend.core import project_cancellation
    from backend.core.job_budget import pause_clip_job_budget

    base = root()
    base.mkdir(parents=True, exist_ok=True)
    wait = max(0.0, float(wait_seconds or 0.0))
    deadline = time.monotonic() + wait if wait > 0 else 0.0
    waited_logged = False
    with open(base.parent / 'sensevoice.lock', 'a+b') as handle:
        # Pause the clip-job budget only while waiting to acquire the lock so queue wait
        # is exempt while active extraction/inference/alignment still counts normally.
        with pause_clip_job_budget() if wait > 0 else nullcontext():
            while True:
                if wait > 0:
                    project_cancellation.checkpoint()
                try:
                    if sys.platform == 'win32':
                        import msvcrt
                        handle.seek(0, os.SEEK_END)
                        if handle.tell() == 0:
                            handle.write(b'0')
                            handle.flush()
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        handle.seek(0)
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if not _is_lock_contention(exc) or wait <= 0 or time.monotonic() >= deadline:
                        raise RuntimeError('SenseVoice가 준비 중이거나 전사 중입니다. 완료된 뒤 다시 시도해 주세요') from None
                    if not waited_logged:
                        logger.info('SenseVoice가 사용 중입니다. 현재 작업이 로컬 전사 락을 기다리며 대기 중…')
                        waited_logged = True
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise RuntimeError('SenseVoice가 준비 중이거나 전사 중입니다. 완료된 뒤 다시 시도해 주세요') from None
                    time.sleep(min(float(LOCK_POLL_INTERVAL_SECONDS), max(0.01, remaining)))
        try:
            yield
        finally:
            if sys.platform == 'win32':
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


_OOM_PATTERN = re.compile(
    r'MemoryError|OutOfMemoryError|std::bad_alloc|cannot allocate memory|'
    r'not enough memory|paging file is too small|\bKilled\b',
    re.IGNORECASE,
)
_MISSING_BINARY_PATTERN = re.compile(
    r'WinError\s*(?:126|127|1114)|DLL load failed|vcomp140|libomp|dyld|'
    r'Library not loaded|cannot open shared object|ModuleNotFoundError|ImportError|'
    r'No such file or directory.*(?:\.dll|\.so|\.dylib|ffmpeg|python)',
    re.IGNORECASE,
)
_NATIVE_CRASH_PATTERN = re.compile(
    r'Fatal Python error|Segmentation fault|Illegal instruction|Abort trap|Bus error',
    re.IGNORECASE,
)
_DISK_FULL_PATTERN = re.compile(
    r'No space left on device|ENOSPC|not enough space on the disk|WinError\s*112',
    re.IGNORECASE,
)
_NETWORK_ERROR_PATTERN = re.compile(
    r'ConnectionError|ReadTimeout|ConnectTimeout|SSLError|MaxRetryError|'
    r'LocalEntryNotFoundError|HFValidationError|Temporary failure in name resolution|'
    r'Failed to establish a new connection|RepositoryNotFoundError|'
    r'\b(?:401|403|429|502|503|504)\s+Client Error|\b(?:502|503|504)\b.*(?:Gateway|Unavailable)',
    re.IGNORECASE,
)
_PERMISSION_ERROR_PATTERN = re.compile(
    r'PermissionError|Access is denied|WinError\s*5\b|EACCES|Operation not permitted',
    re.IGNORECASE,
)
_MODEL_CORRUPT_PATTERN = re.compile(
    r'Invalid model cache path|UnpicklingError|PytorchStreamReader failed|'
    r'zip archive|corrupt|JSONDecodeError|EOFError',
    re.IGNORECASE,
)
_ERROR_LINE_PATTERN = re.compile(
    r'Error|Exception|Fatal|Killed|WinError|Errno|ModuleNotFoundError|'
    r'ImportError|MemoryError|DLL|dyld|Library not loaded',
    re.IGNORECASE,
)
_WIN_PATH_RE = re.compile(r'(?:\\\\\?\\)?(?:[A-Za-z]:\\|\\\\)[^\s\'"(),:;]+')
_UNIX_PATH_RE = re.compile(
    r'(?<![A-Za-z0-9_])/(?:Users|home|var|private|tmp|opt|Applications|Volumes|mnt|media|root|Library|usr|etc)/[^\s\'"(),:;]+'
)
_SAFE_CODE_EXTS = frozenset({'.py', '.dll', '.pyd', '.so', '.dylib'})
_SECRET_RE = re.compile(
    r'(?:(?:sk-|hf_|AIza|xai-)[A-Za-z0-9_.\-]+|Bearer\s+[^\s\'"(),;]+)',
    re.IGNORECASE,
)
_URL_RE = re.compile(r'https?://[^\s\'"<>]+', re.IGNORECASE)


def _read_log_tail(log, limit: int = 12000) -> str:
    log.seek(0, os.SEEK_END)
    log.seek(max(0, log.tell() - limit))
    return log.read().decode('utf-8', errors='replace')


def _log_subprocess_failure(stage, log) -> str:
    # Dependency/model logs stay in the local diagnostic log, including timeouts.
    # Use warning (not error): handled SenseVoice failures degrade to whisper_local,
    # and LoggingIntegration(event_level=ERROR) would otherwise spam Sentry.
    tail = _read_log_tail(log, limit=12000)
    logger.warning('SenseVoice %s failed: %s', stage, tail)
    return tail


def _classify_worker_failure(returncode: int, tail: str) -> str:
    if returncode in (-9, 137, -1073741571, 3221225725) or _OOM_PATTERN.search(tail):
        return 'oom'
    if returncode in (127, -1073741515, 3221225781) or _MISSING_BINARY_PATTERN.search(tail):
        return 'missing_binary'
    if returncode < 0 or returncode in (-1073741819, 3221225477, -1073741795, 3221225501) or _NATIVE_CRASH_PATTERN.search(tail):
        return 'native_crash'
    if _DISK_FULL_PATTERN.search(tail):
        return 'disk_full'
    if _NETWORK_ERROR_PATTERN.search(tail):
        return 'network_error'
    if _PERMISSION_ERROR_PATTERN.search(tail):
        return 'permission_denied'
    if _MODEL_CORRUPT_PATTERN.search(tail):
        return 'model_corrupt'
    return 'unknown'


def _redact_path_match(match: re.Match) -> str:
    raw = match.group(0)
    base = raw.replace('\\', '/').rstrip('/').rsplit('/', 1)[-1]
    ext = Path(base).suffix.lower()
    if ext in _SAFE_CODE_EXTS and len(base) <= 64 and re.fullmatch(r'[A-Za-z0-9._-]+', base):
        return f'<path>/{base}'
    return '<path>'


def _sanitize_diagnostic_tail(tail: str, max_chars: int = 240) -> str:
    if not tail:
        return ''
    lines = [line.strip() for line in tail.splitlines() if line.strip()]
    if not lines:
        return ''
    picked = [
        line for line in lines[-20:]
        if _ERROR_LINE_PATTERN.search(line) and not line.lower().startswith('traceback (most recent')
    ]
    selected = picked[-3:] if picked else lines[-2:]
    joined = ' | '.join(selected)
    joined = _SECRET_RE.sub('<redacted>', joined)
    joined = _URL_RE.sub(lambda m: m.group(0).split('?', 1)[0][:64], joined)
    joined = _WIN_PATH_RE.sub(_redact_path_match, joined)
    joined = _UNIX_PATH_RE.sub(_redact_path_match, joined)
    joined = re.sub(r'\s+', ' ', joined).strip()
    if len(joined) > max_chars:
        joined = joined[-max_chars:].lstrip()
    return joined


def _format_diagnostic_suffix(label: str, value: str, returncode: int, tail: str) -> str:
    reason = _classify_worker_failure(returncode, tail)
    detail = _sanitize_diagnostic_tail(tail)
    parts = [f'{label}={value}', f'exit={returncode}', f'reason={reason}']
    if detail:
        parts.append(f'detail={detail}')
    return ' [' + ' '.join(parts) + ']'


def _run_subprocess(command, **kwargs):
    from backend.core import project_cancellation
    if project_cancellation._current.get():
        return project_cancellation.run(command, **kwargs)
    return subprocess.run(command, **kwargs)


def worker(action, result, audio=None, language='auto', timeout=None, deny_network=False):
    command = [sys.executable, '-S', str(Path(__file__).with_name('sensevoice_worker.py')),
               action, '--root', str(root()), '--result', str(result), '--language', language]
    if audio:
        command += ['--audio', str(audio)]
    if deny_network:
        command += ['--deny-network']
    # Logs can contain private text. Keep them in the local diagnostic log only.
    with tempfile.TemporaryFile() as log:
        try:
            completed = _run_subprocess(command, stdout=log, stderr=log, timeout=timeout,
                                        env={**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8',
                                             'PYTHONFAULTHANDLER': '1'})
        except subprocess.TimeoutExpired:
            _log_subprocess_failure('worker timeout', log)
            raise  # Preserve the transcription timeout classification.
        except OSError as exc:
            reason = 'missing_binary' if isinstance(exc, FileNotFoundError) else 'permission_denied' if isinstance(exc, PermissionError) else 'unknown'
            logger.warning('SenseVoice worker spawn failed (%s): %s', reason, type(exc).__name__)
            raise RuntimeError(
                'SenseVoice 모델 실행에 실패했습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 모델을 다시 준비하세요. 계속 실패하면 개인정보를 가린 로그를 첨부하세요'
                f' [action={action} exit=-1 reason={reason} detail={type(exc).__name__}]'
            ) from None
        if completed.returncode:
            tail = _log_subprocess_failure(f'worker (exit={completed.returncode})', log)
            diag = _format_diagnostic_suffix('action', action, completed.returncode, tail)
            raise RuntimeError(
                'SenseVoice 모델 실행에 실패했습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 모델을 다시 준비하세요. 계속 실패하면 개인정보를 가린 로그를 첨부하세요' + diag
            )


def _installation_command(runtime):
    command = [sys.executable, '-m', 'pip', 'install', '--target', str(runtime)]
    wheels = Path(__file__).with_name('runtime_wheels')
    # The native Windows launcher can retain \\?\ on sys.executable while
    # module paths have no prefix. Compare directories by filesystem identity.
    try:
        python_root = Path(__file__).resolve().parents[2] / 'python'
        bundled = any(parent.samefile(python_root) for parent in Path(sys.executable).resolve().parents)
    except OSError:
        # A source checkout does not contain the packaged Python directory.
        bundled = False
    binary = 'torch,torchaudio'
    if bundled:
        if not list(wheels.glob('editdistance-0.8.1-*.whl')):
            raise RuntimeError('SenseVoice 로컬 구성 요소가 없습니다. AutoClip을 다시 설치한 뒤 시도해 주세요')
        # CPython 3.13 has no upstream editdistance wheel. The release builder
        # supplies one for this portable interpreter; never compile on a user's machine.
        binary += ',editdistance'
        command += ['--find-links', str(wheels)]
    command += ['--only-binary', binary, *packages()]
    if sys.platform != 'darwin':
        command += ['--extra-index-url', 'https://download.pytorch.org/whl/cpu']
    return command


def _prepare():
    _state('installing', '구성 요소를 설치하는 중입니다. 처음 다운로드에는 몇 분이 걸릴 수 있습니다')
    try:
        runtime = root() / 'runtime'
        command = _installation_command(runtime)
        with _status_lock:
            (root() / 'ready.json').unlink(missing_ok=True)
        shutil.rmtree(runtime, ignore_errors=True)
        with tempfile.TemporaryFile() as log:
            try:
                completed = subprocess.run(command, stdout=log, stderr=log, timeout=1800,
                                           env={**os.environ, 'PIP_PROGRESS_BAR': 'off', 'PYTHONIOENCODING': 'utf-8'})
            except subprocess.TimeoutExpired as exc:
                _log_subprocess_failure('pip timeout', log)
                raise RuntimeError('SenseVoice 구성 요소 설치에 실패했습니다. 네트워크와 디스크 공간을 확인한 뒤 다시 시도해 주세요') from exc
            if completed.returncode:
                tail = _log_subprocess_failure('pip', log)
                diag = _format_diagnostic_suffix('stage', 'pip', completed.returncode, tail)
                raise RuntimeError('SenseVoice 구성 요소 설치에 실패했습니다. 네트워크와 디스크 공간을 확인한 뒤 다시 시도해 주세요' + diag)
        _state('installing', 'SenseVoiceSmall 모델을 다운로드하고 확인하는 중입니다')
        result = root() / 'prepare-result.json'
        worker('prepare', result, timeout=1800)
        value = json.loads(result.read_text(encoding='utf-8'))
        value['version'] = VERSION
        _write_document('ready.json', value)
        result.unlink(missing_ok=True)
        _state('ready')
    except Exception as exc:
        _state('error', str(exc) if isinstance(exc, RuntimeError) else 'SenseVoice 준비에 실패했습니다. 네트워크를 확인한 뒤 다시 시도해 주세요')
        raise


def prepare():
    with operation():
        _prepare()


def start_prepare():
    lock = operation()
    lock.__enter__()
    def run():
        try:
            _prepare()
        except Exception as exc:
            logger.warning('SenseVoice preparation failed: %s: %s', type(exc).__name__, exc)
        finally:
            lock.__exit__(None, None, None)
    try:
        _state('installing', '구성 요소를 준비하는 중…')
        threading.Thread(target=run, daemon=True).start()
    except Exception:
        lock.__exit__(None, None, None)
        raise
    return status()


def uninstall():
    with operation():
        shutil.rmtree(root())
    return status()


def transcribe(video, output=None, language='auto', timeout=0, *, deny_network=False):
    from backend.core import project_cancellation
    from backend.core.job_budget import JobDurationExceeded
    from backend.services.sensevoice_alignment import aligned_cues
    from backend.utils.speech_recognizer import SpeechRecognitionError, SpeechRecognizer
    from backend.utils.word_timing import write_word_timing
    language = {'zh-TW': 'zh', 'en-US': 'en', 'en-GB': 'en'}.get(language, language)
    if language not in {'auto', 'zh', 'en', 'ja', 'ko', 'yue'}:
        raise SpeechRecognitionError('SenseVoiceSmall은 중국어, 광둥어, 영어, 일본어, 한국어를 지원합니다. 지원되는 언어를 선택하거나 자동 감지를 사용해 주세요')
    output = Path(output) if output else Path(video).with_suffix('.srt')
    stop_errors = (
        project_cancellation.JobStopped,
        project_cancellation.ProjectDeleted,
        project_cancellation.ServiceRestarted,
        JobDurationExceeded,
    )
    from backend.core.desktop_env_guard import ffmpeg_asr_extract_args, short_ascii_workdir, stage_safe_media_input

    try:
        with (
            operation(wait_seconds=TRANSCRIBE_LOCK_WAIT_SECONDS),
            short_ascii_workdir(prefix='sv') as temporary,
        ):
            if status()['status'] != 'ready':
                raise RuntimeError('SenseVoice가 아직 준비되지 않았습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 SenseVoiceSmall 모델을 준비하세요')
            safe_video = stage_safe_media_input(video, temporary)
            audio, result = temporary / 'audio.wav', temporary / 'result.json'
            extracted = _run_subprocess(
                ffmpeg_asr_extract_args(safe_video, audio, ffmpeg_bin=get_ffmpeg_path()),
                capture_output=True,
                timeout=timeout or 300,
            )
            if extracted.returncode:
                raise RuntimeError('SenseVoice가 영상 오디오 트랙을 읽을 수 없습니다. 영상에 재생 가능한 음성이 있는지 확인해 주세요')
            with wave.open(str(audio), 'rb') as source:
                duration_ms = source.getnframes() * 1000 // source.getframerate()
            worker_timeout = timeout if timeout else max(600, int(duration_ms / 1000 * 3) + 120)
            worker('transcribe', result, audio, language, worker_timeout, deny_network)
            cues = aligned_cues(json.loads(result.read_text(encoding='utf-8')), duration_ms)
            output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=output.parent, delete=False) as stream:
                pending = Path(stream.name)
                stream.write(SpeechRecognizer._segments_to_srt(cues))
            try:
                os.replace(pending, output)
                write_word_timing(output, cues, language, source='sensevoice')
            finally:
                pending.unlink(missing_ok=True)
            return output
    except stop_errors:
        raise
    except subprocess.TimeoutExpired:
        raise SpeechRecognitionError('SenseVoice 전사가 시간 초과되었습니다. 영상을 줄이거나 전사 제한 시간을 늘리세요') from None
    except (RuntimeError, ValueError, OSError) as exc:
        raise SpeechRecognitionError(str(exc)) from exc
