"""
컬렉션 모델
영상 컬렉션의 기본 정보와 구성 방식을 정의한다
"""

import enum
from typing import Optional, List
from sqlalchemy import Column, String, Integer, ForeignKey, Enum, JSON, DateTime, Text, Table
from sqlalchemy.orm import relationship
from .base import BaseModel

class CollectionStatus(str, enum.Enum):
    """컬렉션 상태 열거형"""
    CREATED = "created"           # 생성됨
    PROCESSING = "processing"     # 처리 중
    COMPLETED = "completed"       # 완료됨
    ERROR = "error"              # 오류
    DELETED = "deleted"          # 삭제됨

# 클립과 컬렉션의 다대다 관계 테이블
clip_collection = Table(
    'clip_collection',
    BaseModel.metadata,
    Column('clip_id', String(36), ForeignKey('clips.id', ondelete='CASCADE'), primary_key=True),
    Column('collection_id', String(36), ForeignKey('collections.id', ondelete='CASCADE'), primary_key=True),
    Column('order_index', Integer, nullable=False, default=0, comment="컬렉션 내 순서")
)

class Collection(BaseModel):
    """컬렉션 모델"""
    
    __tablename__ = "collections"
    
    # 기본 정보
    name = Column(
        String(255), 
        nullable=False, 
        comment="컬렉션 이름"
    )
    description = Column(
        Text, 
        nullable=True, 
        comment="컬렉션 설명"
    )
    
    # 상태 정보
    status = Column(
        Enum(CollectionStatus), 
        default=CollectionStatus.CREATED,
        nullable=False,
        comment="컬렉션 상태"
    )
    
    # 주제 정보
    theme = Column(
        String(255), 
        nullable=True, 
        comment="컬렉션 주제"
    )
    tags = Column(
        JSON, 
        nullable=True, 
        comment="컬렉션 태그"
    )
    
    # 통계 정보
    total_duration = Column(
        Integer, 
        nullable=True, 
        comment="컬렉션 총 길이(초)"
    )
    clips_count = Column(
        Integer, 
        default=0, 
        comment="클립 수"
    )
    
    # 파일 정보
    video_path = Column(
        String(500), 
        nullable=True, 
        comment="컬렉션 영상 파일 경로"
    )
    thumbnail_path = Column(
        String(500), 
        nullable=True, 
        comment="컬렉션 썸네일 경로"
    )
    
    # 처리 정보
    processing_result = Column(
        JSON, 
        nullable=True, 
        comment="처리 결과 데이터"
    )
    
    # 내보내기 정보
    export_path = Column(
        String(500), 
        nullable=True, 
        comment="컬렉션 내보내기 파일 경로"
    )
    
    # 메타데이터
    collection_metadata = Column(
        JSON, 
        nullable=True, 
        comment="컬렉션 메타데이터(간소화 버전, 전체 데이터는 파일 시스템에 저장)"
    )
    
    # 계산 속성을 추가한다
    @property
    def metadata_file_path(self) -> Optional[str]:
        """전체 메타데이터 파일 경로를 가져온다"""
        if self.collection_metadata and 'metadata_file' in self.collection_metadata:
            return self.collection_metadata['metadata_file']
        return None
    
    @property
    def has_full_content(self) -> bool:
        """전체 내용 파일이 있는지"""
        return self.metadata_file_path is not None
    
    @property
    def clip_ids(self) -> List[str]:
        """클립 ID 목록을 가져온다"""
        if self.collection_metadata and 'clip_ids' in self.collection_metadata:
            return self.collection_metadata['clip_ids']
        return []
    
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
        back_populates="collections"
    )
    clips = relationship(
        "Clip", 
        secondary=clip_collection,
        back_populates="collections",
        lazy="dynamic"
    )
    
    def __repr__(self):
        return f"<Collection(id={self.id}, name='{self.name}', clips_count={self.clips_count})>"
    
    @property
    def is_processing(self):
        """처리 중인지"""
        return self.status == CollectionStatus.PROCESSING
    
    @property
    def is_completed(self):
        """완료되었는지"""
        return self.status == CollectionStatus.COMPLETED
    
    @property
    def has_error(self):
        """오류가 있는지"""
        return self.status == CollectionStatus.ERROR
    
    def add_clip(self, clip, order_index=None):
        """클립을 컬렉션에 추가한다"""
        if order_index is None:
            order_index = self.clips_count
        
        # 연관 테이블을 사용해 클립을 추가한다
        stmt = clip_collection.insert().values(
            clip_id=clip.id,
            collection_id=self.id,
            order_index=order_index
        )
        # 여기서는 데이터베이스 세션 안에서 실행해야 한다
        self.clips_count += 1
        return stmt
    
    def remove_clip(self, clip):
        """컬렉션에서 클립을 제거한다"""
        stmt = clip_collection.delete().where(
            clip_collection.c.clip_id == clip.id,
            clip_collection.c.collection_id == self.id
        )
        current_count = int(self.clips_count) if self.clips_count else 0
        self.clips_count = max(0, current_count - 1)
        return stmt
    
    def calculate_total_duration(self):
        """컬렉션 총 길이를 계산한다"""
        total = 0
        for clip in self.clips:
            if clip.duration:
                total += clip.duration
        self.total_duration = total
        return total