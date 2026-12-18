"""Small, bounded, project-scoped still previews; never invoke a model or mutate a draft."""
from backend.core.failure_codes import UserFacingError
from functools import lru_cache
from pathlib import Path
import json
import math
import subprocess
import threading

from backend.services.studio import store, jobs, intelligence
from backend.services.studio.models import Draft
from backend.utils.ffmpeg_utils import get_ffmpeg_path, get_ffprobe_path

_slots = threading.BoundedSemaphore(2)


@lru_cache(maxsize=128)
def _frame(path: str, modified_ns: int, size: int, timestamp: float) -> bytes:
    # Stat fields invalidate cached frames if a source is replaced in place.
    if not _slots.acquire(timeout=10):
        raise UserFacingError('썸네일 생성이 바쁩니다. 잠시 후 다시 시도해 주세요')
    try:
        result = subprocess.run([
            get_ffmpeg_path(), '-v', 'error', '-nostdin', '-ss', str(timestamp),
            '-i', path, '-frames:v', '1', '-an', '-sn',
            '-vf', 'scale=640:640:force_original_aspect_ratio=decrease',
            '-threads', '1', '-f', 'image2pipe', '-vcodec', 'mjpeg', 'pipe:1',
        ], capture_output=True, check=True, timeout=15)
        if not result.stdout.startswith(b'\xff\xd8'):
            raise UserFacingError('썸네일을 생성할 수 없습니다. 편집기를 열어 원본 영상을 확인해 주세요')
        return result.stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise UserFacingError('썸네일을 생성할 수 없습니다. 편집기를 열어 원본 영상을 확인해 주세요') from None
    finally:
        _slots.release()


@lru_cache(maxsize=128)
def _duration(path: str, modified_ns: int, size: int) -> float:
    if not _slots.acquire(timeout=10):
        raise UserFacingError('썸네일 생성이 바쁩니다. 잠시 후 다시 시도해 주세요')
    try:
        result = subprocess.run([get_ffprobe_path(), '-v', 'error', '-show_entries',
                                 'format=duration', '-of', 'json', path],
                                capture_output=True, check=True, timeout=10)
        duration = float(json.loads(result.stdout)['format']['duration'])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError
        return duration
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        raise UserFacingError('영상 화면을 읽을 수 없습니다') from None
    finally:
        _slots.release()


def draft_frame(project_id: str, draft_id: str, revision: int, job_id: str | None = None) -> bytes:
    state = store.read(project_id)
    raw = next((d for d in state['drafts'] if d['id'] == draft_id), None)
    if raw is None:
        raise FileNotFoundError("초안을 찾을 수 없습니다")
    draft = Draft.model_validate(raw)
    if draft.revision != revision:
        raise store.ConflictError('초안 버전이 업데이트되었습니다. 썸네일을 새로 고쳐 주세요')
    if job_id:
        job = next((j for j in state['jobs'] if j['job_id'] == job_id and j['draft_id'] == draft_id
                    and j['revision'] == revision and j['status'] == 'completed'), None)
        if job is None:
            raise FileNotFoundError('현재 버전에는 이 내보낸 완성 영상이 없습니다')
        # Resolve the expected project-owned output, never a saved result.path.
        import re
        if not re.fullmatch(r'[a-f0-9]{32}', job_id):
            raise UserFacingError('올바르지 않은 내보내기 ID')
        video = store.directory(project_id) / 'output' / 'studio' / f'{job_id}.mp4'

    else:
        video = jobs.source(project_id)

    video = Path(video)
    stat = video.stat()
    if not stat.st_size:
        raise UserFacingError('영상 화면을 읽을 수 없습니다')
    duration = _duration(str(video.resolve()), stat.st_mtime_ns, stat.st_size)
    if job_id:
        timestamp = min(.6, duration / 2)
    else:
        intelligence.validate_scenes(draft.scenes, duration)
        scene = draft.scenes[0]
        # Sample inside the scene, avoiding transition flashes at the cut boundary.
        timestamp = scene.start + min(3, (scene.end - scene.start) * .2)
    return _frame(str(video.resolve()), stat.st_mtime_ns, stat.st_size, round(timestamp, 3))


def source_frame_at(project_id: str, at: float) -> bytes:
    """Return a cached JPEG still from the project's source video at timestamp `at` seconds."""
    if not math.isfinite(at) or at < 0:
        raise UserFacingError('올바르지 않은 프레임 추출 시간')
    video = Path(jobs.source(project_id))
    stat = video.stat()
    if not stat.st_size:
        raise UserFacingError('영상 화면을 읽을 수 없습니다')
    duration = _duration(str(video.resolve()), stat.st_mtime_ns, stat.st_size)
    clamped = min(max(0.0, float(at)), max(0.0, duration - 0.05))
    return _frame(str(video.resolve()), stat.st_mtime_ns, stat.st_size, round(clamped, 1))
