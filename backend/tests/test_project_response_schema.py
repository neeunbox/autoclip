"""ProjectResponse 필수 필드 회귀 테스트

create_project / update_project는 응답을 만들 때 video_path / thumbnail을 넘기지 않으므로,
schema의 Optional 필드에는 default가 있어야 한다. 없으면 Pydantic 검증이 실패해 API가 500을 낸다.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.schemas.project import ProjectResponse


def _minimal_kwargs():
    """backend/api/v1/projects.py의 create_project가 넘기는 필드와 일치시킨다"""
    return {
        "id": "test-project-id",
        "name": "test project",
        "description": None,
        "project_type": "default",
        "status": "pending",
        "source_url": "https://example.com/video",
        "source_file": None,
        "settings": {},
        "created_at": datetime(2026, 9, 7, 0, 0, 0),
        "updated_at": datetime(2026, 9, 7, 0, 0, 0),
        "completed_at": None,
    }


def test_project_response_allows_missing_video_path_and_thumbnail():
    response = ProjectResponse(**_minimal_kwargs())

    assert response.video_path is None
    assert response.thumbnail is None


def test_project_response_still_accepts_video_path_and_thumbnail():
    kwargs = _minimal_kwargs()
    kwargs["video_path"] = "/data/projects/x/raw/input.mp4"
    kwargs["thumbnail"] = "data:image/png;base64,xxx"

    response = ProjectResponse(**kwargs)

    assert response.video_path == "/data/projects/x/raw/input.mp4"
    assert response.thumbnail == "data:image/png;base64,xxx"
