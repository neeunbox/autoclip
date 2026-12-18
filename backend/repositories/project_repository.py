"""
프로젝트 Repository
프로젝트 관련 데이터 접근 작업을 제공한다
"""

from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import desc, asc
from pathlib import Path
from .base import BaseRepository
from ..models.project import Project, ProjectStatus, ProjectType

class ProjectRepository(BaseRepository[Project]):
    """프로젝트 Repository 클래스"""
    
    def __init__(self, db: Session):
        super().__init__(Project, db)
    
    def get_by_status(self, status: ProjectStatus) -> List[Project]:
        """
        상태로 프로젝트 목록을 가져온다
        
        Args:
            status: 프로젝트 상태
            
        Returns:
            프로젝트 목록
        """
        return self.find_by(status=status)
    
    
    def get_all(self, skip: int = 0, limit: int = 100) -> List[Project]:
        """프로젝트 목록을 가져온다(생성 시간 역순, 최신 프로젝트 우선)"""
        return (
            self.db.query(self.model)
            .order_by(desc(self.model.created_at), desc(self.model.id))
            .offset(skip)
            .limit(limit)
            .all()
        )

    def list_paginated(
        self,
        *,
        skip: int = 0,
        limit: int = 20,
        filters: Optional[Dict[str, Any]] = None,
    ) -> tuple[List[Project], int]:
        """프로젝트를 페이지 단위로 조회하며, 항상 생성 시간 역순으로 반환하여 페이지 크기 때문에 최신 프로젝트가 잘려 숨겨지지 않게 한다."""
        query = self.db.query(self.model)
        if filters:
            status = filters.get("status")
            if status is not None:
                status_val = getattr(status, "value", status)
                query = query.filter(self.model.status == ProjectStatus(status_val))
            project_type = filters.get("project_type")
            if project_type is not None:
                type_val = getattr(project_type, "value", project_type)
                query = query.filter(self.model.project_type == ProjectType(type_val))
            search = filters.get("search")
            if isinstance(search, str) and search.strip():
                pattern = f"%{search.strip()}%"
                query = query.filter(
                    self.model.name.ilike(pattern) | self.model.description.ilike(pattern)
                )
        total = query.count()
        items = (
            query.order_by(desc(self.model.created_at), desc(self.model.updated_at), desc(self.model.id))
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    
    def create_project(self, project_data: Dict[str, Any]) -> Project:
        """프로젝트 레코드를 생성한다(분리 저장 모드)"""
        from ..services.storage_service import StorageService
        import uuid
        
        # 프로젝트 ID를 생성한다(제공되지 않은 경우)
        if "id" not in project_data:
            project_data["id"] = str(uuid.uuid4())
        
        # 스토리지 서비스를 초기화한다
        storage_service = StorageService(project_data["id"])
        
        # 프로젝트 레코드를 생성한다
        project = Project(
            id=project_data["id"],
            name=project_data["name"],
            description=project_data.get("description"),
            project_type=project_data.get("project_type", ProjectType.DEFAULT),
            status=project_data.get("status", ProjectStatus.PENDING),
            processing_config=project_data.get("processing_config", {}),
            project_metadata={
                'project_id': project_data["id"],
                'created_at': project_data.get("created_at"),
                'storage_service_initialized': True
            }
        )
        
        self.db.add(project)
        self.db.commit()
        return project
    
    
    
    def get_project_storage_info(self, project_id: str) -> Dict[str, Any]:
        """프로젝트 스토리지 정보를 가져온다"""
        from ..services.storage_service import StorageService
        
        project = self.get_by_id(project_id)
        if not project:
            return {}
        
        storage_service = StorageService(project_id)
        storage_info = storage_service.get_project_storage_info()
        
        return {
            "project_id": project_id,
            "storage_info": storage_info,
            "file_paths": {
                "video_path": project.video_path,
                "subtitle_path": project.subtitle_path
            }
        }
    
    def get_processing_projects(self) -> List[Project]:
        """
        처리 중인 프로젝트를 가져온다
        
        Returns:
            처리 중인 프로젝트 목록
        """
        return self.find_by(status=ProjectStatus.PROCESSING)
    
    def get_completed_projects(self) -> List[Project]:
        """
        완료된 프로젝트를 가져온다
        
        Returns:
            완료된 프로젝트 목록
        """
        return self.find_by(status=ProjectStatus.COMPLETED)
    
    def get_error_projects(self) -> List[Project]:
        """
        오류가 난 프로젝트를 가져온다
        
        Returns:
            오류가 난 프로젝트 목록
        """
        return self.find_by(status=ProjectStatus.FAILED)
    
    def search_projects(self, keyword: str) -> List[Project]:
        """
        프로젝트를 검색한다
        
        Args:
            keyword: 검색 키워드
            
        Returns:
            일치하는 프로젝트 목록
        """
        return self.db.query(self.model).filter(
            self.model.name.contains(keyword) | 
            self.model.description.contains(keyword)
        ).all()
    
    
    
    def update_project_status(self, project_id: str, status: ProjectStatus) -> Optional[Project]:
        """
        프로젝트 상태를 갱신한다
        
        Args:
            project_id: 프로젝트 ID
            status: 새 상태
            
        Returns:
            갱신된 프로젝트 인스턴스 또는 None
        """
        return self.update(project_id, status=status)
    
    
    def get_project_statistics(self) -> dict:
        """
        프로젝트 통계 정보를 가져온다
        
        Returns:
            통계 정보 딕셔너리
        """
        total_projects = self.count()
        processing_projects = len(self.get_processing_projects())
        completed_projects = len(self.get_completed_projects())
        error_projects = len(self.get_error_projects())
        
        return {
            "total": total_projects,
            "processing": processing_projects,
            "completed": completed_projects,
            "error": error_projects,
            "success_rate": (completed_projects / total_projects * 100) if total_projects > 0 else 0
        }