"""
Repository 팩토리
통합 Repository 인스턴스화 및 관리를 제공한다
"""

from typing import Dict, Type
from sqlalchemy.orm import Session
from ..repositories.base import BaseRepository
from ..repositories.project_repository import ProjectRepository
from ..repositories.clip_repository import ClipRepository
from ..repositories.collection_repository import CollectionRepository
from ..repositories.task_repository import TaskRepository

class RepositoryFactory:
    """Repository 팩토리 클래스"""
    
    def __init__(self, db: Session):
        """
        Repository 팩토리를 초기화한다
        
        Args:
            db: 데이터베이스 세션
        """
        self.db = db
        self._repositories: Dict[str, BaseRepository] = {}
    
    def get_project_repository(self) -> ProjectRepository:
        """프로젝트 Repository를 가져온다"""
        if "project" not in self._repositories:
            self._repositories["project"] = ProjectRepository(self.db)
        return self._repositories["project"]
    
    def get_clip_repository(self) -> ClipRepository:
        """클립 Repository를 가져온다"""
        if "clip" not in self._repositories:
            self._repositories["clip"] = ClipRepository(self.db)
        return self._repositories["clip"]
    
    def get_collection_repository(self) -> CollectionRepository:
        """컬렉션 Repository를 가져온다"""
        if "collection" not in self._repositories:
            self._repositories["collection"] = CollectionRepository(self.db)
        return self._repositories["collection"]
    
    def get_task_repository(self) -> TaskRepository:
        """작업 Repository를 가져온다"""
        if "task" not in self._repositories:
            self._repositories["task"] = TaskRepository(self.db)
        return self._repositories["task"]
    
    
    def clear_cache(self):
        """Repository 캐시를 지운다"""
        self._repositories.clear()
    
    def __enter__(self):
        """컨텍스트 관리자 진입"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """컨텍스트 관리자 종료"""
        self.clear_cache()

# 전역 Repository 팩토리 인스턴스
_repository_factory: RepositoryFactory = None

def get_repository_factory(db: Session) -> RepositoryFactory:
    """
    Repository 팩토리 인스턴스를 가져온다
    
    Args:
        db: 데이터베이스 세션
        
    Returns:
        Repository 팩토리 인스턴스
    """
    global _repository_factory
    if _repository_factory is None or _repository_factory.db != db:
        _repository_factory = RepositoryFactory(db)
    return _repository_factory

def get_project_repository(db: Session) -> ProjectRepository:
    """
    프로젝트 Repository를 가져온다
    
    Args:
        db: 데이터베이스 세션
        
    Returns:
        프로젝트 Repository 인스턴스
    """
    return get_repository_factory(db).get_project_repository()

def get_clip_repository(db: Session) -> ClipRepository:
    """
    클립 Repository를 가져온다
    
    Args:
        db: 데이터베이스 세션
        
    Returns:
        클립 Repository 인스턴스
    """
    return get_repository_factory(db).get_clip_repository()

def get_collection_repository(db: Session) -> CollectionRepository:
    """
    컬렉션 Repository를 가져온다
    
    Args:
        db: 데이터베이스 세션
        
    Returns:
        컬렉션 Repository 인스턴스
    """
    return get_repository_factory(db).get_collection_repository()

def get_task_repository(db: Session) -> TaskRepository:
    """
    작업 Repository를 가져온다
    
    Args:
        db: 데이터베이스 세션
        
    Returns:
        작업 Repository 인스턴스
    """
    return get_repository_factory(db).get_task_repository() 