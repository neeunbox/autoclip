"""
작업 모델
백그라운드 작업의 기본 정보와 실행 상태를 정의한다
"""

import enum
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, ForeignKey, Enum, JSON, DateTime, Text
from sqlalchemy.orm import relationship
from .base import BaseModel, TimestampMixin

class TaskStatus(str, enum.Enum):
    """작업 상태 열거형"""
    PENDING = "pending"           # 대기 중
    RUNNING = "running"           # 실행 중
    COMPLETED = "completed"       # 완료됨
    FAILED = "failed"            # 실패
    CANCELLED = "cancelled"      # 취소됨

class TaskType(str, enum.Enum):
    """작업 유형 열거형"""
    VIDEO_PROCESSING = "video_processing"    # 영상 처리
    CLIP_GENERATION = "clip_generation"      # 클립 생성
    COLLECTION_CREATION = "collection_creation"  # 컬렉션 생성
    EXPORT = "export"                        # 내보내기
    CLEANUP = "cleanup"                      # 정리

class Task(BaseModel, TimestampMixin):
    """작업 모델"""
    
    __tablename__ = "tasks"
    
    # 기본 정보
    name = Column(
        String(255), 
        nullable=False, 
        comment="작업 이름"
    )
    description = Column(
        Text, 
        nullable=True, 
        comment="작업 설명"
    )
    
    # 상태 정보
    status = Column(
        Enum(TaskStatus), 
        default=TaskStatus.PENDING,
        nullable=False,
        comment="작업 상태"
    )
    task_type = Column(
        Enum(TaskType), 
        nullable=False,
        comment="작업 유형"
    )
    
    # 진행 정보
    progress = Column(Float, default=0.0, comment="진행률(%)")
    current_step = Column(
        String(100), 
        nullable=True, 
        comment="현재 단계"
    )
    total_steps = Column(
        Integer, 
        default=1,
        comment="전체 단계 수"
    )
    priority = Column(
        Integer, 
        default=0,
        comment="작업 우선순위"
    )
    
    # 실행 정보
    started_at = Column(
        DateTime, 
        nullable=True, 
        comment="시작 시간"
    )
    completed_at = Column(
        DateTime, 
        nullable=True, 
        comment="완료 시간"
    )
    error_message = Column(
        Text, 
        nullable=True, 
        comment="오류 정보"
    )
    
    # Celery 작업 정보
    celery_task_id = Column(
        String(255), 
        nullable=True, 
        comment="Celery 작업 ID"
    )
    
    # 설정 정보
    task_config = Column(
        JSON, 
        nullable=True, 
        comment="작업 설정"
    )
    result_data = Column(
        JSON, 
        nullable=True, 
        comment="결과 데이터"
    )
    task_metadata = Column(
        JSON, 
        nullable=True, 
        comment="작업 메타데이터"
    )
    
    # 연관 관계
    project_id = Column(
        String(36), 
        ForeignKey("projects.id"),
        nullable=False,
        comment="연관 프로젝트 ID"
    )
    project = relationship(
        "Project", 
        back_populates="tasks"
    )
    
    def __repr__(self):
        return f"<Task(id={self.id}, name='{self.name}', status={self.status})>"
    
    @property
    def is_running(self):
        """실행 중인지"""
        return self.status == TaskStatus.RUNNING
    
    @property
    def is_completed(self):
        """완료되었는지"""
        return self.status == TaskStatus.COMPLETED
    
    @property
    def has_error(self):
        """오류가 있는지"""
        return self.status == TaskStatus.FAILED
    
    @property
    def duration(self):
        """작업 지속 시간(초)"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        elif self.started_at:
            return (datetime.utcnow() - self.started_at).total_seconds()
        return 0
    
    def start(self):
        """작업을 시작한다"""
        self.status = TaskStatus.RUNNING
        self.started_at = datetime.utcnow()
        self.progress = 0.0
    
    def complete(self, result_data=None):
        """작업을 완료한다"""
        self.status = TaskStatus.COMPLETED
        self.completed_at = datetime.utcnow()
        self.progress = 100.0
        if result_data:
            self.result_data = result_data
    
    def fail(self, error_message):
        """작업 실패 처리"""
        self.status = TaskStatus.FAILED
        self.completed_at = datetime.utcnow()
        self.error_message = error_message
    
    def cancel(self):
        """작업을 취소한다"""
        self.status = TaskStatus.CANCELLED
        self.completed_at = datetime.utcnow()
    
    def update_progress(self, progress, current_step=None):
        """진행률을 갱신한다"""
        self.progress = min(100.0, max(0.0, progress))
        if current_step:
            self.current_step = current_step
    
    def is_completed(self):
        """완료되었는지 확인한다"""
        return self.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]
    
    def is_running(self):
        """실행 중인지 확인한다"""
        return self.status == TaskStatus.RUNNING
    
    def is_pending(self):
        """대기 중인지 확인한다"""
        return self.status == TaskStatus.PENDING
    
    def get_duration(self):
        """작업 지속 시간을 가져온다"""
        if not self.started_at:
            return None
        
        end_time = self.completed_at or datetime.utcnow()
        return (end_time - self.started_at).total_seconds()
    
    def to_dict(self):
        """딕셔너리로 변환한다"""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "task_type": self.task_type,
            "status": self.status,
            "project_id": self.project_id,
            "step": self.current_step,
            "total_steps": self.total_steps,
            "progress": self.progress,
            "result": self.result_data,
            "error_message": self.error_message,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "config": self.task_config,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
