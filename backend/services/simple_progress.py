"""
간소화된 진행률 서비스 - 고정 단계 + 고정 가중치
"단순하고 안정적으로 만든다"는 방안을 기반으로 함
"""

import math
import time
import json
import logging
from typing import List, Tuple, Optional, Dict, Any
import sqlite3
import threading
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# 고정 단계 정의 - 프로젝트 실제 상황에 맞게 조정
STAGES: List[Tuple[str, int]] = [
    ("INGEST", 10),        # 다운로드/준비 완료
    ("SUBTITLE", 15),      # 자막/정렬
    ("ANALYZE", 20),       # 의미 분석/개요
    ("HIGHLIGHT", 25),     # 클립 위치 지정/점수 매기기
    ("EXPORT", 20),        # 내보내기/패키징
    ("DONE", 10),          # 검증/보관
]

# 단계별 가중치 매핑
WEIGHTS = {name: w for name, w in STAGES}
# 단계 순서
ORDER = [name for name, _ in STAGES]

# Within a stage that has no measured sub-percent (a long model call), ease toward
# 90% of the band. The ceiling stays under the band end and under 95, so the bar
# cannot sit on a fake 99. Completion is the only path to 100.
EASE_TAU_SEC = 90.0
EASE_FRACTION = 0.9
EASE_CAP = 95

# project_id -> (stage, baseline percent, monotonic time the baseline started)
_ease_anchor: Dict[str, Tuple[str, int, float]] = {}
# True once this run has a measured sub-percent. Heartbeats must not walk past it.
_measured: Dict[str, bool] = {}

class ProgressStore:
    def save(self, project_id: str, stage: str, percent: int, message: str, ts: int):
        raise NotImplementedError

    def get(self, project_id: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    def delete(self, project_id: str):
        raise NotImplementedError

    def get_many(self, project_ids: List[str]) -> List[Dict[str, Any]]:
        return [s for pid in project_ids if (s := self.get(pid))]


class SqliteProgressStore(ProgressStore):
    def __init__(self, db_path: str):
        from backend.core.sqlite_pragma import open_sqlite

        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn = open_sqlite(self.db_path, check_same_thread=False, synchronous="NORMAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS progress_snapshots (
                project_id TEXT PRIMARY KEY,
                stage TEXT,
                percent INTEGER,
                message TEXT,
                ts INTEGER
            )
            """
        )
        self._conn.commit()

    def save(self, project_id: str, stage: str, percent: int, message: str, ts: int):
        with self._lock:
            self._conn.execute(
                "REPLACE INTO progress_snapshots (project_id, stage, percent, message, ts) VALUES (?, ?, ?, ?, ?)",
                (project_id, stage, int(percent), message, int(ts))
            )
            self._conn.commit()

    def get(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT stage, percent, message, ts FROM progress_snapshots WHERE project_id = ?",
                (project_id,)
            )
            row = cur.fetchone()
        if not row:
            return None
        stage, percent, message, ts = row
        return {
            "project_id": project_id,
            "stage": stage or "",
            "percent": int(percent or 0),
            "message": message or "",
            "ts": int(ts or 0)
        }

    def delete(self, project_id: str):
        with self._lock:
            self._conn.execute("DELETE FROM progress_snapshots WHERE project_id = ?", (project_id,))
            self._conn.commit()

    def get_many(self, project_ids: List[str]) -> List[Dict[str, Any]]:
        if not project_ids:
            return []
        placeholders = ",".join(["?"] * len(project_ids))
        with self._lock:
            cur = self._conn.execute(
                f"SELECT project_id, stage, percent, message, ts FROM progress_snapshots WHERE project_id IN ({placeholders})",
                project_ids
            )
            rows = cur.fetchall()
        results = []
        for pid, stage, percent, message, ts in rows:
            results.append({
                "project_id": pid,
                "stage": stage or "",
                "percent": int(percent or 0),
                "message": message or "",
                "ts": int(ts or 0)
            })
        return results


# 통합 단일 코어 SQLite 진행률 저장소(Desktop과 Web/Docker가 공용)
store: Optional[ProgressStore]
try:
    try:
        from backend.core.desktop_config import get_desktop_paths
        db_file = os.path.join(str(get_desktop_paths().data_dir), "progress.db")
    except Exception:
        db_file = str((Path(__file__).parent.parent.parent / "data" / "progress.db").resolve())
    os.makedirs(os.path.dirname(db_file), exist_ok=True)
    store = SqliteProgressStore(db_file)
    logger.info("SQLite 진행률 저장소 사용: %s", db_file)
except Exception as e2:
    logger.error("진행률 저장소 초기화 실패: %s", e2)
    store = None


def compute_percent(stage: str, subpercent: Optional[float] = None) -> int:
    """
    단계에 해당하는 백분율 계산
    
    Args:
        stage: 현재 단계 이름
        subpercent: 하위 진행률 백분율 (0-100), 선택 사항
        
    Returns:
        전체 진행률 백분율 (0-100)
    """
    # 이전 단계 가중치 누적
    done = 0
    for s in ORDER:
        if s == stage:
            break
        done += WEIGHTS[s]
    
    # 현재 단계
    cur = WEIGHTS.get(stage, 0)
    
    if subpercent is None:
        # 단계가 바뀔 때는 현재 단계의 시작 지점까지 표시
        return min(100, done + cur) if stage == "DONE" else min(99, done)
    else:
        # 하위 진행률이 있으면 가중치에 따라 선형 환산
        subpercent = max(0, min(100, subpercent))
        return min(99, done + int(cur * subpercent / 100))


def stage_band(stage: str) -> Tuple[int, int]:
    """Display band for one stage. DONE is 100; every other stage stays under 100."""
    if stage == "DONE":
        return 100, 100
    start = compute_percent(stage)
    end = compute_percent(stage, 100)
    return start, end


def ease_percent(stage: str, base: int, elapsed_sec: float) -> int:
    """Move `base` toward the stage ceiling. Monotonic, and never 100."""
    if stage == "DONE":
        return 100
    if stage not in WEIGHTS:
        return max(0, min(99, int(base)))
    start, end = stage_band(stage)
    if end <= start:
        return max(0, min(99, int(base)))
    ceiling = start + int((end - start) * EASE_FRACTION)
    if ceiling >= end:
        ceiling = end - 1
    ceiling = min(EASE_CAP, max(start, ceiling))
    floor = max(start, min(99, int(base)))
    if floor >= ceiling:
        return min(99, floor)
    moved = (ceiling - floor) * (1.0 - math.exp(-max(0.0, elapsed_sec) / EASE_TAU_SEC))
    return min(ceiling, floor + int(moved))


def _rebase_ease(project_id: str, stage: str, percent: int) -> None:
    _ease_anchor[project_id] = (stage, int(percent), time.time())


def _mirror_studio(project_id: str, stage: str, percent: int, message: str, *, approximate: bool) -> None:
    """Copy the project-scale percent into Studio. Progress display never fails the pipeline."""
    try:
        from backend.services.simple_pipeline_adapter import mirror_studio_progress
        mirror_studio_progress(project_id, stage, percent, message, approximate=approximate)
    except Exception:  # noqa: BLE001
        logger.debug("studio progress mirror skipped", exc_info=True)


# 프로세스 내 리스너(CLI / MCP가 진행률을 실시간으로 출력하는 데 사용; API 프로세스는 사용하지 않음)
_listeners: List[Any] = []


def add_progress_listener(fn) -> None:
    """프로세스 내 진행률 콜백을 등록합니다: fn(payload: dict). payload에는 project_id / stage / percent / message / ts가 들어 있습니다."""
    if fn not in _listeners:
        _listeners.append(fn)


def remove_progress_listener(fn) -> None:
    try:
        _listeners.remove(fn)
    except ValueError:
        pass


def emit_progress(project_id: str, stage: str, message: str = "", subpercent: Optional[float] = None):
    """
    진행률 이벤트 전송
    
    Args:
        project_id: 프로젝트 ID
        stage: 현재 단계
        message: 진행률 메시지
        subpercent: 하위 진행률 백분율, 선택 사항
    """
    percent = compute_percent(stage, subpercent)
    measured = subpercent is not None or stage == "DONE"
    _measured[project_id] = measured
    _rebase_ease(project_id, stage, percent)
    payload = {
        "project_id": project_id,
        "stage": stage,
        "percent": percent,
        "message": message,
        "ts": int(time.time())
    }

    for fn in list(_listeners):
        try:
            fn(payload)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"진행률 리스너 예외: {e}")

    if not store:
        logger.warning("진행률 저장소가 초기화되지 않아 진행률 전송을 건너뜁니다")
    else:
        try:
            store.save(project_id, stage, percent, message, payload["ts"])
            logger.info(f"진행률 이벤트 전송됨: {project_id} - {stage} ({percent}%) - {message}")
        except Exception as e:
            logger.error(f"진행률 이벤트 전송 실패: {e}")
    _mirror_studio(project_id, stage, percent, message, approximate=not measured)


def note_activity(project_id: str, message: str) -> None:
    """Refresh an existing snapshot while a model stream is still producing.

    A measured sub-percent stays put. Without one, the percent eases forward
    inside the stage band and never jumps backward. No snapshot means this
    call is outside the pipeline and nothing is created.
    """
    if not project_id or not message or not store:
        return
    try:
        current = store.get(project_id)
    except Exception:  # noqa: BLE001 - progress must not fail the model call
        return
    if not current:
        return
    existing = current.get("message") or ""
    if any(word in existing for word in ("失败", "错误", "실패", "오류")):
        return
    stage = current.get("stage") or ""
    percent = int(current.get("percent") or 0)
    shown = percent
    # A measured sub-percent (download, transcription) stays put. A long model
    # call eases toward the band ceiling and never moves backward.
    if stage and stage != "DONE" and not _measured.get(project_id):
        now = time.time()
        anchor = _ease_anchor.get(project_id)
        if not anchor or anchor[0] != stage:
            anchor = (stage, percent, now)
            _ease_anchor[project_id] = anchor
        eased = ease_percent(stage, anchor[1], now - anchor[2])
        shown = max(percent, eased)
    payload = {
        "project_id": project_id,
        "stage": stage,
        "percent": shown,
        "message": message,
        "ts": int(time.time()),
    }
    for fn in list(_listeners):
        try:
            fn(payload)
        except Exception:  # noqa: BLE001
            logger.debug("진행률 리스너 예외", exc_info=True)
    try:
        store.save(project_id, payload["stage"], shown, message, payload["ts"])
    except Exception:  # noqa: BLE001
        logger.debug("진행률 갱신 실패", exc_info=True)
    _mirror_studio(project_id, stage, shown, message, approximate=not _measured.get(project_id, False))


def get_progress_snapshot(project_id: str) -> Optional[Dict[str, Any]]:
    """
    프로젝트 진행률 스냅샷 가져오기
    
    Args:
        project_id: 프로젝트 ID
        
    Returns:
        진행률 스냅샷 데이터. 없으면 None을 반환
    """
    if not store:
        return None
        
    try:
        return store.get(project_id)
    except Exception as e:
        logger.error(f"진행률 스냅샷 가져오기 실패: {e}")
        return None


def get_multiple_progress_snapshots(project_ids: List[str]) -> List[Dict[str, Any]]:
    """
    여러 프로젝트의 진행률 스냅샷 일괄 가져오기
    
    Args:
        project_ids: 프로젝트 ID 목록
        
    Returns:
        진행률 스냅샷 목록
    """
    if not store:
        return []
    try:
        return store.get_many(project_ids)
    except Exception as e:
        logger.error(f"진행률 스냅샷 일괄 가져오기 실패: {e}")
        return []


def clear_progress(project_id: str):
    """
    프로젝트 진행률 데이터 지우기
    
    Args:
        project_id: 프로젝트 ID
    """
    _ease_anchor.pop(project_id, None)
    _measured.pop(project_id, None)
    if not store:
        return
    try:
        store.delete(project_id)
        logger.info(f"프로젝트 진행률 데이터 삭제됨: {project_id}")
    except Exception as e:
        logger.error(f"진행률 데이터 삭제 실패: {e}")


# 단계 이름 매핑(표시용)
STAGE_NAMES = {
    "INGEST": "미디어 준비",
    "SUBTITLE": "자막 처리", 
    "ANALYZE": "콘텐츠 분석",
    "HIGHLIGHT": "구간 찾기",
    "EXPORT": "동영상 내보내기",
    "DONE": "처리 완료"
}

