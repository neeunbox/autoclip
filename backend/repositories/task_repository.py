"""
작업 Repository
작업 관련 데이터 접근 작업을 제공한다
"""

from typing import List, Optional
import logging
from sqlalchemy.orm import Session
from sqlalchemy import desc, asc, func
from .base import BaseRepository
from ..models.task import Task, TaskStatus, TaskType

logger = logging.getLogger(__name__)

class TaskRepository(BaseRepository[Task]):
    """작업 Repository 클래스"""
    
    def __init__(self, db: Session):
        super().__init__(Task, db)
    
    def find_all(self, skip: int = 0, limit: int = 100, **filters) -> List[Task]:
        """
        모든 작업을 가져온다(필터링 및 페이지 지원)
        
        Args:
            skip: 건너뛸 레코드 수
            limit: 반환할 레코드 수 제한
            **filters: 필터 조건
            
        Returns:
            작업 목록
        """
        query = self.db.query(self.model)
        
        # 필터 조건을 적용한다
        for key, value in filters.items():
            if hasattr(self.model, key) and value is not None:
                query = query.filter(getattr(self.model, key) == value)
        
        return query.offset(skip).limit(limit).all()
    
    def get_by_project(self, project_id: str) -> List[Task]:
        """
        프로젝트의 모든 작업을 가져온다
        
        Args:
            project_id: 프로젝트 ID
            
        Returns:
            작업 목록
        """
        return self.find_by(project_id=project_id)
    
    def get_by_status(self, status: TaskStatus) -> List[Task]:
        """
        상태로 작업 목록을 가져온다
        
        Args:
            status: 작업 상태
            
        Returns:
            작업 목록
        """
        return self.find_by(status=status)
    
    
    def get_by_project_and_status(self, project_id: str, status: TaskStatus) -> List[Task]:
        """
        프로젝트와 상태로 작업 목록을 가져온다
        
        Args:
            project_id: 프로젝트 ID
            status: 작업 상태
            
        Returns:
            작업 목록
        """
        return self.find_by(project_id=project_id, status=status)
    
    
    
    
    
    
    
    
    
    def update_task_status(self, task_id: str, status: TaskStatus) -> Optional[Task]:
        """
        작업 상태를 갱신한다
        
        Args:
            task_id: 작업 ID
            status: 새 상태
            
        Returns:
            갱신된 작업 인스턴스 또는 None
        """
        return self.update(task_id, status=status)
    
    def update_task_progress(self, task_id: str, progress: float) -> Optional[Task]:
        """
        작업 진행률을 갱신한다
        
        Args:
            task_id: 작업 ID
            progress: 진행률(%)
            
        Returns:
            갱신된 작업 인스턴스 또는 None
        """
        return self.update(task_id, progress=progress)
    
    
    
    def get_tasks_statistics(self, project_id: str = None) -> dict:
        """
        작업 통계 정보를 가져온다
        
        Args:
            project_id: 프로젝트 ID. None이면 모든 프로젝트를 집계한다
            
        Returns:
            통계 정보 딕셔너리
        """
        query = self.db.query(self.model)
        if project_id:
            query = query.filter(self.model.project_id == project_id)
        
        total_tasks = query.count()
        pending_tasks = query.filter(self.model.status == TaskStatus.PENDING).count()
        running_tasks = query.filter(self.model.status == TaskStatus.RUNNING).count()
        completed_tasks = query.filter(self.model.status == TaskStatus.COMPLETED).count()
        failed_tasks = query.filter(self.model.status == TaskStatus.FAILED).count()
        
        return {
            "total": total_tasks,
            "pending": pending_tasks,
            "running": running_tasks,
            "completed": completed_tasks,
            "failed": failed_tasks,
            "success_rate": (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
        }
    
    
    
    
