"""
자동화 파이프라인 시작 서비스
새 프로젝트가 생성되면 영상 처리 파이프라인을 자동으로 시작합니다
"""

import logging
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime
from pathlib import Path
from sqlalchemy.orm import Session
from backend.core.database import SessionLocal, session_scope
from backend.models.project import Project, ProjectStatus
from backend.models.task import Task, TaskStatus
from backend.pipeline.runner import submit_video_pipeline_task

logger = logging.getLogger(__name__)

class AutoPipelineService:
    """자동화 파이프라인 시작 서비스"""
    
    def __init__(self):
        self.processing_projects = set()
    
    async def auto_start_pipeline(self, project_id: str) -> Dict[str, Any]:
        """
        프로젝트 파이프라인 처리를 자동으로 시작
        
        Args:
            project_id: 프로젝트 ID
            
        Returns:
            시작 결과
        """
        try:
            logger.info(f"프로젝트 파이프라인 자동 시작: {project_id}")
            
            # 프로젝트가 이미 처리 중인지 확인
            if project_id in self.processing_projects:
                logger.warning(f"프로젝트 {project_id}는 이미 처리 중이므로 건너뜁니다")
                return {"status": "skipped", "message": "프로젝트가 이미 처리 중입니다"}
            
            # 프로젝트를 처리 중으로 표시
            self.processing_projects.add(project_id)
            
            # 프로젝트 정보 가져오기
            db = SessionLocal()
            try:
                project = db.query(Project).filter(Project.id == project_id).first()
                if not project:
                    raise ValueError(f"프로젝트 {project_id}가 존재하지 않습니다")
                
                # 프로젝트 상태 확인
                if project.status != ProjectStatus.PENDING:
                    logger.info(f"프로젝트 {project_id}의 상태가 {project.status}이므로 자동 시작을 건너뜁니다")
                    return {"status": "skipped", "message": f"프로젝트 상태: {project.status}"}
                
                # 프로젝트 파일 확인
                if not project.video_path:
                    raise ValueError(f"프로젝트 {project_id}에 영상 파일이 없습니다")
                
                # 자막 파일 찾기
                srt_file = self._find_srt_file(project_id)
                if not srt_file:
                    logger.warning(f"프로젝트 {project_id}에서 자막 파일을 찾지 못해 자동 생성을 시도합니다")
                
                # 실행 중인 작업이 이미 있는지 확인
                existing_task = db.query(Task).filter(
                    Task.project_id == project_id,
                    Task.name == "자동 영상 처리 파이프라인",
                    Task.status.in_([TaskStatus.PENDING, TaskStatus.RUNNING])
                ).first()
                
                if existing_task:
                    # 기존 작업 사용
                    task = existing_task
                    logger.info(f"기존 작업 사용: {task.id}")
                else:
                    # 새 작업 레코드 생성
                    task = self._create_processing_task(db, project_id)
                    if not task:
                        raise ValueError("작업 레코드 생성 실패")
                
                # 프로젝트 상태 업데이트
                project.status = ProjectStatus.PROCESSING
                project.updated_at = datetime.utcnow()
                db.commit()
                task_pk = task.id

                logger.info(f"프로젝트 {project_id}의 상태를 처리 중으로 업데이트했습니다")
            finally:
                db.close()

            logger.info(f"Celery 작업 제출 준비: {project_id}")

            from ..core.config import get_data_directory
            data_dir = get_data_directory()
            project_dir = Path(data_dir) / "projects" / project_id
            input_video_path = str(project_dir / "raw" / "input.mp4")
            input_srt_path = str(project_dir / "raw" / "input.srt")

            if not Path(input_video_path).exists():
                raise ValueError(f"영상 파일이 존재하지 않습니다: {input_video_path}")

            logger.info(f"영상 파일: {input_video_path}")
            logger.info(f"자막 파일: {input_srt_path if Path(input_srt_path).exists() else '없음'}")

            task_result = submit_video_pipeline_task(
                project_id,
                input_video_path,
                input_srt_path,
                task_row_id=str(task_pk),
            )
            logger.info(f"단일 코어 작업 제출 결과: {task_result}")

            if not task_result.get('success'):
                error_msg = task_result.get('error', "알 수 없는 오류")
                raise ValueError(f"작업 제출 실패: {error_msg}")

            celery_task_id = task_result.get('celery_task_id') or task_result['task_id']
            logger.info(f"단일 코어 작업 제출됨: {celery_task_id}")
            return {
                "status": "started",
                "message": "파이프라인 처리가 시작되었습니다",
                "project_id": project_id,
                "task_id": task_pk,
                "celery_task_id": celery_task_id
            }
                
        except Exception as e:
            logger.error(f"파이프라인 자동 시작 실패: {e}")
            # 처리 중 표시 제거
            self.processing_projects.discard(project_id)
            
            # 프로젝트 상태를 실패로 업데이트
            await self._mark_project_failed(project_id, str(e))
            
            return {"status": "failed", "message": f"시작 실패: {str(e)}"}
    
    def _find_srt_file(self, project_id: str) -> Optional[str]:
        """프로젝트의 자막 파일 찾기"""
        try:
            from ..core.path_utils import get_project_directory
            project_dir = get_project_directory(project_id)
            
            # 가능한 자막 파일 찾기
            srt_files = list(project_dir.glob("**/*.srt"))
            if srt_files:
                return str(srt_files[0])
            
            # 원본 디렉터리 찾기
            raw_dir = project_dir / "raw"
            if raw_dir.exists():
                srt_files = list(raw_dir.glob("*.srt"))
                if srt_files:
                    return str(srt_files[0])
            
            return None
            
        except Exception as e:
            logger.warning(f"자막 파일 찾기 실패: {e}")
            return None
    
    def _create_processing_task(self, db: Session, project_id: str) -> Optional[Task]:
        """처리 작업 레코드 생성"""
        try:
            task = Task(
                project_id=project_id,
                name="자동 영상 처리 파이프라인",
                task_type="video_processing",
                status=TaskStatus.PENDING,
                progress=0.0,
                current_step="초기화",
                priority=0,
                metadata={
                    "auto_started": True,
                    "started_at": datetime.utcnow().isoformat()
                }
            )
            
            db.add(task)
            db.commit()
            db.refresh(task)
            
            logger.info(f"처리 작업 생성: {task.id}")
            return task
            
        except Exception as e:
            logger.error(f"작업 레코드 생성 실패: {e}")
            db.rollback()
            return None
    
    async def _mark_project_failed(self, project_id: str, error_message: str):
        """프로젝트를 실패 상태로 표시"""
        try:
            db = SessionLocal()
            try:
                project = db.query(Project).filter(Project.id == project_id).first()
                if project:
                    project.status = ProjectStatus.FAILED
                    project.updated_at = datetime.utcnow()
                    db.commit()
                    logger.info(f"프로젝트 {project_id}를 실패로 표시했습니다")
                    
                    # 처리 중 프로젝트 집합에서 제거
                    self.processing_projects.discard(project_id)
                    logger.info(f"프로젝트 {project_id}를 처리 중 집합에서 제거했습니다")
            finally:
                db.close()
        except Exception as e:
            logger.error(f"프로젝트 실패 상태 표시 중 오류: {e}")
    
    async def check_and_restart_failed_pipelines(self):
        """실패한 파이프라인을 확인하고 재시작"""
        try:
            db = SessionLocal()
            try:
                # 실패한 프로젝트 찾기
                failed_projects = db.query(Project).filter(
                    Project.status == ProjectStatus.FAILED
                ).all()
                
                for project in failed_projects:
                    logger.info(f"실패한 프로젝트 확인: {project.id}")
                    
                    # 완료되지 않은 작업이 있는지 확인
                    incomplete_tasks = db.query(Task).filter(
                        Task.project_id == project.id,
                        Task.status.in_([TaskStatus.PENDING, TaskStatus.RUNNING])
                    ).all()
                    
                    if not incomplete_tasks:
                        logger.info(f"프로젝트 {project.id}에 미완료 작업이 없어 재시작을 시도합니다")
                        await self.auto_start_pipeline(project.id)
                    else:
                        logger.info(f"프로젝트 {project.id}에 아직 미완료 작업이 있어 재시작을 건너뜁니다")
                        
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"실패한 파이프라인 확인 중 오류: {e}")
    
    async def auto_start_all_pending_pipelines(self):
        """대기 중인 모든 파이프라인 자동 시작"""
        try:
            db = SessionLocal()
            try:
                # 대기 중인 모든 프로젝트 찾기
                pending_projects = db.query(Project).filter(
                    Project.status == ProjectStatus.PENDING
                ).all()
                
                logger.info(f"대기 중인 프로젝트 {len(pending_projects)}개를 찾았습니다")
                
                for project in pending_projects:
                    try:
                        logger.info(f"프로젝트 파이프라인 자동 시작: {project.id}")
                        result = await self.auto_start_pipeline(project.id)
                        logger.info(f"프로젝트 {project.id} 시작 결과: {result}")
                        
                        # 너무 많은 프로젝트가 동시에 시작되지 않도록 방지
                        await asyncio.sleep(1)
                        
                    except Exception as e:
                        logger.error(f"프로젝트 {project.id} 자동 시작 실패: {e}")
                        continue
                        
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"대기 중인 모든 파이프라인 자동 시작 중 오류: {e}")
    
    def get_processing_status(self) -> Dict[str, Any]:
        """처리 상태 가져오기"""
        return {
            "processing_projects": list(self.processing_projects),
            "total_processing": len(self.processing_projects)
        }

# 전역 인스턴스
auto_pipeline_service = AutoPipelineService()
