"""
기본 Repository 클래스
범용 데이터 접근 작업을 제공한다
"""

from typing import TypeVar, Generic, Optional, List, Dict, Any, Type
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from ..models.base import BaseModel

# 제네릭 타입을 정의한다
ModelType = TypeVar("ModelType", bound=BaseModel)

class BaseRepository(Generic[ModelType]):
    """
    기본 Repository 클래스. 범용 CRUD 작업을 제공한다
    
    Generic[ModelType]: 제네릭 타입. ModelType은 BaseModel의 하위 클래스여야 한다
    """
    
    def __init__(self, model: Type[ModelType], db: Session):
        """
        Repository를 초기화한다
        
        Args:
            model: 모델 클래스
            db: 데이터베이스 세션
        """
        self.model = model
        self.db = db
    
    def create(self, auto_commit: bool = True, **kwargs) -> ModelType:
        """
        레코드를 생성한다
        
        Args:
            **kwargs: 모델 필드와 값
            
        Returns:
            생성된 모델 인스턴스
        """
        if not auto_commit:
            instance = self.model(**kwargs)
            self.db.add(instance)
            self.db.flush()
            self.db.refresh(instance)
            return instance

        import time
        from backend.core.database import _SQLITE_RETRY_DELAYS, is_transient_sqlite_operational_error

        can_retry = not self.db.in_transaction()
        for delay in (*_SQLITE_RETRY_DELAYS, None):
            instance = self.model(**kwargs)
            self.db.add(instance)
            try:
                self.db.commit()
                self.db.refresh(instance)
                return instance
            except Exception as exc:
                if not can_retry or delay is None or not is_transient_sqlite_operational_error(exc):
                    raise
                self.db.rollback()
                time.sleep(delay)
        raise RuntimeError("unreachable")
    
    def get_by_id(self, id: str) -> Optional[ModelType]:
        """
        ID로 레코드를 가져온다
        
        Args:
            id: 레코드 ID
            
        Returns:
            모델 인스턴스 또는 None
        """
        return self.db.query(self.model).filter(self.model.id == id).first()
    
    def get_all(self, skip: int = 0, limit: int = 100) -> List[ModelType]:
        """
        모든 레코드를 가져온다
        
        Args:
            skip: 건너뛸 레코드 수
            limit: 반환할 레코드 수 제한
            
        Returns:
            모델 인스턴스 목록
        """
        return self.db.query(self.model).offset(skip).limit(limit).all()
    
    def update(self, id: str, auto_commit: bool = True, **kwargs) -> Optional[ModelType]:
        """
        레코드를 갱신한다
        
        Args:
            id: 레코드 ID
            **kwargs: 갱신할 필드와 값
            
        Returns:
            갱신된 모델 인스턴스 또는 None
        """
        instance = self.get_by_id(id)
        if instance:
            for field, value in kwargs.items():
                if hasattr(instance, field):
                    setattr(instance, field, value)
            if auto_commit:
                self.db.commit()
            else:
                self.db.flush()
            self.db.refresh(instance)
        return instance
    
    def delete(self, id: str, auto_commit: bool = True) -> bool:
        """
        레코드를 삭제한다
        
        Args:
            id: 레코드 ID
            
        Returns:
            삭제 성공 여부
        """
        instance = self.get_by_id(id)
        if instance:
            self.db.delete(instance)
            if auto_commit:
                self.db.commit()
            else:
                self.db.flush()
            return True
        return False
    
    def count(self) -> int:
        """
        레코드 총 개수를 가져온다
        
        Returns:
            레코드 총 개수
        """
        return self.db.query(self.model).count()
    
    def exists(self, id: str) -> bool:
        """
        레코드가 존재하는지 확인한다
        
        Args:
            id: 레코드 ID
            
        Returns:
            존재 여부
        """
        return self.db.query(self.model).filter(self.model.id == id).first() is not None
    
    def find_by(self, **kwargs) -> List[ModelType]:
        """
        조건으로 레코드를 찾는다
        
        Args:
            **kwargs: 조회 조건
            
        Returns:
            일치하는 모델 인스턴스 목록
        """
        filters = []
        for field, value in kwargs.items():
            if hasattr(self.model, field):
                filters.append(getattr(self.model, field) == value)
        
        if filters:
            return self.db.query(self.model).filter(and_(*filters)).all()
        return []
    
    
    
    
    
    
