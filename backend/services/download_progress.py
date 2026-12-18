"""원본 영상 다운로드 진행률을 프로젝트의 processing_config에 기록합니다.

SQLAlchemy의 JSON 컬럼은 제자리 ``dict.update()``를 감지하지 못합니다. YouTube / Bilibili 다운로드가
그래서 프로젝트 생성 때 기록된 0%에 계속 머물렀습니다. 프로젝트 카드는 처음 렌더링할 때 다운로드 필드가 없는
pending을 5%로 그리므로, 진행률 막대가 이 초기값을 기억하면 계속 약 5%로 표시됩니다.
"""

from typing import Any, Dict, Optional

from sqlalchemy.orm.attributes import flag_modified


def merge_processing_config(current: Optional[dict], updates: Dict[str, Any]) -> dict:
    """새 dict를 반환합니다. download_status, youtube_info 등 기존 필드는 유지합니다."""
    merged = dict(current or {})
    merged.update(updates)
    return merged


def save_processing_config(project, updates: Dict[str, Any]) -> dict:
    """새 dict를 할당해 이번 커밋에서 다운로드 진행률이 보이게 합니다."""
    merged = merge_processing_config(getattr(project, "processing_config", None), updates)
    project.processing_config = merged
    flag_modified(project, "processing_config")
    return merged
