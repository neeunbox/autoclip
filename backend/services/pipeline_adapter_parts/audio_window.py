"""Source time-window extraction, audio silence probing, and SRT clamping helpers."""
from __future__ import annotations

import logging
import re as _re
import subprocess
from pathlib import Path

from backend.pipeline.failures import PipelineFailure

logger = logging.getLogger("backend.services.simple_pipeline_adapter")

_EMPTY_ASR_STREAK: dict[str, int] = {}


def _adapter():
    from backend.services import simple_pipeline_adapter as mod
    return mod


def _plan_source_window(project_id: str):
    """Absolute (start, end) seconds from plan.overrides.source_window, or None (T2)."""
    try:
        from backend.services.studio import store
        plan = (store.read(project_id) or {}).get('plan') or {}
        window = (plan.get('overrides') or {}).get('source_window')
        if not isinstance(window, dict):
            return None
        start = float(window.get('start', 0) or 0)
        end = float(window['end'])
        if end <= start or start < 0:
            return None
        return start, end
    except Exception:
        logger.debug('source_window lookup failed', exc_info=True)
        return None


def _cut_audio_window(video: Path, start: float, end: float, out_wav: Path) -> Path:
    """ffmpeg -ss/-t extract of [start, end) as 16 kHz mono PCM for ASR (T2)."""
    from backend.utils.ffmpeg_utils import get_ffmpeg_path

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.1, end - start)
    cmd = [
        get_ffmpeg_path(), '-nostdin', '-y',
        '-ss', f'{start:.3f}',
        '-t', f'{duration:.3f}',
        '-i', str(video),
        '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
        str(out_wav),
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore', stdin=subprocess.DEVNULL, timeout=600, check=False
    )
    if result.returncode != 0 or not out_wav.is_file():
        raise PipelineFailure('SUBTITLE', f'시간 구간별 오디오 추출 실패: {(result.stderr or "")[-400:]}', code='frame_extract_failed')
    return out_wav


def _probe_audio_mean_volume_db(video_path: Path) -> float | None:
    """Fast FFmpeg volumedetect probe to distinguish silent tracks from ASR empty outputs."""
    try:
        from backend.utils.ffmpeg_utils import get_ffmpeg_path

        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin or not video_path.is_file():
            return None
        proc = subprocess.run(
            [ffmpeg_bin, '-nostdin', '-hide_banner', '-t', '30', '-i', str(video_path), '-af', 'volumedetect', '-f', 'null', '-'],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=10,
            check=False,
        )
        match = _re.search(r'mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB', proc.stderr or '')
        return float(match.group(1)) if match else None
    except Exception:  # noqa: BLE001
        return None


def _transcription_empty_failure(video_path: Path) -> PipelineFailure:
    """Build a clear, actionable transcription_empty failure distinguishing silent tracks vs ASR miss."""
    adapter = _adapter()
    try:
        sig = f'{video_path.resolve()}::{video_path.stat().st_size}'
    except OSError:
        sig = str(video_path)
    streak = adapter._EMPTY_ASR_STREAK.get(sig, 0) + 1
    adapter._EMPTY_ASR_STREAK[sig] = streak
    mean_db = adapter._probe_audio_mean_volume_db(video_path)
    if mean_db is not None and mean_db < -55.0:
        msg = (
            '영상 오디오 트랙에 인식할 수 있는 음성이 거의 없습니다(무음 또는 화면만 있음). '
            '「음성 없음 / 게임 화면만? 전사 건너뛰기」를 선택해 화면 분석으로 전환하거나, SRT 자막을 직접 업로드할 수 있습니다.'
        )
    elif streak >= 2:
        msg = (
            '이 영상은 로컬 전사를 여러 번 연속 시도해도 글자가 인식되지 않았으니 반복해서 재시도하지 마세요. '
            '설정에서 「클라우드 전사」로 전환하거나, SRT 자막을 직접 업로드하거나, 「전사 건너뛰기(자막 없음)」를 선택해 화면 분석으로 전환하는 것을 권장합니다.'
        )
    else:
        msg = (
            '영상에 소리는 있지만 로컬 전사가 또렷한 음성을 인식하지 못했습니다(순수 음악, 사투리 또는 배경 소음이 클 수 있음). '
            '「클라우드 전사」로 전환해 다시 시도하거나, SRT 자막을 업로드하거나 「전사 건너뛰기」를 선택해 화면 분석으로 전환하는 것을 권장합니다.'
        )
    return PipelineFailure('SUBTITLE', msg, code='transcription_empty')


def _apply_source_window_to_srt(srt_path: Path, start: float, end: float, *, shift: float = 0.0, dest: Path | None = None) -> Path:
    """Keep cues overlapping [start, end] on the original timeline; optional shift from a cut (T2).

    Clip timestamps stay absolute on the original source. ``shift`` maps ASR times from a
    temp cut (relative to cut start) back onto the original timeline before filtering.
    """
    import pysrt
    subs = pysrt.open(str(srt_path))
    kept = pysrt.SubRipFile()
    for sub in subs:
        if shift:
            sub.shift(seconds=shift)
        cue_start = sub.start.ordinal / 1000.0
        cue_end = sub.end.ordinal / 1000.0
        if cue_end <= start or cue_start >= end:
            continue
        # Clamp to the window without shifting the rest of the timeline.
        if cue_start < start:
            sub.start.ordinal = round(start * 1000)
        if cue_end > end:
            sub.end.ordinal = round(end * 1000)
        if sub.end.ordinal <= sub.start.ordinal:
            continue
        sub.index = len(kept) + 1
        kept.append(sub)
    out = dest or srt_path
    kept.save(str(out), encoding='utf-8')
    return out
