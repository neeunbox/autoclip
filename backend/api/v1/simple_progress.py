"""
간소화된 진행률 API - 스냅샷 조회 인터페이스 제공
"""

from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
import logging

from backend.services.simple_progress import get_multiple_progress_snapshots, get_progress_snapshot

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/simple-progress", tags=["simple-progress"])


@router.get("/snapshot")
def get_progress_snapshots(project_ids: List[str] = Query(..., description="프로젝트 ID 목록")):
    """
    프로젝트 진행률 스냅샷 일괄 조회
    
    Args:
        project_ids: 프로젝트 ID 목록
        
    Returns:
        진행률 스냅샷 목록
    """
    try:
        if not project_ids:
            return []
            
        snapshots = get_multiple_progress_snapshots(project_ids)
        logger.info(f"진행률 스냅샷 조회: 프로젝트 {len(snapshots)}개")
        return snapshots
        
    except Exception as e:
        logger.error(f"진행률 스냅샷 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"진행률 스냅샷 조회 실패: {str(e)}")


@router.get("/snapshot/{project_id}")
def get_single_progress_snapshot(project_id: str):
    """
    단일 프로젝트 진행률 스냅샷 조회
    
    Args:
        project_id: 프로젝트 ID
        
    Returns:
        진행률 스냅샷 데이터
    """
    try:
        snapshot = get_progress_snapshot(project_id)
        if snapshot is None:
            # 기본 상태 반환
            return {
                "project_id": project_id,
                "stage": "INGEST",
                "percent": 0,
                "message": "시작 대기 중",
                "ts": 0
            }
            
        return snapshot
        
    except Exception as e:
        logger.error(f"프로젝트 진행률 스냅샷 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"프로젝트 진행률 스냅샷 조회 실패: {str(e)}")


@router.get("/stages")
def get_available_stages():
    """
    사용 가능한 처리 단계 정보 조회
    
    Returns:
        단계 설정 정보
    """
    from backend.services.simple_progress import STAGES, STAGE_NAMES
    
    stages_info = []
    for stage, weight in STAGES:
        stages_info.append({
            "stage": stage,
            "weight": weight,
            "display_name": STAGE_NAMES.get(stage, stage)
        })
    
    return {
        "stages": stages_info,
        "total_weight": sum(weight for _, weight in STAGES)
    }
