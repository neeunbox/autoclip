"""
프로젝트 모델
프로젝트의 기본 정보와 상태를 정의한다
"""

import enum
from typing import Optional
from sqlalchemy import Column, String, Text, JSON, Integer, DateTime
from sqlalchemy.orm import relationship
from .base import BaseModel
from .lenient_enum import LenientEnum

class ProjectStatus(str, enum.Enum):
    """프로젝트 상태 열거형"""
    PENDING = "pending"           # 대기 중
    PROCESSING = "processing"     # 처리 중
    COMPLETED = "completed"       # 완료됨
    FAILED = "failed"            # 실패

class ProjectType(str, enum.Enum):
    """프로젝트 유형 열거형"""
    DEFAULT = "default"           # 기본
    KNOWLEDGE = "knowledge"       # 지식 교양
    BUSINESS = "business"         # 비즈니스 경제
    OPINION = "opinion"          # 의견 논평
    EXPERIENCE = "experience"    # 경험 공유
    SPEECH = "speech"            # 강연 토크쇼
    CONTENT_REVIEW = "content_review"  # 콘텐츠 해설
    ENTERTAINMENT = "entertainment"    # 엔터테인먼트 콘텐츠

class Project(BaseModel):
    """프로젝트 모델"""
    
    __tablename__ = "projects"
    
    # 기본 정보
    name = Column(
        String(255), 
        nullable=False, 
        comment="프로젝트 이름"
    )
    description = Column(
        Text, 
        nullable=True, 
        comment="프로젝트 설명"
    )
    
    # 상태 정보. LenientEnum: DB에 남은 이전 값(예: 삭제된 cancelled) 때문에 목록 페이지 전체가 실패해서는 안 된다.
    status = Column(
        LenientEnum(ProjectStatus, fallback=ProjectStatus.FAILED),
        default=ProjectStatus.PENDING,
        nullable=False,
        comment="프로젝트 상태"
    )
    
    # 프로젝트 유형
    project_type = Column(
        LenientEnum(ProjectType, fallback=ProjectType.DEFAULT),
        default=ProjectType.DEFAULT,
        nullable=False,
        comment="프로젝트 유형"
    )
    video_path = Column(
        String(500), 
        nullable=True, 
        comment="영상 파일 경로"
    )
    subtitle_path = Column(
        String(500), 
        nullable=True, 
        comment="자막 파일 경로"
    )
    video_duration = Column(
        Integer, 
        nullable=True, 
        comment="영상 길이(초)"
    )
    thumbnail = Column(
        Text, 
        nullable=True, 
        comment="프로젝트 썸네일(base64 인코딩)"
    )
    
    # 처리 설정
    processing_config = Column(
        JSON, 
        nullable=True, 
        comment="처리 설정 파라미터"
    )
    
    # 메타데이터
    project_metadata = Column(
        JSON, 
        nullable=True, 
        comment="프로젝트 메타데이터(간소화 버전, 전체 데이터는 파일 시스템에 저장)"
    )
    
    # 계산 속성을 추가한다
    @property
    def storage_initialized(self) -> bool:
        """스토리지 서비스가 초기화되었는지"""
        if self.project_metadata and 'storage_service_initialized' in self.project_metadata:
            return self.project_metadata['storage_service_initialized']
        return False
    
    @property
    def has_video_file(self) -> bool:
        """영상 파일이 있는지"""
        return self.video_path is not None
    
    @property
    def has_subtitle_file(self) -> bool:
        """자막 파일이 있는지"""
        return self.subtitle_path is not None
    
    # 완료 시간
    completed_at = Column(
        DateTime, 
        nullable=True, 
        comment="프로젝트 완료 시간"
    )
    
    # 연관 관계
    clips = relationship(
        "Clip", 
        back_populates="project",
        cascade="all, delete-orphan"
    )
    collections = relationship(
        "Collection", 
        back_populates="project",
        cascade="all, delete-orphan"
    )
    tasks = relationship(
        "Task", 
        back_populates="project",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<Project(id={self.id}, name='{self.name}', status={self.status})>"
    
    @property
    def clips_count(self):
        """클립 수를 가져온다"""
        return len(self.clips) if self.clips else 0
    
    @property
    def collections_count(self):
        """컬렉션 수를 가져온다"""
        return len(self.collections) if self.collections else 0
    
    @property
    def is_processing(self):
        """처리 중인지"""
        return self.status == ProjectStatus.PROCESSING
    
    @property
    def is_completed(self):
        """완료되었는지"""
        return self.status == ProjectStatus.COMPLETED
    
    @property
    def has_error(self):
        """오류가 있는지"""
        return self.status == ProjectStatus.FAILED