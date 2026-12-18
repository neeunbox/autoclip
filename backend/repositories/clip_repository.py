"""
클립 Repository
클립 관련 데이터 접근 작업을 제공한다
"""

from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import desc, asc, func
from pathlib import Path
from .base import BaseRepository
from ..models.clip import Clip, ClipStatus

class ClipRepository(BaseRepository[Clip]):
    """클립 Repository 클래스"""
    
    def __init__(self, db: Session):
        super().__init__(Clip, db)
    
    def get_by_project(self, project_id: str) -> List[Clip]:
        """
        프로젝트의 모든 클립를 가져온다
        
        Args:
            project_id: 프로젝트 ID
            
        Returns:
            클립 목록
        """
        return self.find_by(project_id=project_id)
    
    def get_by_status(self, status: ClipStatus) -> List[Clip]:
        """
        상태로 클립 목록을 가져온다
        
        Args:
            status: 클립 상태
            
        Returns:
            클립 목록
        """
        return self.find_by(status=status)
    
    def get_by_project_and_status(self, project_id: str, status: ClipStatus) -> List[Clip]:
        """
        프로젝트와 상태로 클립 목록을 가져온다
        
        Args:
            project_id: 프로젝트 ID
            status: 클립 상태
            
        Returns:
            클립 목록
        """
        return self.find_by(project_id=project_id, status=status)
    
    def get_high_score_clips(self, project_id: str, min_score: float = 0.7, limit: int = 10) -> List[Clip]:
        """
        고득점 클립을 가져온다
        
        Args:
            project_id: 프로젝트 ID
            min_score: 최저 점수
            limit: 반환 개수 제한
            
        Returns:
            고득점 클립 목록
        """
        return self.db.query(self.model).filter(
            self.model.project_id == project_id,
            self.model.score >= min_score
        ).order_by(desc(self.model.score)).limit(limit).all()
    
    
    
    def create_clip(self, clip_data: Dict[str, Any]) -> Clip:
        """클립 레코드를 생성한다(분리 저장 모드)"""
        from ..services.storage_service import StorageService
        import uuid
        
        # 클립 ID를 생성한다(제공되지 않은 경우)
        if "id" not in clip_data:
            clip_data["id"] = str(uuid.uuid4())
        
        # 1. 클립 파일을 파일 시스템에 저장한다
        storage_service = StorageService(clip_data["project_id"])
        video_path = storage_service.save_clip_file(clip_data, clip_data["id"])
        
        # 2. 전체 데이터를 파일 시스템에 저장한다
        metadata_path = storage_service.save_metadata(clip_data, f"clip_{clip_data['id']}")
        
        # 3. 메타데이터를 데이터베이스에 저장한다(경로 참조만 저장)
        clip = Clip(
            id=clip_data["id"],
            project_id=clip_data["project_id"],
            title=clip_data["title"],
            description=clip_data.get("description"),
            start_time=clip_data["start_time"],
            end_time=clip_data["end_time"],
            duration=clip_data["duration"],
            score=clip_data.get("score"),
            video_path=video_path,  # 경로만 저장
            clip_metadata={
                'metadata_file': metadata_path,  # 전체 데이터 파일 경로
                'clip_id': clip_data["id"],
                'created_at': clip_data.get("created_at")
            }
        )
        
        self.db.add(clip)
        self.db.commit()
        return clip
    
    
    def get_clip_content(self, clip_id: str) -> Optional[Dict[str, Any]]:
        """클립의 전체 내용을 가져온다"""
        clip = self.get_by_id(clip_id)
        if not clip:
            return None
        
        # 파일 시스템에서 전체 데이터를 가져온다
        if clip.clip_metadata and 'metadata_file' in clip.clip_metadata:
            from ..services.storage_service import StorageService
            storage_service = StorageService(clip.project_id)
            return storage_service.get_file_content(clip.clip_metadata['metadata_file'])
        
        return None
    
    def search_clips(self, project_id: str, keyword: str) -> List[Clip]:
        """
        클립을 검색한다
        
        Args:
            project_id: 프로젝트 ID
            keyword: 검색 키워드
            
        Returns:
            일치하는 클립 목록
        """
        return self.db.query(self.model).filter(
            self.model.project_id == project_id,
            (self.model.title.contains(keyword) | 
             self.model.description.contains(keyword) |
             self.model.recommendation_reason.contains(keyword))
        ).all()
    
    def get_clips_statistics(self, project_id: str) -> dict:
        """
        클립 통계 정보를 가져온다
        
        Args:
            project_id: 프로젝트 ID
            
        Returns:
            통계 정보 딕셔너리
        """
        total_clips = self.db.query(self.model).filter(
            self.model.project_id == project_id
        ).count()
        
        completed_clips = self.db.query(self.model).filter(
            self.model.project_id == project_id,
            self.model.status == ClipStatus.COMPLETED
        ).count()
        
        avg_score = self.db.query(func.avg(self.model.score)).filter(
            self.model.project_id == project_id,
            self.model.score.isnot(None)
        ).scalar()
        
        total_duration = self.db.query(func.sum(self.model.duration)).filter(
            self.model.project_id == project_id
        ).scalar()
        
        return {
            "total": total_clips,
            "completed": completed_clips,
            "avg_score": float(avg_score) if avg_score else 0.0,
            "total_duration": int(total_duration) if total_duration else 0,
            "completion_rate": (completed_clips / total_clips * 100) if total_clips > 0 else 0
        }
    
    
    
    
