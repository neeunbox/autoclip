"""
프로젝트 API 라우트
"""

import logging
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.services.project_service import ProjectService, ProjectBusyError
from backend.schemas.project import (
    ProjectCreate, ProjectUpdate, ProjectResponse, ProjectListResponse, ProjectFilter,
    ProjectType, ProjectStatus
)
from backend.schemas.base import PaginationParams
from pathlib import Path

logger = logging.getLogger(__name__)
router = APIRouter()


def get_project_service(db: Session = Depends(get_db)) -> ProjectService:
    """Dependency to get project service."""
    return ProjectService(db)


async def _transcription_gate(video_path, srt_path) -> None:
    from backend.api.v1 import transcription_gate
    await transcription_gate.for_paths(video_path, srt_path)  # off the event loop


async def _stage_for_gate(video_file: UploadFile, *, srt_file: Optional[UploadFile] = None):
    """Run the import gate; returns the staged upload path when the file had to be probed, else None."""
    subtitle_bytes = await srt_file.read() if srt_file is not None else None
    if srt_file is not None:
        await srt_file.seek(0)  # The accepted upload is persisted later from these same bytes.
    return await stage_for_gate(video_file, b'', Path(video_file.filename or '').suffix.lower() or '.mp4',
                                subtitle_bytes=subtitle_bytes, route='content')


from .studio import ALLOWED_VIDEO_EXTENSIONS, stage_upload, _stage_for_gate as stage_for_gate  # noqa: E402


def is_supported_video_name(filename: str | None) -> bool:
    """Accept the same containers the Studio intake already supports."""
    return Path(filename or '').suffix.lower() in ALLOWED_VIDEO_EXTENSIONS


@router.post("/upload", response_model=ProjectResponse)
async def upload_files(
    video_file: UploadFile = File(...),
    srt_file: Optional[UploadFile] = File(None),
    project_name: str = Form(...),
    video_category: Optional[str] = Form(None),
    project_service: ProjectService = Depends(get_project_service)
):
    """Upload video file and optional subtitle file to create a new project. If no subtitle is provided, Whisper will automatically generate one."""
    try:
        # 영상 파일 형식 검증
        if not is_supported_video_name(video_file.filename):
            raise HTTPException(status_code=400, detail="Invalid video file format")
        
        # 자막 파일 형식 검증(제공된 경우)
        if srt_file and not srt_file.filename.lower().endswith('.srt'):
            raise HTTPException(status_code=400, detail="Invalid subtitle file format")
        
        # 프로젝트 데이터 생성
        subtitle_info = srt_file.filename if srt_file else "Whisper 자동 생성"
        project_data = ProjectCreate(
            name=project_name,
            description=f"Video: {video_file.filename}, Subtitle: {subtitle_info}",
            project_type=ProjectType.KNOWLEDGE,  # 기본 유형
            status=ProjectStatus.PENDING,
            source_url=None,
            source_file=video_file.filename,
            settings={
                "video_category": video_category or "knowledge",
                "video_file": video_file.filename,
                "srt_file": subtitle_info
            }
        )
        
        # 1.5.7: local Whisper selected but missing/installing and no subtitle -> refuse before creating a project.
        staged = await _stage_for_gate(video_file, srt_file=srt_file)

        # 프로젝트 생성 + 디스크 저장. 임시 저장 성공부터 move 종료까지 같은 try 안에서 처리하며, 어느 단계에서든 실패하면 임시 파일을 삭제한다( ).
        try:
            project = project_service.create_project(project_data)

            # 프로젝트 디렉터리에 파일 저장
            project_id = str(project.id)
            from ...core.path_utils import get_project_raw_directory
            raw_dir = get_project_raw_directory(project_id)

            # 영상 파일 저장
            video_path = raw_dir / "input.mp4"
            import shutil
            shutil.move(str(staged), str(video_path))
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
        
        # 프로젝트의 영상 경로 업데이트
        project.video_path = str(video_path)
        project_service.db.commit()
        
        # 썸네일 즉시 생성(동기 처리)
        try:
            from ...utils.thumbnail_generator import generate_project_thumbnail
            logger.info(f"프로젝트 {project_id}의 썸네일 생성 시작...")
            thumbnail_data = generate_project_thumbnail(project_id, video_path)
            if thumbnail_data:
                project.thumbnail = thumbnail_data
                project_service.db.commit()
                logger.info(f"프로젝트 {project_id} 썸네일 생성 및 저장 성공")
            else:
                logger.warning(f"프로젝트 {project_id} 썸네일 생성 실패")
        except Exception as e:
            logger.error(f"프로젝트 썸네일 생성 중 오류 발생: {e}")
            # 썸네일 생성에 실패해도 주 흐름에는 영향이 없으며, 비동기 작업에서 재시도한다
        
        # 자막 파일 처리(사용자가 제공한 경우)
        srt_path = None
        if srt_file:
            # 사용자가 자막 파일을 제공함
            srt_path = raw_dir / "input.srt"
            with open(srt_path, "wb") as f:
                content = await srt_file.read()
                f.write(content)
            logger.info(f"사용자가 제공한 자막 파일 저장됨: {srt_path}")
        
        # 단일 코어 비동기 가져오기 작업 시작
        try:
            from backend.pipeline.runner import submit_import_task
            from ...models.task import Task, TaskStatus

            existing_task = project_service.db.query(Task).filter(
                Task.project_id == project_id,
                Task.status == TaskStatus.RUNNING,
                Task.name.like('%가져오기%')
            ).first()

            if existing_task:
                logger.warning(f"프로젝트 {project_id}에 이미 실행 중인 처리 작업이 있어 중복 시작을 건너뜀")
            else:
                queued_task_id = submit_import_task(
                    project_id=project_id,
                    video_path=str(video_path),
                    srt_file_path=str(srt_path) if srt_path else None,
                )
                logger.info(f"프로젝트 {project_id} 비동기 처리 작업 시작됨, 작업 ID: {queued_task_id}")
            
        except Exception as e:
            logger.error(f"프로젝트 {project_id} 비동기 처리 시작 실패: {str(e)}")
            # 비동기 작업 시작에 실패하더라도 프로젝트 생성 성공으로 응답한다
            # 사용자는 재시도 버튼으로 처리를 다시 시작할 수 있다
        
        # 프로젝트 응답 반환
        response_data = {
            "id": str(project.id),
            "name": str(project.name),
            "description": str(project.description) if project.description else None,
            "project_type": ProjectType(project.project_type.value),
            "status": ProjectStatus(project.status.value),
            "source_url": project.project_metadata.get("source_url") if project.project_metadata else None,
            "source_file": str(project.video_path) if project.video_path else None,
            "video_path": str(video_path),  # video_path 필드 추가
            "settings": {
                "video_category": video_category or "knowledge",
                "video_file": video_file.filename,
                "srt_file": subtitle_info
            },  # 직렬화 가능한 데이터만 포함
            "created_at": project.created_at,
            "updated_at": project.updated_at,
            "completed_at": project.completed_at,
            "total_clips": 0,
            "total_collections": 0,
            "total_tasks": 0
        }
        
        # 썸네일은 비동기 작업에서 생성된다
        response_data["thumbnail"] = None
        
        return ProjectResponse(**response_data)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("업로드한 파일로 프로젝트 생성 실패")
        raise HTTPException(status_code=500, detail="프로젝트 생성에 실패했습니다. 잠시 후 다시 시도해 주세요")


@router.post("/", response_model=ProjectResponse)
async def create_project(
    project_data: ProjectCreate,
    project_service: ProjectService = Depends(get_project_service)
):
    """Create a new project."""
    try:
        project = project_service.create_project(project_data)
        # Convert to response (simplified for now)
        return ProjectResponse(
            id=str(project.id),  # Use actual project ID
            name=str(project.name),
            description=str(project.description) if project.description else None,
            project_type=ProjectType(project.project_type.value),
            status=ProjectStatus(project.status.value),
            source_url=project.project_metadata.get("source_url") if project.project_metadata else None,
            source_file=str(project.video_path) if project.video_path else None,
            settings=project.processing_config or {},
            created_at=project.created_at,
            updated_at=project.updated_at,
            completed_at=project.completed_at,
            total_clips=0,
            total_collections=0,
            total_tasks=0
        )
    except Exception as e:
        logger.exception("프로젝트 생성 실패")
        raise HTTPException(status_code=500, detail="프로젝트 생성에 실패했습니다. 잠시 후 다시 시도해 주세요")


@router.get("/", response_model=ProjectListResponse)
def get_projects(
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Page size"),
    status: Optional[str] = Query(None, description="Filter by status"),
    project_type: Optional[str] = Query(None, description="Filter by project type"),
    search: Optional[str] = Query(None, description="Search in name and description"),
    project_service: ProjectService = Depends(get_project_service)
):
    """Get paginated projects with optional filtering."""
    try:
        pagination = PaginationParams(page=page, size=size)
        
        filters = None
        if status or project_type or search:
            # 문자열을 열거형 값으로 변환
            status_enum = None
            if status:
                try:
                    status_enum = ProjectStatus(status)
                except ValueError:
                    raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
            
            project_type_enum = None
            if project_type:
                try:
                    project_type_enum = ProjectType(project_type)
                except ValueError:
                    raise HTTPException(status_code=400, detail=f"Invalid project_type: {project_type}")
            
            filters = ProjectFilter(
                status=status_enum,
                project_type=project_type_enum,
                search=search
            )
        
        return project_service.get_projects_paginated(pagination, filters)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("프로젝트 목록 조회 실패")
        raise HTTPException(status_code=500, detail="프로젝트 목록을 가져오지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    include_clips: bool = Query(False, description="클립 데이터 포함 여부"),
    include_collections: bool = Query(False, description="모음 데이터 포함 여부"),
    project_service: ProjectService = Depends(get_project_service)
):
    """Get a project by ID."""
    try:
        project = project_service.get_project_with_stats(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # clips와 collections 데이터를 포함해야 하면 로드한다
        clips_data = None
        collections_data = None
        
        if include_clips or include_collections:
            from ...models.clip import Clip
            from ...models.collection import Collection

            # 이번 요청의 세션을 재사용한다. 제너레이터만 따로 가져오면 finally가 사라져 연결이 반환되지 않는다(#175).
            db = project_service.db

            if include_clips:
                clips = db.query(Clip).filter(Clip.project_id == project_id).all()
                clips_data = [clip.to_dict() if hasattr(clip, 'to_dict') else clip.__dict__ for clip in clips]
            
            if include_collections:
                collections = db.query(Collection).filter(Collection.project_id == project_id).all()
                collections_data = [collection.to_dict() if hasattr(collection, 'to_dict') else collection.__dict__ for collection in collections]
        
        # clips와 collections를 포함한 응답 데이터 생성
        response_data = project.model_dump() if hasattr(project, 'model_dump') else project.__dict__
        if clips_data is not None:
            response_data['clips'] = clips_data
        if collections_data is not None:
            response_data['collections'] = collections_data
        
        # 업데이트된 응답 반환
        return ProjectResponse(**response_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("프로젝트 상세 조회 실패: %s", project_id)
        raise HTTPException(status_code=500, detail="프로젝트 상세 정보를 가져오지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.put("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    project_data: ProjectUpdate,
    project_service: ProjectService = Depends(get_project_service)
):
    """Update a project."""
    try:
        project = project_service.update_project(project_id, project_data)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        updated = project_service.get_project_with_stats(project_id)
        if not updated:
            raise HTTPException(status_code=404, detail="Project not found")
        return updated
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("프로젝트 업데이트 실패: %s", project_id)
        raise HTTPException(status_code=500, detail="프로젝트 업데이트에 실패했습니다. 잠시 후 다시 시도해 주세요")


@router.delete("/{project_id}")
def delete_project(
    project_id: str,
    project_service: ProjectService = Depends(get_project_service)
):
    """Delete a project and all its related files."""
    try:
        if project_service.get(project_id) is None:
            raise HTTPException(status_code=404, detail="Project not found")
        success = project_service.delete_project_with_files(project_id)
        if not success:
            raise HTTPException(status_code=500, detail="프로젝트 삭제에 실패했습니다. 잠시 후 다시 시도해 주세요")
        return {"message": "Project and all related files deleted successfully"}
    except HTTPException:
        raise
    except ProjectBusyError:
        raise HTTPException(status_code=409, detail="작업 중이라 삭제할 수 없습니다. 작업이 끝난 뒤 다시 시도해 주세요")
    except Exception as e:
        logger.exception("프로젝트 삭제 실패: %s", project_id)
        raise HTTPException(status_code=500, detail="프로젝트 삭제에 실패했습니다. 잠시 후 다시 시도해 주세요")


@router.post("/{project_id}/process")
async def start_processing(
    project_id: str,
    project_service: ProjectService = Depends(get_project_service),
):
    """Start processing a project using Celery task queue."""
    try:
        # 프로젝트 정보 조회
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # 프로젝트 상태 확인
        if project.status.value not in ["pending", "failed"]:
            raise HTTPException(status_code=400, detail="Project is not in pending or failed status")
        
        # 영상 및 SRT 파일 경로 조회
        video_path = project.video_path
        srt_path = None
        
        # processing_config에서 SRT 파일 경로 조회
        if project.processing_config and "subtitle_path" in project.processing_config:
            srt_path = project.processing_config["subtitle_path"]
        
        # 영상 파일 존재 여부 검증
        if not video_path or not Path(video_path).exists():
            raise HTTPException(status_code=400, detail=f"Video file not found: {video_path}")
        
        # SRT 파일 경로가 없으면 자동으로 찾아본다
        if not srt_path:
            video_dir = Path(video_path).parent
            srt_file = video_dir / "input.srt"
            if srt_file.exists():
                srt_path = str(srt_file)
            else:
                # SRT 파일은 선택 사항이며, 찾지 못하면 None으로 설정한다
                srt_path = None
        elif not Path(srt_path).exists():
            # 지정한 SRT 파일이 없으면 자동으로 찾아본다
            video_dir = Path(video_path).parent
            srt_file = video_dir / "input.srt"
            if srt_file.exists():
                srt_path = str(srt_file)
            else:
                srt_path = None

        await _transcription_gate(video_path, srt_path)

        from backend.pipeline.runner import submit_video_pipeline_task

        dispatched = submit_video_pipeline_task(
            project_id=project_id,
            input_video_path=str(video_path),
            input_srt_path=str(srt_path) if srt_path else None,
            mark_project_processing=True,
        )
        if not dispatched.get("success"):
            code = 409 if dispatched.get("skipped") else 429 if dispatched.get("busy") else 500
            raise HTTPException(status_code=code, detail=dispatched.get("error") or "큐 제출 실패")

        return {
            "message": "Processing started successfully",
            "project_id": project_id,
            "task_id": dispatched["task_id"],
            "celery_task_id": dispatched["celery_task_id"],
            "status": "processing",
        }
        
    except HTTPException:
        raise
    except Exception:
        logger.exception("프로젝트 처리 시작 실패: %s", project_id)
        raise HTTPException(status_code=500, detail="처리를 시작하지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.post("/{project_id}/retry")
async def retry_processing(
    project_id: str,
    project_service: ProjectService = Depends(get_project_service),
):
    """Retry processing a project from the beginning."""
    try:
        # 프로젝트 정보 조회
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # 프로젝트 상태 확인 - 실패, 완료, 처리 중, 대기 중 상태에서 재시도 허용
        if project.status.value not in ["failed", "completed", "processing", "pending"]:
            raise HTTPException(status_code=400, detail="Project is not in failed, completed, processing, or pending status")
        from backend.api.v1 import transcription_gate
        await transcription_gate.for_project(project_id)  # gate before touching project status, off the loop

        # 파일 경로를 가져와 작업 재제출
        from ...core.path_utils import get_project_raw_directory
        raw_dir = get_project_raw_directory(project_id)
        video_path = raw_dir / "input.mp4"  # 표준 input.mp4 파일명 사용
        srt_path = raw_dir / "input.srt"    # 표준 input.srt 파일명 사용
        
        # 영상 파일이 있는지 확인하고, 없으면 다시 다운로드를 시도한다
        if not video_path.exists():
            logger.warning(f"영상 파일이 존재하지 않음: {video_path}, 다시 다운로드 시도")
            
            # 프로젝트 메타데이터에 원본 URL이 있는지 확인
            if hasattr(project, 'project_metadata') and project.project_metadata:
                source_url = project.project_metadata.get('source_url')
                if source_url:
                    logger.info(f"원본 URL 발견: {source_url}, 다시 다운로드 시작")
                    
                    # URL 유형에 따라 다운로드 방식 선택
                    if 'bilibili.com' in source_url:
                        # Bilibili 영상 다시 다운로드
                        from .bilibili import process_download_task, BilibiliDownloadRequest, BilibiliDownloadTask, download_tasks
                        import uuid
                        
                        # 다운로드 요청 생성
                        download_request = BilibiliDownloadRequest(
                            url=source_url,
                            project_name=project.name,
                            video_category=project.project_metadata.get('category', 'general')
                        )
                        
                        # 새 작업 ID 생성
                        download_task_id = str(uuid.uuid4())
                        
                        # 작업 기록 생성
                        task = BilibiliDownloadTask(
                            id=download_task_id,
                            url=source_url,
                            project_name=project.name,
                            video_category=project.project_metadata.get('category', 'general'),
                            status="pending",
                            progress=0.0,
                            project_id=project_id,
                            created_at=str(uuid.uuid1().time),
                            updated_at=str(uuid.uuid1().time)
                        )
                        
                        # 작업 저장
                        download_tasks[download_task_id] = task
                        
                        # 다운로드 작업 비동기 시작
                        from .async_task_manager import task_manager
                        await task_manager.create_safe_task(
                            f"bilibili_redownload_{download_task_id}",
                            process_download_task,
                            download_task_id,
                            download_request,
                            project_id
                        )
                        
                        return {
                            "message": "영상 파일이 존재하지 않아 Bilibili 영상 다시 다운로드를 시작했습니다",
                            "project_id": project_id,
                            "download_task_id": download_task_id,
                            "source_url": source_url
                        }
                    elif 'youtube.com' in source_url or 'youtu.be' in source_url:
                        # YouTube 영상 다시 다운로드
                        from .youtube import process_youtube_download_task, YouTubeDownloadRequest, YouTubeDownloadTask, download_tasks
                        import uuid
                        
                        # 다운로드 요청 생성
                        download_request = YouTubeDownloadRequest(
                            url=source_url,
                            project_name=project.name,
                            video_category=project.project_metadata.get('category', 'general')
                        )
                        
                        # 새 작업 ID 생성
                        download_task_id = str(uuid.uuid4())
                        
                        # 작업 기록 생성
                        download_tasks[download_task_id] = YouTubeDownloadTask(
                            id=download_task_id,
                            url=source_url,
                            project_name=project.name,
                            video_category=project.project_metadata.get('category', 'general'),
                            status="pending",
                            progress=0.0,
                            project_id=project_id,
                            created_at=str(uuid.uuid1().time),
                            updated_at=str(uuid.uuid1().time)
                        )
                        
                        # 다운로드 작업 비동기 시작
                        from .async_task_manager import task_manager
                        await task_manager.create_safe_task(
                            f"youtube_redownload_{download_task_id}",
                            process_youtube_download_task,
                            download_task_id,
                            download_request,
                            project_id
                        )
                        
                        return {
                            "message": "영상 파일이 존재하지 않아 YouTube 영상 다시 다운로드를 시작했습니다",
                            "project_id": project_id,
                            "download_task_id": download_task_id,
                            "source_url": source_url
                        }
                    else:
                        raise HTTPException(status_code=400, detail=f"지원하지 않는 영상 소스: {source_url}")
                else:
                    raise HTTPException(status_code=400, detail=f"영상 파일이 존재하지 않고 원본 URL도 없음: {video_path}")
            else:
                raise HTTPException(status_code=400, detail=f"영상 파일이 존재하지 않고 프로젝트 메타데이터도 없음: {video_path}")
        
        # 자막 파일은 선택 사항이다
        srt_path_str = str(srt_path) if srt_path.exists() else None
        await _transcription_gate(video_path, srt_path_str)
        
        from backend.pipeline.runner import submit_video_pipeline_task

        dispatched = submit_video_pipeline_task(
            project_id=project_id,
            input_video_path=str(video_path),
            input_srt_path=srt_path_str,
            mark_project_processing=True,
        )
        if not dispatched.get("success"):
            code = 409 if dispatched.get("skipped") else 429 if dispatched.get("busy") else 500
            raise HTTPException(status_code=code, detail=dispatched.get("error") or "큐 제출 실패")

        return {
            "message": "Processing retry started successfully",
            "project_id": project_id,
            "task_id": dispatched["task_id"],
            "celery_task_id": dispatched["celery_task_id"],
            "status": "processing"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        # 오류 알림 전송 - WebSocket 알림은 비활성화됨
        # try:
        #     await websocket_service.send_processing_error(
        #         project_id=int(project_id),
        #         error=str(e),
        #         step="retry_initialization"
        #     )
        # except:
        #     pass
        logger.exception("프로젝트 처리 재시도 실패: %s", project_id)
        raise HTTPException(status_code=500, detail="처리를 재시도하지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.get("/{project_id}/status")
async def get_processing_status(
    project_id: str,
    project_service: ProjectService = Depends(get_project_service),
):
    """Get processing status of a project."""
    try:
        # 프로젝트 정보 조회
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # 최신 작업 조회
        tasks = project.tasks if hasattr(project, 'tasks') else []
        latest_task = None
        if tasks:
            latest_task = max(tasks, key=lambda t: t.created_at) if hasattr(tasks[0], 'created_at') else tasks[0]
        
        if not latest_task:
            return {
                "status": "pending",
                "current_step": 0,
                "total_steps": 6,
                "step_name": "시작 대기 중",
                "progress": 0,
                "error_message": None
            }
        
        raw_status = getattr(latest_task, "status", "pending")
        status_val = raw_status.value if hasattr(raw_status, "value") else str(raw_status or "pending")
        raw_step = getattr(latest_task, "current_step", None)
        explicit_step_name = getattr(latest_task, "step_name", None)
        if isinstance(raw_step, int) and not isinstance(raw_step, bool):
            current_step = raw_step
            step_name = str(explicit_step_name or status_val)
        elif isinstance(raw_step, str) and raw_step.strip().isdigit():
            current_step = int(raw_step.strip())
            step_name = str(explicit_step_name or raw_step.strip())
        else:
            current_step = 0
            step_name = str(explicit_step_name or raw_step or status_val)
        return {
            "status": status_val,
            "current_step": current_step,
            "total_steps": int(getattr(latest_task, "total_steps", 6) or 6),
            "step_name": step_name,
            "progress": float(getattr(latest_task, "progress", 0) or 0),
            "error_message": getattr(latest_task, "error_message", None),
        }
    except HTTPException:
        # 404 등 예상된 응답은 그대로 반환한다. exception으로 기록하면 Sentry가 장애로 취급하고,
        # 바깥에서 500으로 한 번 더 감싸면 처리 페이지가 「프로젝트가 존재하지 않음」을 서버 오류로 보고 계속 재시도하게 된다.
        raise
    except Exception:
        logger.exception("처리 상태 조회 실패: %s", project_id)
        raise HTTPException(status_code=500, detail="처리 상태를 가져오지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.get("/{project_id}/logs")
async def get_project_logs(
    project_id: str,
    lines: int = Query(50, ge=1, le=1000, description="Number of log lines to return"),
    project_service: ProjectService = Depends(get_project_service)
):
    """Allowlisted log lines for this project. Raw log files are not returned."""
    try:
        from backend.core.path_utils import get_log_file_path
        from backend.services.diagnostics.redact import sanitized_log_file
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        logs = sanitized_log_file(get_log_file_path(), project_id=project_id, limit=lines)
        return {"logs": logs, "returned_lines": len(logs)}
    except HTTPException:
        raise
    except Exception:
        logger.exception("프로젝트 로그 조회 실패: %s", project_id)
        raise HTTPException(status_code=500, detail="프로젝트 로그를 가져오지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.get("/{project_id}/import-status")
async def get_import_status(
    project_id: str,
    project_service: ProjectService = Depends(get_project_service)
):
    """프로젝트 가져오기 상태 조회"""
    try:
        # 프로젝트 정보 조회
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        return {
            "project_id": project_id,
            "status": project.status.value,
            "message": "가져오기 상태 정상"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"가져오기 상태 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"가져오기 상태 조회 실패: {str(e)}")


@router.post("/{project_id}/generate-thumbnail")
async def generate_project_thumbnail(
    project_id: str,
    project_service: ProjectService = Depends(get_project_service)
):
    """프로젝트 썸네일 생성"""
    try:
        # 프로젝트 정보 조회
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # 영상 파일이 있는지 확인
        if not project.video_path:
            raise HTTPException(status_code=400, detail="Project has no video file")
        
        # 영상 파일이 존재하는지 확인
        video_path = Path(project.video_path)
        if not video_path.exists():
            raise HTTPException(status_code=400, detail="Video file not found")
        
        # 썸네일 생성(스레드 풀에서 실행해 동기 ffmpeg가 asyncio 이벤트 루프와 /health 프로브를 막지 않게 함)
        from starlette.concurrency import run_in_threadpool
        from ...utils.thumbnail_generator import generate_project_thumbnail
        thumbnail_data = await run_in_threadpool(generate_project_thumbnail, project_id, video_path)
        
        if thumbnail_data:
            # 썸네일을 데이터베이스에 저장
            project.thumbnail = thumbnail_data
            project_service.db.commit()
            
            return {
                "success": True,
                "thumbnail": thumbnail_data,
                "message": "썸네일 생성 및 저장 성공"
            }
        else:
            raise HTTPException(status_code=500, detail="썸네일 생성 실패")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"프로젝트 썸네일 생성 실패: {e}")
        raise HTTPException(status_code=500, detail=f"썸네일 생성 실패: {str(e)}")


def _validate_safe_path_segment(value: str, label: str) -> str:
    """Reject traversal segments, path separators, null bytes, and glob metacharacters."""
    cleaned = (value or "").strip()
    if (
        not cleaned
        or cleaned in (".", "..")
        or "/" in cleaned
        or "\\" in cleaned
        or "\x00" in cleaned
        or ".." in cleaned
        or any(ch in cleaned for ch in ("*", "?", "[", "]"))
    ):
        raise HTTPException(status_code=400, detail=f"Invalid {label}")
    return cleaned


def _resolve_within(root: Path, candidate: Path) -> Path | None:
    """Return resolved candidate only if it exists, is not a symlink escape, and stays within root."""
    try:
        resolved_root = root.resolve()
        if candidate.is_symlink():
            return None
        resolved = candidate.resolve()
        if not resolved.is_relative_to(resolved_root):
            return None
        return resolved if resolved.is_file() else None
    except OSError:
        return None


@router.get("/{project_id}/files/{filename}")
async def get_project_file(
    project_id: str,
    filename: str,
    project_service: ProjectService = Depends(get_project_service)
):
    """Get a project file by filename."""
    try:
        import json
        from fastapi.responses import FileResponse

        safe_project_id = _validate_safe_path_segment(project_id, "project_id")
        safe_filename = _validate_safe_path_segment(filename, "filename")

        # 파일 경로 구성 - 올바른 프로젝트 디렉터리 경로 사용
        from ...core.path_utils import get_project_directory
        project_root = get_project_directory(safe_project_id)

        # 가능한 여러 경로를 시도한다(모두 project_root 디렉터리 안으로 엄격히 제한)
        possible_paths = [
            project_root / "raw" / safe_filename,  # 원본 파일
            project_root / "metadata" / safe_filename,  # 메타데이터 파일
            project_root / safe_filename,  # 프로젝트 루트 디렉터리에 바로 위치
        ]

        file_path = None
        for path in possible_paths:
            resolved = _resolve_within(project_root, path)
            if resolved is not None:
                file_path = resolved
                break

        if not file_path:
            raise HTTPException(status_code=404, detail="File not found")

        # 파일 형식에 따라 다른 응답 반환
        if safe_filename.endswith('.json'):
            # JSON 파일은 데이터를 반환
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data
        else:
            # 그 밖의 파일(예: 영상)은 파일 스트림 반환
            media_type = "video/mp4" if safe_filename.endswith('.mp4') else "application/octet-stream"
            return FileResponse(
                path=str(file_path),
                filename=safe_filename,
                media_type=media_type,
                headers={
                    "Accept-Ranges": "bytes",  # Range 요청을 지원해 영상 재생에 유리
                    "Cache-Control": "public, max-age=3600"  # 1시간 캐시
                }
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("프로젝트 파일 조회 실패: %s/%s", project_id, filename)
        raise HTTPException(status_code=500, detail="프로젝트 파일을 가져오지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.get("/{project_id}/clips/{clip_id}")
async def get_project_clip(
    project_id: str,
    clip_id: str,
    project_service: ProjectService = Depends(get_project_service)
):
    """Get a specific clip video file for a project."""
    try:
        safe_project_id = _validate_safe_path_segment(project_id, "project_id")
        safe_clip_id = _validate_safe_path_segment(clip_id, "clip_id")

        # 영상 파일 경로 구성 - 올바른 프로젝트 디렉터리 경로 사용
        from ...core.path_utils import get_project_directory
        project_dir = get_project_directory(safe_project_id)
        clips_dir = project_dir / "output" / "clips"

        # 경로가 존재하는지 확인
        if not clips_dir.exists():
            raise HTTPException(status_code=404, detail="Clips directory not found")

        # 해당하는 영상 파일 찾기
        # 먼저 clip_id로 찾아본다
        video_files = [
            resolved
            for candidate in clips_dir.glob(f"{safe_clip_id}_*.mp4")
            if (resolved := _resolve_within(project_dir, candidate)) is not None
        ]

        # 찾지 못하면 데이터베이스 매칭을 시도한다(현재 project_id로 엄격히 한정)
        if not video_files:
            from ...models.clip import Clip
            clip = (
                project_service.db.query(Clip)
                .filter(Clip.id == safe_clip_id, Clip.project_id == safe_project_id)
                .first()
            )
            if clip and clip.video_path:
                video_file = _resolve_within(project_dir, Path(clip.video_path))
                if video_file is None:
                    raise HTTPException(status_code=404, detail=f"Clip video file not found for clip_id: {safe_clip_id}")
            else:
                raise HTTPException(status_code=404, detail=f"Clip not found in database: {safe_clip_id}")
        else:
            video_file = video_files[0]
        
        # 파일이 존재하는지 확인
        if not video_file.exists():
            raise HTTPException(status_code=404, detail="Clip video file not found")
        
        # 인라인 재생. 기본값인 attachment이면 macOS WKWebView의 <video>가 재생되지 않는다.
        # 디스크의 원본 파일명을 FileResponse에 넘기지 않는다. 응답 헤더는 latin-1로 인코딩되므로
        # 중국어 등 비ASCII 파일명은 UnicodeEncodeError가 나서 미리보기가 바로 500이 된다.
        # 다운로드 엔드포인트와 동일하게 RFC 5987 filename*만 사용한다.
        from fastapi.responses import FileResponse
        from ...utils.content_disposition import content_disposition_header
        return FileResponse(
            path=str(video_file),
            media_type="video/mp4",
            content_disposition_type="inline",
            headers={
                "Accept-Ranges": "bytes",
                "Cache-Control": "no-cache",
                "Content-Disposition": content_disposition_header(video_file.name, "inline"),
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("프로젝트 클립 조회 실패: %s/%s", project_id, clip_id)
        raise HTTPException(status_code=500, detail="클립 파일을 가져오지 못했습니다. 잠시 후 다시 시도해 주세요")


@router.get("/{project_id}/download")
async def download_project_file(
    project_id: str,
    clip_id: Optional[str] = Query(None, description="지정한 클립 다운로드"),
    collection_id: Optional[str] = Query(None, description="지정한 모음 다운로드"),
    db: Session = Depends(get_db),
    project_service: ProjectService = Depends(get_project_service)
):
    """프로젝트 파일 다운로드(클립 또는 모음)"""
    try:
        from fastapi.responses import FileResponse
        from pathlib import Path
        
        # 프로젝트가 존재하는지 검증
        project = project_service.get(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="프로젝트가 존재하지 않습니다")
        
        if collection_id:
            # 모음 영상 다운로드
            from ...models.collection import Collection
            collection = db.query(Collection).filter(Collection.id == collection_id, Collection.project_id == project_id).first()
            if not collection:
                raise HTTPException(status_code=404, detail="모음이 존재하지 않습니다")
            
            if not collection.export_path:
                raise HTTPException(status_code=404, detail="모음 영상 파일이 존재하지 않습니다")
            
            file_path = Path(collection.export_path)
            if not file_path.exists():
                raise HTTPException(status_code=404, detail="모음 영상 파일이 존재하지 않습니다")
            
            # 다운로드 파일명 생성
            collection_name = collection.name or f"collection_{collection_id}"
            from ...utils.video_processor import VideoProcessor
            from ...utils.content_disposition import content_disposition_header
            safe_name = VideoProcessor.sanitize_filename(collection_name)
            filename = f"{safe_name}.mp4"

            return FileResponse(
                path=str(file_path),
                media_type="video/mp4",
                headers={
                    "Content-Disposition": content_disposition_header(filename, "attachment")
                }
            )
        
        elif clip_id:
            # 클립 영상 다운로드
            from ...models.clip import Clip
            clip = db.query(Clip).filter(Clip.id == clip_id, Clip.project_id == project_id).first()
            if not clip:
                raise HTTPException(status_code=404, detail="클립이 존재하지 않습니다")
            
            if not clip.video_path:
                raise HTTPException(status_code=404, detail="클립 영상 파일이 존재하지 않습니다")
            
            file_path = Path(clip.video_path)
            if not file_path.exists():
                raise HTTPException(status_code=404, detail="클립 영상 파일이 존재하지 않습니다")
            
            # 다운로드 파일명 생성
            clip_title = clip.title or f"clip_{clip_id}"
            from ...utils.video_processor import VideoProcessor
            from ...utils.content_disposition import content_disposition_header
            safe_name = VideoProcessor.sanitize_filename(clip_title)
            filename = f"{safe_name}.mp4"

            return FileResponse(
                path=str(file_path),
                media_type="video/mp4",
                headers={
                    "Content-Disposition": content_disposition_header(filename, "attachment")
                }
            )
        
        else:
            raise HTTPException(status_code=400, detail="clip_id 또는 collection_id를 지정해야 합니다")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"파일 다운로드 실패: {e}")
        raise HTTPException(status_code=500, detail=f"파일 다운로드 실패: {str(e)}")


# ---------------------------------------------------------------- 게시 내보내기 ---
from pydantic import BaseModel, Field


class ClipExportRequest(BaseModel):
    preset: str = Field("douyin", description="douyin / xiaohongshu / shorts / bilibili / original / 1080p60")
    subtitles: bool = True
    title_card: bool = True
    layout: Optional[str] = Field(None, description="프리셋 화면 비율 덮어쓰기: blur / crop / fit / none")


@router.get("/{project_id}/export-presets")
async def list_export_presets(project_id: str):
    from backend.services.publish_export import list_presets
    return {"presets": list_presets()}


@router.post("/{project_id}/clips/{clip_id}/export")
async def start_clip_export(project_id: str, clip_id: str, body: ClipExportRequest = ClipExportRequest()):
    from backend.services.publish_export import ExportRequest, start_export, load_clip_meta
    try:
        load_clip_meta(project_id, clip_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return start_export(ExportRequest(
        project_id=project_id, clip_id=clip_id, preset=body.preset,
        subtitles=body.subtitles, title_card=body.title_card, layout=body.layout,
    ))


@router.get("/{project_id}/exports/{job_id}")
async def get_clip_export_job(project_id: str, job_id: str):
    from backend.services.publish_export import get_export_job
    job = get_export_job(job_id)
    if not job or job.get("project_id") != project_id:
        raise HTTPException(status_code=404, detail="해당 내보내기 작업이 없습니다")
    return job


@router.get("/{project_id}/exports/{job_id}/download")
async def download_clip_export(project_id: str, job_id: str):
    from fastapi.responses import FileResponse
    from backend.services.publish_export import get_export_job
    job = get_export_job(job_id)
    if not job or job.get("project_id") != project_id:
        raise HTTPException(status_code=404, detail="해당 내보내기 작업이 없습니다")
    if job.get("status") != "completed" or not (job.get("result") or {}).get("path"):
        raise HTTPException(status_code=409, detail="내보내기가 아직 완료되지 않았습니다")
    path = Path(job["result"]["path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="내보내기 파일이 존재하지 않습니다")
    return FileResponse(path=str(path), media_type="video/mp4", filename=path.name)
