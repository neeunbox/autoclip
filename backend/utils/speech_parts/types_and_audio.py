"""Shared ASR types, SRT formatting, FFmpeg audio decoding, and Whisper error classification."""
import logging
import os
import re
import subprocess
import traceback
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("backend.utils.speech_recognizer")

SIMPLIFIED_ZH_INITIAL_PROMPT = "以下是普通话简体中文字幕。"

# Bound in-memory 16kHz mono 16-bit PCM fallback (~2.2 hours = 256 MB int16) so
# multi-hour recordings cannot exhaust desktop RAM during PyAV->FFmpeg recovery.
_MAX_FFMPEG_PCM_BYTES = 256 * 1024 * 1024

_SRT_TIMESTAMP = re.compile(
    r"^\d{2}:\d{2}:\d{2}[,.]\d{3}\s+-->\s+\d{2}:\d{2}:\d{2}[,.]\d{3}"
)


def _sr():
    from backend.utils import speech_recognizer

    return speech_recognizer


class SpeechRecognitionMethod(str, Enum):
    """음성 인식 방법 열거형"""

    WHISPER_LOCAL = "whisper_local"
    OPENAI_API = "openai_api"
    AZURE_SPEECH = "azure_speech"
    GOOGLE_SPEECH = "google_speech"
    ALIYUN_SPEECH = "aliyun_speech"
    # 다른 서비스 확장을 위해 예약
    CUSTOM_API = "custom_api"


class LanguageCode(str, Enum):
    """지원하는 언어 코드"""

    # 중국어
    CHINESE_SIMPLIFIED = "zh"
    CHINESE_TRADITIONAL = "zh-TW"
    # 영어
    ENGLISH = "en"
    ENGLISH_US = "en-US"
    ENGLISH_UK = "en-GB"
    # 일본어
    JAPANESE = "ja"
    # 한국어
    KOREAN = "ko"
    # 프랑스어
    FRENCH = "fr"
    # 독일어
    GERMAN = "de"
    # 스페인어
    SPANISH = "es"
    # 러시아어
    RUSSIAN = "ru"
    # 아랍어
    ARABIC = "ar"
    # 페르시아어
    PERSIAN = "fa"
    # 포르투갈어
    PORTUGUESE = "pt"
    # 이탈리아어
    ITALIAN = "it"
    # 자동 감지
    AUTO = "auto"


@dataclass
class SpeechRecognitionConfig:
    """음성 인식 설정"""

    method: SpeechRecognitionMethod = SpeechRecognitionMethod.WHISPER_LOCAL
    language: LanguageCode = LanguageCode.AUTO
    model: str = "base"  # Whisper 모델 크기
    timeout: int = 0  # 초. 0: 로컬 Whisper는 오디오 길이에 따라 상한을 둡니다(local_whisper_budget_seconds). 다른 인식 경로는 추가 제한이 없습니다
    output_format: str = "srt"  # 출력 형식
    enable_timestamps: bool = True  # 타임스탬프 사용 여부
    enable_punctuation: bool = True  # 문장부호 사용 여부
    enable_speaker_diarization: bool = False  # 화자 분리 사용 여부
    enable_fallback: bool = True  # 폴백 메커니즘 사용 여부
    fallback_method: SpeechRecognitionMethod = SpeechRecognitionMethod.WHISPER_LOCAL  # 폴백 방법

    # API 설정
    openai_api_key: Optional[str] = None
    azure_speech_key: Optional[str] = None
    azure_speech_region: Optional[str] = None
    google_credentials_path: Optional[str] = None
    aliyun_access_key: Optional[str] = None
    aliyun_access_secret: Optional[str] = None
    custom_api_url: Optional[str] = None
    custom_api_key: Optional[str] = None

    def __post_init__(self):
        """설정 매개변수를 검증합니다"""
        if not isinstance(self.method, SpeechRecognitionMethod):
            try:
                self.method = SpeechRecognitionMethod(self.method)
            except ValueError:
                raise ValueError(f"지원하지 않는 음성 인식 방식: {self.method}")

        if not isinstance(self.language, LanguageCode):
            try:
                self.language = LanguageCode(self.language)
            except ValueError:
                raise ValueError(f"지원하지 않는 언어 코드: {self.language}")

        # 모델 검증(통합 동적 ASR 카탈로그에서 로드하며, large / turbo 별칭과 호환)
        from backend.core.asr_catalog import valid_whisper_model_names

        valid_models = valid_whisper_model_names()
        if self.model not in valid_models:
            raise ValueError(f"지원하지 않는 Whisper 모델: {self.model}")

        if self.timeout < 0:
            raise ValueError("타임아웃은 음수일 수 없습니다")

        valid_formats = ["srt", "vtt", "txt", "json"]
        if self.output_format not in valid_formats:
            raise ValueError(f"지원하지 않는 출력 형식: {self.output_format}")


class SpeechRecognitionError(Exception):
    """음성 인식 오류"""

    pass


def resolve_local_whisper_backend(device: Optional[str] = None) -> Tuple[str, str]:
    """(device, compute_type)를 반환합니다.

    기본값은 CPU + int8입니다. ``device="auto"``는 GPU가 감지되면 CUDA로 바뀌고, 여기에
    ``compute_type="int8"``이 겹치면 faster-whisper 1.2.1의 첫 ``encode`` /
    ``generate``가 RuntimeError를 던집니다. 데스크톱 설치본은 로컬 CUDA에 의존하지 않으므로 기본적으로 이 경로를 타지 않습니다.
    """
    if device is None:
        device = os.getenv("AUTOCLIP_WHISPER_DEVICE", "cpu")
    device = (device or "cpu").strip().lower()
    if device == "cuda":
        return "cuda", "float16"
    if device == "auto":
        return "auto", "default"
    return "cpu", "int8"


def vad_backend_failed(exc: BaseException) -> bool:
    """Silero VAD / onnxruntime이 전사 전에 실패했습니다. encode 경로의 RuntimeError는 포함하지 않습니다."""
    if type(exc).__name__ in {"Fail", "InvalidArgument", "NoSuchFile"}:
        return True
    blob = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    return "vad.py" in blob or "onnxruntime" in blob


def _should_decode_with_ffmpeg(exc: BaseException, video_path: Path) -> bool:
    """Detect PyAV container/codec/API failures that bundled ffmpeg can decode cleanly."""
    if not video_path.exists() or isinstance(exc, (MemoryError, PermissionError)):
        return False
    if vad_backend_failed(exc):
        return False
    if isinstance(exc, TypeError) and "metadata_errors" in str(exc):
        return True
    module = type(exc).__module__ or ""
    if module == "av" or module.startswith("av."):
        return True
    low = f"{type(exc).__name__} {exc}".lower()
    return any(
        tok in low
        for tok in (
            "invaliddataerror",
            "invalid data found",
            "could not open",
            "averror",
            "moov atom",
            "ebml",
            "end of file",
        )
    )


def _decode_audio_via_ffmpeg(video_path: Path, clock, cause: BaseException):
    """Decode video audio to 16kHz mono float32 PCM using bundled ffmpeg via a temp WAV file."""
    import wave

    from backend.core import project_cancellation
    from backend.core.optional_deps import safe_import_optional

    np = safe_import_optional("numpy", reason="speech_ffmpeg_pcm_decode")
    if np is None:
        raise RuntimeError("numpy unavailable for ffmpeg audio decode") from cause
    from backend.core.desktop_env_guard import (
        ffmpeg_asr_extract_args,
        short_ascii_workdir,
        stage_safe_media_input,
    )

    sr = _sr()
    max_pcm_bytes = sr._MAX_FFMPEG_PCM_BYTES
    left = clock.remaining()
    if left <= 0:
        clock.check()
    with short_ascii_workdir(prefix="wsp") as tmp_dir:
        safe_src = stage_safe_media_input(video_path, tmp_dir)
        wav_path = tmp_dir / "audio.wav"
        max_file_bytes = max_pcm_bytes + 4096
        try:
            decoded = project_cancellation.run(
                ffmpeg_asr_extract_args(
                    safe_src,
                    wav_path,
                    ffmpeg_bin=sr.get_ffmpeg_path(),
                    max_file_bytes=max_file_bytes,
                ),
                capture_output=True,
                timeout=left,
                check=False,
            )
        except subprocess.TimeoutExpired:
            sr._fail_whisper_clock(clock)
        if wav_path.is_file() and wav_path.stat().st_size >= max_pcm_bytes:
            raise SpeechRecognitionError(
                "영상의 오디오 트랙이 너무 길어 대체 디코더로 불러올 수 없습니다. 나누어 가져오거나 SRT 자막을 함께 첨부하세요."
            ) from cause
        if decoded.returncode or not wav_path.is_file() or wav_path.stat().st_size <= 44:
            raise SpeechRecognitionError(
                "Whisper가 영상의 오디오 트랙을 디코딩하지 못했습니다. 재생 가능한 음성이 있는지 확인하거나 SRT 자막을 가져오세요."
            ) from cause
        try:
            with wave.open(str(wav_path), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                nframes = wf.getnframes()
                if channels != 1 or sampwidth != 2:
                    raise SpeechRecognitionError(
                        "Whisper가 영상의 오디오 트랙을 디코딩하지 못했습니다. 재생 가능한 음성이 있는지 확인하거나 SRT 자막을 가져오세요."
                    ) from cause
                if nframes * channels * sampwidth >= max_pcm_bytes:
                    raise SpeechRecognitionError(
                        "영상의 오디오 트랙이 너무 길어 대체 디코더로 불러올 수 없습니다. 나누어 가져오거나 SRT 자막을 함께 첨부하세요."
                    ) from cause
                raw_pcm = wf.readframes(nframes)
        except (wave.Error, OSError, MemoryError) as wav_err:
            raise SpeechRecognitionError(
                "Whisper가 영상의 오디오 트랙을 디코딩하지 못했습니다. 재생 가능한 음성이 있는지 확인하거나 SRT 자막을 가져오세요."
            ) from wav_err
    if not raw_pcm:
        raise SpeechRecognitionError(
            "Whisper가 영상의 오디오 트랙을 디코딩하지 못했습니다. 재생 가능한 음성이 있는지 확인하거나 SRT 자막을 가져오세요."
        ) from cause
    try:
        return np.frombuffer(raw_pcm, np.int16).astype(np.float32) / 32768.0
    except MemoryError as mem_err:
        raise SpeechRecognitionError(
            "Whisper 전사 중 메모리가 부족합니다. 나누어 가져오거나 더 작은 모델로 바꿔 다시 시도하세요."
        ) from mem_err


def extract_audio_from_video(video_path: Path, output_dir: Path) -> Path:
    """영상 파일에서 16kHz 모노 WAV 오디오를 추출합니다."""
    sr = _sr()
    try:
        ffmpeg_bin = sr.get_ffmpeg_path()
        result = sr.subprocess.run(
            [ffmpeg_bin, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if result.returncode != 0:
            raise SpeechRecognitionError("ffmpeg를 사용할 수 없습니다. ffmpeg를 설치해 주세요")

        audio_filename = f"{video_path.stem}_audio.wav"
        audio_path = output_dir / audio_filename

        if audio_path.exists():
            logger.info(f"오디오 파일이 이미 있습니다: {audio_path}")
            return audio_path

        logger.info(f"영상에서 오디오를 추출하는 중: {video_path} -> {audio_path}")
        cmd = [
            ffmpeg_bin,
            "-i", str(video_path),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            "-y",
            str(audio_path),
        ]
        result = sr.subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=300)
        if result.returncode != 0:
            raise SpeechRecognitionError(f"오디오 추출 실패: {result.stderr}")
        if not audio_path.exists():
            raise SpeechRecognitionError("오디오 추출에 실패했습니다. 출력 파일이 없습니다")
        logger.info(f"오디오 추출 성공: {audio_path}")
        return audio_path
    except subprocess.TimeoutExpired:
        raise SpeechRecognitionError("오디오 추출 시간 초과")
    except SpeechRecognitionError:
        raise
    except Exception as e:
        raise SpeechRecognitionError(f"오디오 추출 실패: {e}")


def format_srt_timestamp(seconds: float) -> str:
    if seconds is None or seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000.0))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def segments_to_srt(segments: List[Dict[str, Any]]) -> str:
    lines = []
    for i, seg in enumerate(segments, start=1):
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        start = format_srt_timestamp(seg.get("start", 0.0))
        end = format_srt_timestamp(seg.get("end", 0.0))
        lines.append(f"{i}\n{start} --> {end}\n{text}\n")
    return "\n".join(lines) + "\n"


def srt_body_has_cue_text(raw: str) -> bool:
    """자막 본문이 최소 한 줄 있어야 합니다. 번호 줄과 타임라인 줄은 세지 않습니다."""
    for line in (raw or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.isdigit() or _SRT_TIMESTAMP.match(stripped):
            continue
        return True
    return False


def srt_has_cue_text(path: Path) -> bool:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return srt_body_has_cue_text(raw)


def describe_whisper_failure(exc: BaseException) -> str:
    """클라이언트에 전달할 한 줄 설명. 로컬 경로는 포함하지 않습니다."""
    low = f"{type(exc).__name__} {exc}".lower()
    if isinstance(exc, ImportError) or "dll load failed" in low or "winerror 126" in low:
        return (
            "Whisper 런타임 의존성을 불러오지 못했습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 제거한 뒤 Whisper를 다시 설치하고, "
            "AutoClip을 재시작하세요. Windows 사용자는 Microsoft Visual C++ 런타임도 확인해야 합니다."
        )
    if isinstance(exc, MemoryError) or any(token in low for token in ("out of memory", "bad_alloc", "cannot allocate memory")):
        return "Whisper 전사 중 메모리가 부족합니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 tiny 또는 base 모델로 바꾸고, 메모리를 차지하는 다른 프로그램을 닫은 뒤 다시 시도하세요."
    if isinstance(exc, PermissionError):
        return "Whisper가 영상, 모델 또는 자막 파일을 읽거나 쓸 수 없습니다. 파일 접근 권한을 확인하고 다른 프로그램이 파일을 사용 중이 아닌지 확인하세요."
    if any(token in low for token in ("connectionerror", "connecterror", "timeout", "certificate_verify_failed")):
        return "Whisper 모델 다운로드 연결에 실패했습니다. 네트워크를 확인하고 「설정 → 기본 모델 → 음성을 자막으로」에서 선택한 모델의 다운로드를 마친 뒤 다시 시도하세요."
    if any(token in low for token in ("model.bin", "tokenizer.json", "config.json", "localentrynotfounderror")):
        return "Whisper 모델 파일이 없거나 불완전합니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 선택한 모델을 삭제하고 다시 내려받은 뒤 시도하세요."
    if any(token in low for token in ("invaliddataerror", "invalid data found", "does not have any audio", "no audio stream")):
        return "Whisper가 영상의 오디오 트랙을 디코딩하지 못했습니다. 재생 가능한 오디오가 있는지 확인하거나 영상을 다시 가져오면서 SRT 자막을 첨부하세요."
    if type(exc).__name__ in {"Fail", "InvalidArgument", "NoSuchFile"} or "onnxruntime" in low:
        return (
            "로컬 음성 활동 감지가 실행되지 않아 자막 전사가 중단되었습니다. "
            "영상에 음성이 있는지 확인하세요. Whisper를 방금 설치했다면 「설정 → 기본 모델 → 음성을 자막으로」에서 다시 설치한 뒤 시도하세요."
        )
    if any(token in low for token in ("cuda", "cublas", "cudnn")):
        return (
            "로컬 Whisper가 GPU에서 전사하지 못했습니다. "
            "다시 시도하세요. 계속 실패하면 AUTOCLIP_WHISPER_DEVICE를 제거해 CPU로 실행한 뒤 시도하세요."
        )
    if "n_fft" in low or "no speech" in low or ("audio" in low and "empty" in low):
        return "이 영상에서 사용 가능한 음성을 인식하지 못했습니다. 영상에 또렷한 음성이 있는지 확인하거나 SRT 자막을 직접 가져오세요."
    return (
        "로컬 Whisper가 자막을 생성하지 못했습니다. "
        "「설정 → 기본 모델 → 음성을 자막으로」에서 모델이 다운로드되었는지 확인하고 영상에 재생 가능한 오디오 트랙이 있는지 확인하세요. "
        "계속 실패하면 피드백에 이번 오류와 개인정보를 가린 로그를 첨부하세요."
    )
