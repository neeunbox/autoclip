"""
데이터 접근 계층 패키지
Repository 패턴을 구현하여 통합 데이터 접근 인터페이스를 제공한다
"""
from .base import BaseRepository

__all__ = [
    "BaseRepository",
]