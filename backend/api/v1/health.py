"""
헬스 체크 API 라우트
"""

from fastapi import APIRouter
from datetime import datetime
from typing import Dict, Any

from backend import __version__

router = APIRouter()


@router.get("/")
async def health_check() -> Dict[str, Any]:
    """헬스 체크 엔드포인트."""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": __version__
    }
