"""
클립 모델
영상 클립의 기본 정보와 상태를 정의한다
"""

import enum
from typing import Optional
from sqlalchemy import Column, String, Integer, Float, ForeignKey, Enum, JSON, DateTime, Text
from sqlalchemy.orm import relationship
from .base import BaseModel

class ClipStatus(str, enum.Enum):
    """클립 상태 열거형"""
    PENDING = "pending"           # 대기 중
    PROCESSING = "processing"     # 처리 중
    COMPLETED = "completed"       # 완료됨
    FAILED = "failed"            # 실패

class Clip(BaseModel):
    """클립 모델"""
    
    __tablename__ = "clips"
    
    # 기본 정보
    title = Column(
        String(255), 
        nullable=False, 
        comment="클립 제목"
    )
    description = Column(
        Text, 
        nullable=True, 
        comment="클립 설명"
    )
    
    # 상태 정보
    status = Column(
        Enum(ClipStatus), 
        default=ClipStatus.PENDING,
        nullable=False,
        comment="클립 상태"
    )
    
    # 시간 정보
    start_time = Column(
        Integer, 
        nullable=False, 
        comment="시작 시간(초)"
    )
    end_time = Column(
        Integer, 
        nullable=False, 
        comment="종료 시간(초)"
    )
    duration = Column(
        Integer, 
        nullable=False, 
        comment="클립 길이(초)"
    )
    
    # 점수 정보
    score = Column(
        Float, 
        nullable=True, 
        comment="클립 점수"
    )
    recommendation_reason = Column(
        Text, 
        nullable=True, 
        comment="추천 이유"
    )
    
    # 파일 정보
    video_path = Column(
        String(500), 
        nullable=True, 
        comment="클립 영상 파일 경로"
    )
    thumbnail_path = Column(
        String(500), 
        nullable=True, 
        comment="썸네일 파일 경로"
    )
    
    # 처리 정보
    processing_step = Column(
        Integer, 
        nullable=True, 
        comment="처리 단계(1-6)"
    )
    
    # 태그와 메타데이터
    tags = Column(
        JSON, 
        nullable=True, 
        comment="클립 태그"
    )
    clip_metadata = Column(
        JSON, 
        nullable=True, 
        comment="클립 메타데이터(간소화 버전, 전체 데이터는 파일 시스템에 저장)"
    )
    
    # 계산 속성을 추가한다
    @property
    def metadata_file_path(self) -> Optional[str]:
        """전체 메타데이터 파일 경로를 가져온다"""
        if self.clip_metadata and 'metadata_file' in self.clip_metadata:
            return self.clip_metadata['metadata_file']
        return None
    
    @property
    def has_full_content(self) -> bool:
        """전체 내용 파일이 있는지"""
        return self.metadata_file_path is not None
    
    # 외래 키 연관
    project_id = Column(
        String(36), 
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        comment="소속 프로젝트 ID"
    )
    
    # 연관 관계
    project = relationship(
        "Project", 
        back_populates="clips"
    )
    collections = relationship(
        "Collection", 
        secondary="clip_collection",
        back_populates="clips"
    )
    
    def __repr__(self):
        return f"<Clip(id={self.id}, title='{self.title}', duration={self.duration}s)>"
    
    @property
    def is_processing(self):
        """처리 중인지"""
        return self.status == ClipStatus.PROCESSING
    
    @property
    def is_completed(self):
        """완료되었는지"""
        return self.status == ClipStatus.COMPLETED
    
    @property
    def has_error(self):
        """오류가 있는지"""
        return self.status == ClipStatus.FAILED
    
    def get_time_range(self) -> str:
        """시간 범위 문자열을 가져온다"""
        try:
            start_time = int(self.start_time) if self.start_time else 0
            end_time = int(self.end_time) if self.end_time else 0
            start_min, start_sec = divmod(start_time, 60)
            end_min, end_sec = divmod(end_time, 60)
            return f"{start_min:02d}:{start_sec:02d} - {end_min:02d}:{end_sec:02d}"
        except (TypeError, ValueError):
            return "00:00 - 00:00"
    
    def calculate_duration(self):
        """클립 길이를 계산한다"""
        self.duration = self.end_time - self.start_time
        return self.duration