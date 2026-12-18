"""
기본 모델 정의
모든 모델의 기반 클래스와 믹스인 클래스를 포함한다
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, MetaData
from sqlalchemy.orm import declarative_base
from sqlalchemy.dialects.postgresql import UUID

# MetaData 인스턴스를 생성하여 테이블이 중복 정의되지 않도록 한다
metadata = MetaData()

# 기반 클래스를 생성한다
Base = declarative_base(metadata=metadata)

def get_utc_now():
    """현재 UTC 시간을 가져온다"""
    return datetime.now(timezone.utc)

class TimestampMixin:
    """타임스탬프 믹스인 클래스. 모델에 생성 및 갱신 시간을 추가한다"""
    
    created_at = Column(
        DateTime(timezone=True), 
        default=get_utc_now, 
        nullable=False,
        comment="생성 시간"
    )
    updated_at = Column(
        DateTime(timezone=True), 
        default=get_utc_now, 
        onupdate=get_utc_now, 
        nullable=False,
        comment="갱신 시간"
    )

def generate_uuid():
    """UUID 문자열을 생성한다"""
    return str(uuid.uuid4())

class BaseModel(Base, TimestampMixin):
    """기본 모델 클래스. 공통 필드를 포함한다"""
    
    __abstract__ = True
    
    id = Column(
        String(36), 
        primary_key=True, 
        default=generate_uuid,
        index=True,
        comment="기본 키 ID"
    )
    
    def __repr__(self):
        """모델의 문자열 표현"""
        return f"<{self.__class__.__name__}(id={self.id})>"
    
    def to_dict(self):
        """딕셔너리로 변환한다"""
        return {
            column.name: getattr(self, column.name)
            for column in self.__table__.columns
        }
    
    def update_from_dict(self, data: dict):
        """딕셔너리로 모델을 갱신한다"""
        for key, value in data.items():
            if hasattr(self, key) and key != 'id':
                setattr(self, key, value)
        return self 