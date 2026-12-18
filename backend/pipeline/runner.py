"""Single-kernel in-process video pipeline runner with bounded FIFO queue, DB persistence, and bounded shutdown."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime
import inspect
import logging
import os
from pathlib import Path
import threading
from typing import Any, Callable, Dict, Optional
import uuid

from backend.core.database import session_scope
from backend.core.project_cancellation import ProjectDeleted, bind, checkpoint
from backend.models.project import Project, ProjectStatus
from backend.models.task import Task, TaskStatus, TaskType

logger = logging.getLogger(__name__)

MAX_PENDING_PIPELINES = 32

_active_pipeline_projects: set[str] = set()
_active_import_projects: set[str] = set()
_queued_projects: set[str] = set()
_active_pipeline_lock = threading.Lock()
_queue_cond = threading.Condition(_active_pipeline_lock)
_pending_jobs: deque[tuple[str, Callable[[], None]]] = deque()
_worker_thread: Optional[threading.Thread] = None
_worker_busy = False
_shutting_down = False


def _ensure_worker_locked() -> None:
    global _worker_thread
    if _worker_thread is None or not _worker_thread.is_alive():
        _worker_thread = threading.Thread(
            target=_worker_loop,
            name="autoclip-pipeline",
            daemon=True,
        )
        _worker_thread.start()


def _worker_loop() -> None:
    global _worker_busy
    while True:
        with _queue_cond:
            while not _pending_jobs and not _shutting_down:
                _queue_cond.wait()
            if _shutting_down or not _pending_jobs:
                return
            project_id, job = _pending_jobs.popleft()
            _queued_projects.discard(project_id)
            is_import = bool(getattr(job, "_is_import_job", False))
            if is_import:
                _active_import_projects.add(project_id)
            _worker_busy = True
        try:
            job()
        except Exception:
            logger.exception("백그라운드 파이프라인 작업 실행 예외: project=%s", project_id)
        finally:
            with _queue_cond:
                if is_import:
                    _active_import_projects.discard(project_id)
                _worker_busy = False
                _queue_cond.notify_all()


def reset_runner_for_tests() -> None:
    """Reset admission and shutdown flags for isolated unit tests."""
    global _shutting_down
    with _queue_cond:
        _pending_jobs.clear()
        _queued_projects.clear()
        _active_import_projects.clear()
        _shutting_down = False
        _queue_cond.notify_all()


def shutdown_pipeline_runner(timeout: float = 2.0) -> None:
    """Stop accepting new work, drain unstarted queue entries, and wait up to ``timeout``s for active checkpoint."""
    global _shutting_down
    deadline = threading.Event()
    del deadline
    with _queue_cond:
        _shutting_down = True
        # Leave unstarted persisted Task rows in PENDING so startup recovery can resume or settle them cleanly.
        _pending_jobs.clear()
        _queued_projects.clear()
        _queue_cond.notify_all()
        if _worker_busy and timeout > 0:
            _queue_cond.wait(timeout=timeout)


def process_video_pipeline(
    project_id: str,
    input_video_path: str,
    input_srt_path: Optional[str] = None,
    clips_only: bool = False,
    platform_min_sec: Optional[float] = None,
    platform_min_label: str = "",
    resume: bool = True,
    fresh: bool = False,
    *,
    task_id: Optional[str] = None,
    task_row_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute the shared content pipeline synchronously in the current worker thread."""
    run_task_id = task_id or str(uuid.uuid4())
    with _active_pipeline_lock:
        if project_id in _active_pipeline_projects:
            logger.warning(
                "프로젝트 %s에 이미 실행 중인 파이프라인이 있어 중복 작업 %s를 건너뜁니다", project_id, run_task_id
            )
            if task_row_id is not None:
                try:
                    with session_scope() as db:
                        row = db.query(Task).filter(Task.id == task_row_id).first()
                        if row and row.status in (
                            TaskStatus.PENDING,
                            TaskStatus.RUNNING,
                        ):
                            row.status = TaskStatus.CANCELLED
                            row.error_message = "이미 파이프라인이 실행 중이라 중복 작업을 건너뜀"
                            db.commit()
                except Exception:
                    logger.warning(
                        "중복 건너뜀 작업 상태 갱신 실패: task=%s",
                        task_row_id,
                        exc_info=True,
                    )
            return {
                "success": False,
                "skipped": True,
                "project_id": project_id,
                "task_id": run_task_id,
                "message": "이미 파이프라인이 실행 중이라 중복 작업을 건너뜀",
            }
        _active_pipeline_projects.add(project_id)

    resolved_row_id: Any = task_row_id
    try:
        with session_scope() as db:
            task = (
                db.query(Task).filter(Task.id == resolved_row_id).first()
                if resolved_row_id is not None
                else None
            )
            if task is None:
                task = Task(
                    name="영상 처리 파이프라인",
                    description=f"프로젝트 {project_id} 전체 영상 파이프라인 처리",
                    task_type=TaskType.VIDEO_PROCESSING,
                    project_id=project_id,
                    celery_task_id=run_task_id,
                    status=TaskStatus.RUNNING,
                    progress=0,
                    current_step="초기화",
                    total_steps=6,
                )
                db.add(task)
            else:
                task.celery_task_id = run_task_id
                task.status = TaskStatus.RUNNING
                task.started_at = datetime.utcnow()
                task.current_step = "초기화"
            db.commit()
            resolved_row_id = task.id

        from backend.services.simple_pipeline_adapter import (
            create_simple_pipeline_adapter,
        )

        pipeline_adapter = create_simple_pipeline_adapter(
            str(project_id), str(resolved_row_id)
        )

        with bind(project_id):
            call: Dict[str, Any] = {
                "clips_only": clips_only,
                "resume": resume,
                "fresh": fresh,
            }
            if platform_min_sec:
                call["platform_min_sec"] = platform_min_sec
                call["platform_min_label"] = platform_min_label
            try:
                params = inspect.signature(
                    pipeline_adapter.process_project_sync
                ).parameters
                filtered = (
                    call
                    if any(
                        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
                    )
                    else {k: v for k, v in call.items() if k in params}
                )
            except (TypeError, ValueError):
                filtered = {"clips_only": clips_only}
            result = asyncio.run(
                pipeline_adapter.process_project_sync(
                    input_video_path, input_srt_path, **filtered
                )
            )
            checkpoint(project_id)

        with session_scope() as db:
            task = db.query(Task).filter(Task.id == resolved_row_id).first()
            project = db.query(Project).filter(Project.id == project_id).first()
            if result.get("status") == "failed":
                error_msg = result.get("error") or result.get("message") or "처리 실패"
                if task:
                    task.status = TaskStatus.FAILED
                    task.error_message = error_msg
                    if result.get("stage"):
                        task.current_step = f"{result['stage']} 단계에서 실패"
                    task.result_data = result
                if project and not clips_only:
                    project.status = ProjectStatus.FAILED
                    project.updated_at = datetime.utcnow()
                db.commit()
                return {
                    "success": False,
                    "project_id": project_id,
                    "task_id": run_task_id,
                    "error": error_msg,
                    "result": result,
                }

            if task:
                task.status = TaskStatus.COMPLETED
                task.progress = 100
                task.current_step = "처리 완료"
                task.completed_at = datetime.utcnow()
                task.result_data = result
            if project and not clips_only:
                project.status = ProjectStatus.COMPLETED
                project.completed_at = datetime.utcnow()
                project.updated_at = datetime.utcnow()
            db.commit()
            return {
                "success": True,
                "project_id": project_id,
                "task_id": run_task_id,
                "result": result,
                "message": "영상 처리 파이프라인 완료",
            }

    except ProjectDeleted:
        logger.info("프로젝트가 삭제되어 파이프라인을 중지했습니다: %s", project_id)
        raise
    except Exception as exc:
        error_msg = f"영상 파이프라인 처리 실패: {exc}"
        logger.error(error_msg)
        try:
            with session_scope() as db:
                task = (
                    db.query(Task).filter(Task.id == resolved_row_id).first()
                    if resolved_row_id is not None
                    else db.query(Task)
                    .filter(Task.celery_task_id == run_task_id)
                    .first()
                )
                if task:
                    task.status = TaskStatus.FAILED
                    task.error_message = error_msg
                    project = db.query(Project).filter(Project.id == project_id).first()
                    if project and not clips_only:
                        project.status = ProjectStatus.FAILED
                        project.updated_at = datetime.utcnow()
                    db.commit()
        except Exception as db_error:
            logger.error("작업 상태 갱신 실패: %s", db_error)
        raise
    finally:
        with _active_pipeline_lock:
            _active_pipeline_projects.discard(project_id)


def submit_video_pipeline_task(
    project_id: str,
    input_video_path: str,
    input_srt_path: Optional[str] = None,
    *,
    from_import: bool = False,
    task_row_id: Optional[str] = None,
    mark_project_processing: bool = False,
    **kwargs: Any,
) -> Dict[str, Any]:
    """Persist and admit a full video pipeline run onto the bounded single-kernel FIFO queue."""
    run_task_id = str(uuid.uuid4())
    with _queue_cond:
        if _shutting_down:
            return {
                "success": False,
                "busy": True,
                "error": "서비스가 종료 중이니 잠시 후 다시 시도하세요",
                "reason_code": "queue_shutting_down",
                "project_id": project_id,
            }
        already_active = (
            project_id in _active_pipeline_projects
            or project_id in _queued_projects
            or (not from_import and project_id in _active_import_projects)
        )
        if already_active:
            return {
                "success": False,
                "skipped": True,
                "error": "프로젝트 파이프라인이 이미 실행 중이거나 대기 중임",
                "reason_code": "pipeline_already_active",
                "project_id": project_id,
            }
        if not from_import and len(_pending_jobs) >= MAX_PENDING_PIPELINES:
            return {
                "success": False,
                "busy": True,
                "error": "대기열이 가득 찼으니 잠시 후 다시 시도하세요",
                "reason_code": "queue_full",
                "project_id": project_id,
            }
        _queued_projects.add(project_id)

    persisted_id = task_row_id
    try:
        with session_scope() as db:
            row = (
                db.query(Task).filter(Task.id == persisted_id).first()
                if persisted_id is not None
                else None
            )
            cfg = {
                "single_kernel_kind": "video_pipeline",
                "input_video_path": input_video_path,
                "input_srt_path": input_srt_path,
                **{
                    k: v
                    for k, v in kwargs.items()
                    if isinstance(v, (str, int, float, bool, type(None)))
                },
            }
            if row is None:
                row = Task(
                    name="영상 처리 파이프라인",
                    description=f"프로젝트 {project_id} 전체 영상 파이프라인 처리",
                    task_type=TaskType.VIDEO_PROCESSING,
                    project_id=project_id,
                    celery_task_id=run_task_id,
                    status=TaskStatus.PENDING,
                    progress=0,
                    current_step="대기열에서 기다리는 중",
                    total_steps=6,
                    task_config=cfg,
                )
                db.add(row)
            else:
                row.celery_task_id = run_task_id
                row.status = TaskStatus.PENDING
                row.progress = 0
                row.error_message = None
                row.current_step = "대기열에서 기다리는 중"
                row.task_config = {**(row.task_config or {}), **cfg}
            if mark_project_processing:
                proj = db.query(Project).filter(Project.id == project_id).first()
                if proj is not None:
                    proj.status = ProjectStatus.PROCESSING
                    proj.updated_at = datetime.utcnow()
            db.commit()
            persisted_id = str(row.id)
    except Exception as exc:
        with _queue_cond:
            _queued_projects.discard(project_id)
        logger.error("파이프라인 작업 영속화 실패: %s", exc)
        return {
            "success": False,
            "error": str(exc),
            "reason_code": "task_persist_failed",
            "error_type": type(exc).__name__,
            "project_id": project_id,
        }

    def _run() -> None:
        process_video_pipeline(
            project_id=project_id,
            input_video_path=input_video_path,
            input_srt_path=input_srt_path,
            task_id=run_task_id,
            task_row_id=persisted_id,
            **kwargs,
        )

    with _queue_cond:
        if _shutting_down:
            _queued_projects.discard(project_id)
            return {
                "success": False,
                "busy": True,
                "error": "서비스가 종료 중이니 잠시 후 다시 시도하세요",
                "reason_code": "queue_shutting_down",
                "project_id": project_id,
            }
        _pending_jobs.append((project_id, _run))
        _ensure_worker_locked()
        _queue_cond.notify()

    return {
        "success": True,
        "task_id": persisted_id,
        "queue_task_id": persisted_id,
        "celery_task_id": run_task_id,
        "project_id": project_id,
        "message": "영상 처리 작업을 단일 대기열에 제출함",
    }


def submit_import_task(
    project_id: str,
    video_path: str,
    srt_file_path: Optional[str] = None,
    *,
    task_row_id: Optional[str] = None,
) -> str:
    """Persist and admit a local import task onto the bounded single-kernel FIFO queue."""
    from backend.pipeline.import_errors import process_import_task

    run_task_id = str(uuid.uuid4())
    with _queue_cond:
        if _shutting_down:
            raise RuntimeError("서비스가 종료 중이니 잠시 후 다시 시도하세요")
        if (
            project_id in _active_pipeline_projects
            or project_id in _active_import_projects
            or project_id in _queued_projects
        ):
            raise RuntimeError("프로젝트 작업이 이미 실행 중이거나 대기 중임")
        if len(_pending_jobs) >= MAX_PENDING_PIPELINES:
            raise RuntimeError("대기열이 가득 찼으니 잠시 후 다시 시도하세요")
        _queued_projects.add(project_id)

    persisted_id = task_row_id
    try:
        with session_scope() as db:
            row = (
                db.query(Task).filter(Task.id == persisted_id).first()
                if persisted_id is not None
                else None
            )
            cfg = {
                "single_kernel_kind": "import_task",
                "input_video_path": video_path,
                "input_srt_path": srt_file_path,
            }
            if row is None:
                row = Task(
                    name="로컬 영상 가져오기 처리",
                    description=f"프로젝트 {project_id} 가져오기 및 전처리",
                    task_type=TaskType.VIDEO_PROCESSING,
                    project_id=project_id,
                    celery_task_id=run_task_id,
                    status=TaskStatus.PENDING,
                    progress=0,
                    current_step="대기열에서 기다리는 중",
                    total_steps=3,
                    task_config=cfg,
                )
                db.add(row)
            else:
                row.celery_task_id = run_task_id
                row.status = TaskStatus.PENDING
                row.progress = 0
                row.error_message = None
                row.current_step = "대기열에서 기다리는 중"
                row.task_config = {**(row.task_config or {}), **cfg}
            db.commit()
            persisted_id = str(row.id)
    except Exception:
        with _queue_cond:
            _queued_projects.discard(project_id)
        raise

    def _run() -> None:
        try:
            with session_scope() as db:
                row = db.query(Task).filter(Task.id == persisted_id).first()
                if row:
                    row.status = TaskStatus.RUNNING
                    row.started_at = datetime.utcnow()
                    db.commit()
            process_import_task(
                project_id=project_id,
                video_path=video_path,
                srt_file_path=srt_file_path,
                task_id=run_task_id,
            )
            with session_scope() as db:
                row = db.query(Task).filter(Task.id == persisted_id).first()
                if row:
                    row.status = TaskStatus.COMPLETED
                    row.progress = 100
                    row.completed_at = datetime.utcnow()
                    db.commit()
        except Exception as exc:
            try:
                with session_scope() as db:
                    row = db.query(Task).filter(Task.id == persisted_id).first()
                    if row:
                        row.status = TaskStatus.FAILED
                        row.error_message = str(exc)[:2000]
                        db.commit()
            except Exception:
                logger.warning("가져오기 작업 실패 상태 갱신 중 예외", exc_info=True)
            raise

    setattr(_run, "_is_import_job", True)

    with _queue_cond:
        if _shutting_down:
            _queued_projects.discard(project_id)
            raise RuntimeError("서비스가 종료 중이니 잠시 후 다시 시도하세요")
        _pending_jobs.append((project_id, _run))
        _ensure_worker_locked()
        _queue_cond.notify()
    return persisted_id


def reconcile_startup_tasks() -> int:
    """Recover or settle persisted single-kernel legacy tasks interrupted by a process restart."""
    disable_resume = os.getenv("AUTOCLIP_DISABLE_AUTO_RESUME") == "1"
    to_requeue: list[tuple[str, str, str, str, Optional[str]]] = []
    settled = 0
    with session_scope() as db:
        open_rows = (
            db.query(Task)
            .filter(Task.status.in_([TaskStatus.PENDING, TaskStatus.RUNNING]))
            .order_by(Task.created_at.asc())
            .all()
        )
        for row in open_rows:
            cfg = row.task_config if isinstance(row.task_config, dict) else {}
            kind = cfg.get("single_kernel_kind")
            if kind not in ("video_pipeline", "import_task"):
                continue
            video_path = str(cfg.get("input_video_path") or "")
            srt_path = cfg.get("input_srt_path")
            project = db.query(Project).filter(Project.id == row.project_id).first()
            if project is None or not video_path or not Path(video_path).is_file():
                row.status = TaskStatus.FAILED
                row.error_message = "서비스 재시작 후 원본 영상을 쓸 수 없으니 다시 시도하세요"
                if project is not None and project.status == ProjectStatus.PROCESSING:
                    project.status = ProjectStatus.FAILED
                    project.updated_at = datetime.utcnow()
                settled += 1
                continue
            if disable_resume:
                row.status = TaskStatus.FAILED
                row.error_message = "서비스 재시작으로 작업이 멈췄으니 직접 다시 시도하세요"
                if project.status == ProjectStatus.PROCESSING:
                    project.status = ProjectStatus.FAILED
                    project.updated_at = datetime.utcnow()
                settled += 1
                continue
            to_requeue.append(
                (
                    str(kind),
                    str(row.id),
                    str(row.project_id),
                    video_path,
                    str(srt_path) if srt_path else None,
                )
            )
        db.commit()

    resumed = 0
    for kind, row_id, pid, vpath, spath in to_requeue:
        try:
            if kind == "import_task":
                submit_import_task(pid, vpath, spath, task_row_id=row_id)
            else:
                res = submit_video_pipeline_task(pid, vpath, spath, task_row_id=row_id)
                if not res.get("success"):
                    continue
            resumed += 1
        except Exception:
            logger.warning("재시작 후 남은 작업 재큐잉 실패: project=%s", pid, exc_info=True)
    return settled + resumed
