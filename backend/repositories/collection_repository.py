"""
컬렉션 Repository
컬렉션 관련 데이터 접근 작업을 제공한다
"""

from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import desc, asc, func
from pathlib import Path
from .base import BaseRepository
from ..models.collection import Collection, CollectionStatus

class CollectionRepository(BaseRepository[Collection]):
    """컬렉션 Repository 클래스"""
    
    def __init__(self, db: Session):
        super().__init__(Collection, db)
    
    def get_by_project(self, project_id: str) -> List[Collection]:
        """
        프로젝트의 모든 컬렉션를 가져온다
        
        Args:
            project_id: 프로젝트 ID
            
        Returns:
            컬렉션 목록
        """
        return self.find_by(project_id=project_id)
    
    def get_by_status(self, status: CollectionStatus) -> List[Collection]:
        """
        상태로 컬렉션 목록을 가져온다
        
        Args:
            status: 컬렉션 상태
            
        Returns:
            컬렉션 목록
        """
        return self.find_by(status=status)
    
    def get_by_project_and_status(self, project_id: str, status: CollectionStatus) -> List[Collection]:
        """
        프로젝트와 상태로 컬렉션 목록을 가져온다
        
        Args:
            project_id: 프로젝트 ID
            status: 컬렉션 상태
            
        Returns:
            컬렉션 목록
        """
        return self.find_by(project_id=project_id, status=status)
    
    def get_by_theme(self, project_id: str, theme: str) -> List[Collection]:
        """
        주제로 컬렉션 목록을 가져온다
        
        Args:
            project_id: 프로젝트 ID
            theme: 주제
            
        Returns:
            컬렉션 목록
        """
        return self.find_by(project_id=project_id, theme=theme)
    
    
    
    
    def create_collection(self, collection_data: Dict[str, Any]) -> Collection:
        """컬렉션 레코드를 생성한다(분리 저장 모드)"""
        from ..services.storage_service import StorageService
        import uuid
        
        # 컬렉션 ID를 생성한다(제공되지 않은 경우)
        if "id" not in collection_data:
            collection_data["id"] = str(uuid.uuid4())
        
        # 1. 컬렉션 파일을 파일 시스템에 저장한다
        storage_service = StorageService(collection_data["project_id"])
        export_path = storage_service.save_collection_file(collection_data, collection_data["id"])
        
        # 2. 전체 데이터를 파일 시스템에 저장한다
        metadata_path = storage_service.save_metadata(collection_data, f"collection_{collection_data['id']}")
        
        # 3. 메타데이터를 데이터베이스에 저장한다(경로 참조만 저장)
        collection = Collection(
            id=collection_data["id"],
            project_id=collection_data["project_id"],
            name=collection_data["name"],
            description=collection_data.get("description"),
            theme=collection_data.get("theme"),
            tags=collection_data.get("tags"),
            total_duration=collection_data.get("total_duration"),
            clips_count=collection_data.get("clips_count", 0),
            export_path=export_path,  # 경로만 저장
            collection_metadata={
                'metadata_file': metadata_path,  # 전체 데이터 파일 경로
                'clip_ids': collection_data.get('clip_ids', []),
                'collection_type': collection_data.get('collection_type', 'ai_recommended'),
                'collection_id': collection_data["id"],
                'created_at': collection_data.get("created_at")
            }
        )
        
        self.db.add(collection)
        self.db.commit()
        return collection
    
    
    def get_collection_content(self, collection_id: str) -> Optional[Dict[str, Any]]:
        """컬렉션의 전체 내용을 가져온다"""
        collection = self.get_by_id(collection_id)
        if not collection:
            return None
        
        # 파일 시스템에서 전체 데이터를 가져온다
        if collection.collection_metadata and 'metadata_file' in collection.collection_metadata:
            from ..services.storage_service import StorageService
            storage_service = StorageService(collection.project_id)
            return storage_service.get_file_content(collection.collection_metadata['metadata_file'])
        
        return None
    
    
    def get_collections_statistics(self, project_id: str) -> dict:
        """
        컬렉션 통계 정보를 가져온다
        
        Args:
            project_id: 프로젝트 ID
            
        Returns:
            통계 정보 딕셔너리
        """
        total_collections = self.db.query(self.model).filter(
            self.model.project_id == project_id
        ).count()
        
        completed_collections = self.db.query(self.model).filter(
            self.model.project_id == project_id,
            self.model.status == CollectionStatus.COMPLETED
        ).count()
        
        avg_clips_count = self.db.query(func.avg(self.model.clips_count)).filter(
            self.model.project_id == project_id
        ).scalar()
        
        total_duration = self.db.query(func.sum(self.model.total_duration)).filter(
            self.model.project_id == project_id
        ).scalar()
        
        return {
            "total": total_collections,
            "completed": completed_collections,
            "avg_clips_count": float(avg_clips_count) if avg_clips_count else 0.0,
            "total_duration": int(total_duration) if total_duration else 0,
            "completion_rate": (completed_collections / total_collections * 100) if total_collections > 0 else 0
        }
    
    
    
    
    
