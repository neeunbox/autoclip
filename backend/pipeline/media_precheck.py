"""Source checks that run before any model call (RC156 Win QA #10, #11).

The subtitle route needs two things the source either has or does not:
- at least one minimum-length clip of material (`profile_for(...).min_clip_sec`, 10 s for short sources);
- an audio track to transcribe, unless the user attached an SRT.

Both are known as soon as ffprobe can read the file, so a source that cannot
satisfy them fails here with a stable code and a translated sentence instead of
spending screening / clip-finding calls and then failing with timeline_empty or
a Whisper traceback. Both codes describe the user's input, not a bug, so they
are never sent to Sentry (see sentry_setup.UNREPORTED_STUDIO_ERROR_CODES).
"""
from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Optional

from backend.pipeline.failures import PipelineFailure
from backend.pipeline.quality import SHORT_MIN_CLIP_SEC, profile_for

logger = logging.getLogger(__name__)

SOURCE_TOO_SHORT = "source_too_short"
SOURCE_NO_AUDIO = "source_no_audio"
SOURCE_INPUT_CODES = frozenset({SOURCE_TOO_SHORT, SOURCE_NO_AUDIO})

# Every source shorter than the minimum is in the "short" tier, whose minimum is this value
# (test_media_precheck keeps the sentence and quality.profile_for in step).
SUBTITLE_MIN_SOURCE_SEC = SHORT_MIN_CLIP_SEC
# These sentences are i18n keys in all eight frontend locales: keep them fixed (no interpolation).
TOO_SHORT_MESSAGE = "영상이 너무 짧습니다. 10초 미만이라 자막으로 완결된 클립을 만들 수 없습니다. 10초 이상인 영상을 사용해 주세요."
NO_AUDIO_MESSAGE = (
    "이 영상에는 소리가 없어 자막을 만들 수 없습니다. SRT 자막을 첨부해 다시 가져오세요. 화면으로 편집하려면 ‘설정 → 서비스 제공자 및 모델’에서 이미지를 볼 수 있는 모델로 바꾸세요."
)
NO_AUDIO_AFTER_SCREENING_MESSAGE = (
    "이 영상에는 소리가 없어 자막을 만들 수 없고, 화면 판단에서도 화면 기준으로 편집할 내용을 찾지 못했습니다. SRT 자막을 첨부해 다시 가져오세요."
)
# The visual route ran on a silent source and found nothing usable (RC156 Win QA #19): say why,
# instead of the bare validation sentence 「没有找到可用镜头」(사용 가능한 샷을 찾지 못함).
NO_AUDIO_VISUAL_MESSAGE = (
    "이 영상에는 소리가 없어 자막을 만들 수 없고, 화면 분석에서도 쓸 만한 구간을 찾지 못했습니다. SRT 자막을 첨부해 다시 가져오면 자막 기준으로 제작할 수 있습니다."
)


def probe(video) -> dict:
    """One ffprobe call: {'duration': float | None, 'audio': bool | None}.

    None means "could not tell" (missing ffprobe, unreadable file, no streams); callers
    must not block on an unknown, only on a definite answer.
    """
    unknown = {"duration": None, "audio": None}
    try:
        from backend.utils.ffmpeg_utils import get_ffprobe_path
        result = subprocess.run(
            [get_ffprobe_path(), "-v", "error", "-show_entries", "stream=codec_type:format=duration",
             "-of", "json", str(video)],
            capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=30,
        )
        if result.returncode != 0:
            return unknown
        data = json.loads(result.stdout or "{}")
    except Exception as error:  # noqa: BLE001 - a precheck must never break the run it guards
        logger.debug("media precheck ffprobe unavailable: %s", type(error).__name__)
        return unknown
    if not isinstance(data, dict):
        return unknown
    streams = [row for row in data.get("streams") or [] if isinstance(row, dict)]
    try:
        duration = float((data.get("format") or {}).get("duration"))
    except (TypeError, ValueError, AttributeError):
        duration = None
    audio = any(row.get("codec_type") == "audio" for row in streams) if streams else None
    return {"duration": duration if duration and duration > 0 else None, "audio": audio}


def has_audio(video) -> Optional[bool]:
    return probe(video)["audio"]


def subtitle_minimum_seconds(duration: float) -> float:
    return float(profile_for(duration).min_clip_sec)


def too_short(duration: Optional[float]) -> bool:
    return duration is not None and 0 < duration < subtitle_minimum_seconds(duration)


def too_short_failure(stage: str = "INGEST") -> PipelineFailure:
    return PipelineFailure(stage, TOO_SHORT_MESSAGE, code=SOURCE_TOO_SHORT)


def no_audio_failure(stage: str = "INGEST", *, after_screening: bool = False,
                     after_visual: bool = False) -> PipelineFailure:
    message = (NO_AUDIO_VISUAL_MESSAGE if after_visual
               else NO_AUDIO_AFTER_SCREENING_MESSAGE if after_screening else NO_AUDIO_MESSAGE)
    return PipelineFailure(stage, message, code=SOURCE_NO_AUDIO)


def silent_visual_failure(video, srt_available: bool) -> Optional[PipelineFailure]:
    """The no-audio failure for a visual route that found nothing usable, or None.

    Only a definite "no audio track" without an attached SRT qualifies; an unknown probe keeps
    the original error.
    """
    if srt_available or has_audio(Path(video)) is not False:
        return None
    return no_audio_failure("ANALYZE", after_visual=True)


def is_no_audio_text(text: str) -> bool:
    return (text or "").startswith(("这个视频没有声音", "이 영상에는 소리가 없"))


# ---------------------------------------------------------------- duration (#345) ---
SOURCE_UNREADABLE = "source_unreadable"


def unreadable_message() -> str:
    """Catalog sentence: a missing file and a damaged file share this code."""
    from backend.core.failure_codes import sentence
    return sentence(SOURCE_UNREADABLE)


# i18n key in all eight frontend locales: keep it fixed (no interpolation).
UNREADABLE_MESSAGE = unreadable_message()
TOO_SHORT_1S_MESSAGE = "동영상이 너무 짧습니다: 1초 미만이라 만들 수 없습니다. 더 긴 동영상을 사용하세요."


def sanitize_tool_output(text: str, video=None, limit: int = 600) -> str:
    """Tail of ffprobe/ffmpeg stderr with the source path and user home redacted."""
    import os
    import re
    out = text or ""
    if video is not None:
        for candidate in {str(video), str(Path(video).name), str(Path(video).parent)}:
            if candidate and candidate not in (".", ""):
                out = out.replace(candidate, "<source>")
    home = os.path.expanduser("~")
    if home and home not in ("~", "/"):
        out = out.replace(home, "~")
    out = re.sub(r"(?:[A-Za-z]:)?[\\/](?:[^\s'\"\\/:]+[\\/])+[^\s'\"\\/:]*", "<path>", out)
    return out.strip()[-limit:]


def ffmpeg_decode_duration(video) -> tuple[Optional[float], str]:
    """Fallback: decode the file with ffmpeg and read the last ``time=``."""
    import re
    try:
        from backend.utils.ffmpeg_utils import get_ffmpeg_path
        result = subprocess.run(
            [get_ffmpeg_path(), "-hide_banner", "-nostdin", "-i", str(video), "-map", "0:v:0?", "-map", "0:a:0?",
             "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=180,
        )
    except Exception as error:  # noqa: BLE001
        return None, f"ffmpeg fallback unavailable: {type(error).__name__}"
    stderr = result.stderr or ""
    times = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    if times:
        h, m, s = times[-1]
        value = int(h) * 3600 + int(m) * 60 + float(s)
        if value > 0:
            return round(value, 2), stderr
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    if match:
        h, m, s = match.groups()
        value = int(h) * 3600 + int(m) * 60 + float(s)
        if value > 0:
            return round(value, 2), stderr
    return None, stderr


class SourceUnreadable(PipelineFailure):
    def __init__(self, detail: str, stage: str = "INGEST"):
        super().__init__(stage, UNREADABLE_MESSAGE, code=SOURCE_UNREADABLE)
        self.probe_detail = detail
