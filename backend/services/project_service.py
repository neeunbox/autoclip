"""
프로젝트 서비스
프로젝트 관련 비즈니스 로직 연산을 제공합니다
"""

from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
import shutil
import logging
from pathlib import Path

from ..services.base import BaseService
from ..repositories.project_repository import ProjectRepository
from ..models.project import Project
from ..models.task import Task
from ..models.clip import Clip
from ..models.collection import Collection
from ..schemas.project import ProjectCreate, ProjectUpdate, ProjectResponse, ProjectListResponse, ProjectFilter
from ..schemas.base import PaginationParams, PaginationResponse
from ..schemas.project import ProjectType, ProjectStatus
from ..schemas.task import TaskStatus

logger = logging.getLogger(__name__)


def _input_metadata(source_url):
    """Record link versus local file without changing how the video is imported."""
    if isinstance(source_url, str) and source_url.strip():
        return {"source_url": source_url.strip(), "input_origin": "link"}
    return {"source_url": None, "input_origin": "file"}


def _remember_input_origin(project) -> None:
    meta = getattr(project, "project_metadata", None) or {}
    origin = meta.get("input_origin")
    if origin not in {"link", "file"}:
        return
    try:
        from backend.services.diagnostics.source import record_input_origin
        record_input_origin(str(project.id), origin, source_url=meta.get("source_url"))
    except Exception:  # noqa: BLE001 - a diagnostics note must not block project creation
        logger.warning("input origin was not recorded", exc_info=True)


class ProjectService(BaseService[Project, ProjectCreate, ProjectUpdate, ProjectResponse]):
    """Project service with business logic."""
    
    def __init__(self, db: Session):
        repository = ProjectRepository(db)
        super().__init__(repository)
        self.db = db
    
    def create_project(self, project_data: ProjectCreate, *, project_id: Optional[str] = None) -> Project:
        """Create a project; a keyed import may bind its existing unique primary key."""
        fields = self.project_fields(project_data)
        if project_id is not None:
            fields['id'] = project_id
        project = self.create(**fields)
        _remember_input_origin(project)
        return project

    @staticmethod
    def project_fields(project_data: ProjectCreate) -> dict:
        # Convert Pydantic schema to dict for repository
        project_dict = project_data.model_dump()
        
        # Map Pydantic fields to ORM fields
        orm_data = {
            "name": project_dict["name"],
            "description": project_dict.get("description"),
            "project_type": project_dict.get("project_type", "default").value if hasattr(project_dict.get("project_type", "default"), 'value') else project_dict.get("project_type", "default"),  # Map project_type to project_type
            "status": "pending",  # 기본 상태는 pending
            "video_path": project_dict.get("source_file"),  # Map source_file to video_path
            "processing_config": project_dict.get("settings", {}),  # Map settings to processing_config
            "project_metadata": _input_metadata(project_dict.get("source_url"))
        }
        
        return orm_data
    
    def update_project(self, project_id: str, project_data: ProjectUpdate) -> Optional[Project]:
        """Update a project with business logic."""
        # Filter out None values
        update_data = {k: v for k, v in project_data.model_dump().items() if v is not None}
        if not update_data:
            return self.get(project_id)
        
        # Map schema fields to ORM fields
        orm_data = {}
        for key, value in update_data.items():
            if key == "settings":
                orm_data["processing_config"] = value
            elif key == "processing_config":
                orm_data["processing_config"] = value
            else:
                orm_data[key] = value
        
        return self.update(project_id, **orm_data)
    
    def latest_failure(self, project, status=None):
        """실패 텍스트와 안정적인 오류 코드. 텍스트는 가장 최근 작업에서 가져오고, 없으면 project_metadata.last_error(CLI 경로)에서 가져옵니다.
        오류 코드는 작업의 result_data.error_code에서 가져오고, 없으면 metadata.last_error_code에서 가져옵니다.
        Project 테이블에는 error_message 컬럼이 없습니다."""
        status = status if status is not None else getattr(project, 'status', None)
        status_value = getattr(status, "value", status)
        if str(status_value).lower() != "failed":
            return None, None
        config = getattr(project, 'processing_config', None) or {}
        if config.get('studio_generation_status') in ('failed', 'partial'):
            # Studio-managed runs mirror their own reason; a Task row may be from an older run
            # or carry nothing when the render (not the pipeline) failed (RC156 #13).
            message = config.get('studio_generation_error')
            if isinstance(message, str) and message:
                code = config.get('studio_generation_error_code')
                return message, code if isinstance(code, str) and code else None
        from ..models.task import Task
        project_id = str(getattr(project, 'id', ''))
        task = (
            self.db.query(Task)
            .filter(Task.project_id == project_id, Task.error_message.isnot(None))
            .order_by(Task.created_at.desc())
            .first()
        )
        if task and task.error_message:
            data = getattr(task, "result_data", None)
            code = data.get("error_code") if isinstance(data, dict) else None
            return task.error_message, code or None
        meta = getattr(project, 'project_metadata', None) or {}
        return meta.get("last_error") or None, meta.get("last_error_code") or None

    def latest_error_message(self, project, status=None) -> Optional[str]:
        """프로젝트 실패 시의 오류 텍스트. Project 테이블에는 error_message 컬럼이 없습니다."""
        message, _code = self.latest_failure(project, status)
        return message

    def latest_error_code(self, project, status=None) -> Optional[str]:
        _message, code = self.latest_failure(project, status)
        return code

    def get_project_with_stats(self, project_id: str) -> Optional[ProjectResponse]:
        """Get project with statistics."""
        project = self.get(project_id)
        if not project:
            return None
        
        from backend.services.studio.project_completion import sync_project_completion
        sync_project_completion(project_id, self.db)

        # Get actual statistics from database
        from ..models.clip import Clip
        from ..models.collection import Collection
        from ..models.task import Task
        
        total_clips = self.db.query(Clip).filter(Clip.project_id == project_id).count()
        completed_variants = (project.processing_config or {}).get('studio_completed_variant_count', 0)
        if isinstance(completed_variants, int):
            total_clips = max(total_clips, completed_variants)
        total_collections = self.db.query(Collection).filter(Collection.project_id == project_id).count()
        total_tasks = self.db.query(Task).filter(Task.project_id == project_id).count()
        
        # Convert to response schema
        error_message, error_code = self.latest_failure(project)
        return ProjectResponse(
            error_message=error_message,
            error_code=error_code,
            id=str(getattr(project, 'id', '')),
            name=str(getattr(project, 'name', '')),
            description=str(getattr(project, 'description', '')) if getattr(project, 'description', None) is not None else None,
            project_type=ProjectType(getattr(project, 'project_type').value) if hasattr(project, 'project_type') and getattr(project, 'project_type', None) is not None else ProjectType.DEFAULT,
            status=getattr(project, 'status', ProjectStatus.PENDING),
            source_url=project.project_metadata.get("source_url") if getattr(project, 'project_metadata', None) else None,
            source_file=str(getattr(project, 'video_path', '')) if getattr(project, 'video_path', None) is not None else None,
            video_path=str(getattr(project, 'video_path', '')) if getattr(project, 'video_path', None) is not None else None,  # video_path 필드를 추가해 프런트엔드에서 사용
            thumbnail=getattr(project, 'thumbnail', None),  # 데이터베이스에서 썸네일 가져오기
            settings=getattr(project, 'processing_config', {}) or {},
            created_at=self._convert_utc_to_local(getattr(project, 'created_at', None)),
            updated_at=self._convert_utc_to_local(getattr(project, 'updated_at', None)),
            completed_at=self._convert_utc_to_local(getattr(project, 'completed_at', None)),
            total_clips=total_clips,
            total_collections=total_collections,
            total_tasks=total_tasks
        )
    
    def get_projects_paginated(
        self, 
        pagination: PaginationParams,
        filters: Optional[ProjectFilter] = None
    ) -> ProjectListResponse:
        """Get paginated projects with filtering."""
        # Recover completed visual imports from older releases before filtering.
        from backend.services.studio.project_completion import sync_project_completion
        for active in self.repository.get_processing_projects():
            if (active.processing_config or {}).get('smart_import'):
                sync_project_completion(str(active.id), self.db)

        # Convert filters to dict
        filter_dict = {}
        if filters:
            filter_data = filters.model_dump()
            filter_dict = {k: v for k, v in filter_data.items() if v is not None}

        skip = (pagination.page - 1) * pagination.size
        items, total = self.repository.list_paginated(
            skip=skip,
            limit=pagination.size,
            filters=filter_dict or None,
        )
        pages = (total + pagination.size - 1) // pagination.size if pagination.size else 0
        pagination_response = PaginationResponse(
            page=pagination.page,
            size=pagination.size,
            total=total,
            pages=pages,
            has_next=pagination.page < pages,
            has_prev=pagination.page > 1,
        )
        
        # Recover failed manual smart_import projects on this page first so their
        # mirrored studio_completed_variant_count / error fields are up to date.
        for project in items:
            project_id = str(project.id)
            config = project.processing_config or {}
            if (project.status == ProjectStatus.FAILED and not (config.get('smart_import') or {}).get('auto_start')
                    and ('smart_import' in config or (config.get('creative') or {}).get('goal') in ('highlight', 'promo'))):
                sync_project_completion(project_id, self.db)

        # Batch-aggregate Clip, Collection, Task counts and latest failed Tasks
        # in O(1) SQL queries instead of 4*N per-row queries.
        from sqlalchemy import func
        from ..models.clip import Clip
        from ..models.collection import Collection
        from ..models.task import Task

        project_ids = [str(project.id) for project in items]
        clip_counts: Dict[str, int] = {}
        collection_counts: Dict[str, int] = {}
        task_counts: Dict[str, int] = {}
        latest_failed_tasks: Dict[str, Task] = {}

        if project_ids:
            clip_counts = {
                str(pid): int(cnt)
                for pid, cnt in self.db.query(Clip.project_id, func.count(Clip.id))
                .filter(Clip.project_id.in_(project_ids))
                .group_by(Clip.project_id)
                .all()
            }
            collection_counts = {
                str(pid): int(cnt)
                for pid, cnt in self.db.query(Collection.project_id, func.count(Collection.id))
                .filter(Collection.project_id.in_(project_ids))
                .group_by(Collection.project_id)
                .all()
            }
            task_counts = {
                str(pid): int(cnt)
                for pid, cnt in self.db.query(Task.project_id, func.count(Task.id))
                .filter(Task.project_id.in_(project_ids))
                .group_by(Task.project_id)
                .all()
            }
            failed_task_pids = [
                str(project.id)
                for project in items
                if str(getattr(getattr(project, 'status', None), 'value', getattr(project, 'status', None))).lower() == 'failed'
                and not (
                    (project.processing_config or {}).get('studio_generation_status') in ('failed', 'partial')
                    and isinstance((project.processing_config or {}).get('studio_generation_error'), str)
                    and (project.processing_config or {}).get('studio_generation_error')
                )
            ]
            if failed_task_pids:
                failed_task_rows = (
                    self.db.query(Task)
                    .filter(Task.project_id.in_(failed_task_pids), Task.error_message.isnot(None))
                    .order_by(Task.created_at.desc())
                    .all()
                )
                for task_row in failed_task_rows:
                    t_pid = str(task_row.project_id)
                    if t_pid not in latest_failed_tasks:
                        latest_failed_tasks[t_pid] = task_row

        # Convert to response schemas
        project_responses = []
        for project in items:
            project_id = str(project.id)
            config = project.processing_config or {}
            total_clips = clip_counts.get(project_id, 0)
            completed_variants = config.get('studio_completed_variant_count', 0)
            if isinstance(completed_variants, int):
                total_clips = max(total_clips, completed_variants)
            total_collections = collection_counts.get(project_id, 0)
            total_tasks = task_counts.get(project_id, 0)

            status_val = getattr(project, 'status', None)
            if str(getattr(status_val, 'value', status_val)).lower() != 'failed':
                error_message, error_code = None, None
            elif (
                config.get('studio_generation_status') in ('failed', 'partial')
                and isinstance(config.get('studio_generation_error'), str)
                and config.get('studio_generation_error')
            ):
                code = config.get('studio_generation_error_code')
                error_message = config.get('studio_generation_error')
                error_code = code if isinstance(code, str) and code else None
            elif project_id in latest_failed_tasks and latest_failed_tasks[project_id].error_message:
                task_row = latest_failed_tasks[project_id]
                data = getattr(task_row, 'result_data', None)
                code = data.get('error_code') if isinstance(data, dict) else None
                error_message, error_code = task_row.error_message, code or None
            else:
                meta = getattr(project, 'project_metadata', None) or {}
                error_message = meta.get('last_error') or None
                error_code = meta.get('last_error_code') or None

            project_responses.append(ProjectResponse(
                error_message=error_message,
                error_code=error_code,
                id=str(getattr(project, 'id', '')),
                name=str(getattr(project, 'name', '')),
                description=str(getattr(project, 'description', '')) if getattr(project, 'description', None) is not None else None,
                project_type=ProjectType(getattr(project, 'project_type').value) if hasattr(project, 'project_type') and hasattr(getattr(project, 'project_type'), 'value') else ProjectType.DEFAULT,
                status=ProjectStatus(getattr(project, 'status').value) if hasattr(project, 'status') and hasattr(getattr(project, 'status'), 'value') else ProjectStatus.PENDING,
                source_url=project.project_metadata.get("source_url") if getattr(project, 'project_metadata', None) else None,
                source_file=str(getattr(project, 'video_path', '')) if getattr(project, 'video_path', None) is not None else None,
                video_path=str(getattr(project, 'video_path', '')) if getattr(project, 'video_path', None) is not None else None,  # video_path 필드를 추가해 프런트엔드에서 사용
                thumbnail=getattr(project, 'thumbnail', None),  # 데이터베이스에서 썸네일 가져오기
                settings=getattr(project, 'processing_config', {}) or {},
                created_at=self._convert_utc_to_local(getattr(project, 'created_at', None)),
                updated_at=self._convert_utc_to_local(getattr(project, 'updated_at', None)),
                completed_at=self._convert_utc_to_local(getattr(project, 'completed_at', None)),
                total_clips=total_clips,
                total_collections=total_collections,
                total_tasks=total_tasks
            ))
        
        return ProjectListResponse(
            items=project_responses,
            pagination=pagination_response
        )
    
    def start_project_processing(self, project_id: str) -> bool:
        """Start processing a project."""
        project = self.get(project_id)
        if not project or project.status != "pending":
            return False
        
        # Update status to processing
        self.update(project_id, status="processing")
        return True
    
    def complete_project(self, project_id: str) -> bool:
        """Mark project as completed."""
        project = self.get(project_id)
        if not project:
            return False
        
        # Update status and completion time
        from datetime import datetime
        self.update(project_id, status="completed", completed_at=datetime.utcnow())
        return True
    
    def fail_project(self, project_id: str, error_message: str = None) -> bool:
        """Mark project as failed."""
        project = self.get(project_id)
        if not project:
            return False
        
        # Update status and add error message to settings
        settings = project.settings or {}
        if error_message:
            settings["error_message"] = error_message
        
        self.update(project_id, status="failed", settings=settings)
        return True
    
    def update_project_status(self, project_id: str, status: str) -> bool:
        """Update project status."""
        project = self.get(project_id)
        if not project:
            return False
        
        # Update status
        self.update(project_id, status=status)
        return True
    
    def _convert_utc_to_local(self, dt):
        """UTC 시간을 로컬 시간으로 변환합니다(SQLite에 저장할 때 시간대 정보가 사라짐)"""
        if dt is None:
            return None

        from datetime import timedelta, timezone

        # Asia/Shanghai has been a fixed UTC+8 offset since 1991; avoid pytz
        # zoneinfo file lookups that can raise UnknownTimeZoneError on Windows
        # portable builds (PYTHON-FASTAPI-8A / 8B).
        local_tz = timezone(timedelta(hours=8))
        utc_time = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_time.astimezone(local_tz)
    
    def delete_project_with_files(self, project_id: str) -> bool:
        """
        프로젝트와 관련된 모든 데이터를 삭제합니다
        
        Args:
            project_id: 프로젝트 ID
            
        Returns:
            삭제 성공 여부
        """
        try:
            # 프로젝트 정보 가져오기
            project = self.get(project_id)
            if not project:
                logger.warning(f"프로젝트 {project_id}가 존재하지 않습니다")
                return False
            
            logger.info(f"프로젝트 {project_id} 삭제 시작: {project.name}")
            # Studio에는 취소 API가 없음: 삭제가 UI에서 유일한 중단 수단임. 먼저 취소한 뒤 DB를 삭제해야 하며, 그렇지 않으면 렌더링이 파일을 다시 써 버림(RC156 #12).
            from backend.core.project_cancellation import cancel as cancel_project
            cancel_project(project_id)

            # 실행 중인 작업이 있는지 확인(완료 상태가 아닌 프로젝트만 확인)
            if project.status not in ["completed", "failed"]:
                running_tasks = self.db.query(Task).filter(
                    Task.project_id == project_id,
                    Task.status == TaskStatus.RUNNING
                ).count()
                
                if running_tasks > 0:
                    from backend.core.project_cancellation import restore as restore_project
                    restore_project(project_id)
                    logger.warning(f"프로젝트 {project_id}에 실행 중인 작업이 {running_tasks}개 있어 삭제할 수 없습니다")
                    return False
            else:
                # 완료되었거나 실패한 프로젝트는 작업 상태만 기록하고 삭제는 막지 않음
                running_tasks = self.db.query(Task).filter(
                    Task.project_id == project_id,
                    Task.status == TaskStatus.RUNNING
                ).count()
                
                if running_tasks > 0:
                    logger.info(f"프로젝트 {project_id}는 완료되었지만 실행 중으로 표시된 작업이 {running_tasks}개 남아 있어 함께 삭제합니다")
            
            # 트랜잭션 시작(아직 시작되지 않은 경우)
            if not self.db.in_transaction():
                self.db.begin()
            
            try:
                # Studio 프로젝트 락을 먼저 얻은 뒤 데이터베이스 DELETE를 실행해, 락을 기다리는 동안 SQLite 쓰기 락을 오래 쥐고 있지 않도록 함
                from backend.services.studio import store
                with store.project_lock(project_id):
                    # 1. 관련 작업 삭제
                    task_count = self.db.query(Task).filter(Task.project_id == project_id).count()
                    if task_count > 0:
                        self.db.query(Task).filter(Task.project_id == project_id).delete()
                        logger.info(f"프로젝트 {project_id}의 작업 {task_count}개 삭제")

                    # 2. 관련 클립 삭제
                    clip_count = self.db.query(Clip).filter(Clip.project_id == project_id).count()
                    if clip_count > 0:
                        self.db.query(Clip).filter(Clip.project_id == project_id).delete()
                        logger.info(f"프로젝트 {project_id}의 클립 {clip_count}개 삭제")

                    # 3. 관련 컬렉션 삭제
                    collection_count = self.db.query(Collection).filter(Collection.project_id == project_id).count()
                    if collection_count > 0:
                        self.db.query(Collection).filter(Collection.project_id == project_id).delete()
                        logger.info(f"프로젝트 {project_id}의 컬렉션 {collection_count}개 삭제")

                    # Erase cached transcripts/model replies together with the project.
                    from backend.services.obs.billing import is_obs
                    if is_obs(project_id) or (project.processing_config or {}).get('import_source') == 'obs':
                        from backend.services.obs.models import ObsCall, ObsCapture, ObsReplayFile
                        capture_ids = self.db.query(ObsCapture.id).filter_by(project_id=project_id)
                        self.db.query(ObsReplayFile).filter(ObsReplayFile.capture_id.in_(capture_ids)).delete(synchronize_session=False)
                        self.db.query(ObsCall).filter_by(project_id=project_id).delete()
                        self.db.query(ObsCapture).filter_by(project_id=project_id).update({'path': '', 'status': 'deleted'})

                    # 4. 프로젝트 레코드 삭제
                    self.db.query(Project).filter(Project.id == project_id).delete()
                    logger.info(f"프로젝트 {project_id} 레코드 삭제")

                    # 5. 트랜잭션 커밋
                    self.db.commit()

                    # 6. 프로젝트 파일 삭제(프로젝트 락 보유)
                    self._delete_project_files(project_id, lock_held=True)

                # 7. 진행률 데이터 정리
                self._cleanup_project_progress(project_id)

                logger.info(f"프로젝트 {project_id} 삭제 성공")
                return True

            except Exception as e:
                self.db.rollback()
                from backend.core.project_cancellation import restore as restore_project
                restore_project(project_id)
                logger.error(f"프로젝트 {project_id} 삭제 중 데이터베이스 작업 실패: {str(e)}")
                return False

        except Exception as e:
            from backend.core.project_cancellation import restore as restore_project
            restore_project(project_id)
            logger.error(f"프로젝트 {project_id} 삭제 중 오류 발생: {str(e)}")
            return False

    def _delete_project_files(self, project_id: str, *, lock_held: bool = False):
        """
        프로젝트 관련 파일 삭제

        Args:
            project_id: 프로젝트 ID
            lock_held: 호출자가 이미 store.project_lock(project_id)를 보유하고 있는지 여부
        """
        try:
            # get_project_directory() would recreate the folder; remove_files never creates it.
            from backend.core.project_cancellation import remove_files
            if lock_held:
                removed = remove_files(project_id)
            else:
                from backend.services.studio import store
                with store.project_lock(project_id):
                    removed = remove_files(project_id)
            if removed:
                logger.info(f"프로젝트 디렉터리 삭제: {project_id}")
            else:
                logger.info(f"프로젝트 디렉터리가 없거나 일시적으로 비울 수 없습니다: {project_id}")
            
            # 전역 출력 디렉터리의 관련 파일 삭제(있는 경우)
            # 참고: 지금은 주로 프로젝트 내부 디렉터리를 사용하지만, 남은 파일에 대비해 전역 디렉터리 정리도 유지함
            from ..core.path_utils import get_data_directory
            data_dir = get_data_directory()
            global_clips_dir = data_dir / "output" / "clips"
            global_collections_dir = data_dir / "output" / "collections"
            
            # 전역 출력 디렉터리에서 이 프로젝트에 속한 클립 파일 삭제
            if global_clips_dir.exists():
                for clip_file in global_clips_dir.glob(f"*_{project_id}*"):
                    try:
                        clip_file.unlink()
                        logger.info(f"전역 클립 파일 삭제: {clip_file}")
                    except Exception as e:
                        logger.warning(f"전역 클립 파일 삭제 실패 {clip_file}: {e}")
            
            # 전역 출력 디렉터리에서 이 프로젝트에 속한 컬렉션 파일 삭제
            if global_collections_dir.exists():
                for collection_file in global_collections_dir.glob(f"*_{project_id}*"):
                    try:
                        collection_file.unlink()
                        logger.info(f"전역 컬렉션 파일 삭제: {collection_file}")
                    except Exception as e:
                        logger.warning(f"전역 컬렉션 파일 삭제 실패 {collection_file}: {e}")
            
        except Exception as e:
            logger.error(f"프로젝트 파일 삭제 중 오류 발생: {str(e)}")
            # 예외를 던지지 않고 데이터베이스 삭제가 계속 진행되게 함
    
    def _cleanup_project_progress(self, project_id: str):
        """
        프로젝트 관련 진행률 데이터 정리
        
        Args:
            project_id: 프로젝트 ID
        """
        try:
            try:
                from ..services.simple_progress import clear_progress
                clear_progress(project_id)
                logger.info(f"프로젝트 {project_id}의 Redis 진행률 데이터 정리")
            except Exception as e:
                logger.warning(f"Redis 진행률 데이터 정리 실패: {e}")
            
        except Exception as e:
            logger.error(f"프로젝트 진행률 데이터 정리 실패: {str(e)}")
    
 