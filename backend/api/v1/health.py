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


@router.get("/video-categories")
async def get_video_categories() -> Dict[str, Any]:
    """영상 분류 설정을 가져옵니다."""
    return {
        "categories": [
            {
                "value": "knowledge",
                "name": "교육·과학",
                "description": "과학, 기술, 역사, 문화 등 지식 콘텐츠",
                "icon": "book",
                "color": "#1890ff"
            },
            {
                "value": "entertainment", 
                "name": "엔터테인먼트",
                "description": "게임, 음악, 영화, 예능 등 엔터테인먼트 콘텐츠",
                "icon": "play-circle",
                "color": "#52c41a"
            },
            {
                "value": "experience",
                "name": "생활 경험",
                "description": "생활 팁, 음식, 여행, 수공예 등 실용 콘텐츠",
                "icon": "heart",
                "color": "#fa8c16"
            },
            {
                "value": "opinion",
                "name": "의견·논평",
                "description": "시사 논평, 의견 공유, 사회 이슈 등",
                "icon": "message",
                "color": "#722ed1"
            },
            {
                "value": "business",
                "name": "경제·금융",
                "description": "비즈니스 분석, 경제 정보, 투자·재테크 등",
                "icon": "dollar",
                "color": "#13c2c2"
            },
            {
                "value": "speech",
                "name": "강연·인터뷰",
                "description": "강연, 인터뷰, 대화 등 구어체 콘텐츠",
                "icon": "sound",
                "color": "#eb2f96"
            }
        ],
        "default_category": "knowledge"
    } 