"""
통합 경로 관리 도구
프로젝트에서 경로 구성이 일관되지 않은 문제를 해결한다
"""

import os
from pathlib import Path
from typing import Optional

DESKTOP_TRUE_VALUES = {"1", "true", "yes", "on"}


def is_desktop_mode() -> bool:
    """현재 데스크톱 실행 모드인지 판단한다"""
    return (
        os.getenv("AUTOCLIP_DESKTOP_MODE", "").lower() in DESKTOP_TRUE_VALUES
        or os.getenv("AUTOCLIP_MODE", "").lower() == "desktop"
    )

def get_project_root() -> Path:
    """
    프로젝트 루트 디렉터리를 가져온다
    backend 디렉터리에서 위로 올라가며 frontend와 backend를 모두 포함한 디렉터리를 찾는다
    """
    current_path = Path(__file__).parent  # backend/core/
    
    # 위로 올라가며 프로젝트 루트 디렉터리를 찾는다
    while current_path.parent != current_path:  # 루트 디렉터리에 도달하지 않음
        if (current_path.parent / "frontend").exists() and (current_path.parent / "backend").exists():
            return current_path.parent
        current_path = current_path.parent
    
    # 찾지 못하면 기본 경로를 사용한다
    return Path(__file__).parent.parent.parent

def get_data_directory() -> Path:
    """데이터 디렉터리를 가져온다"""
    configured_data_dir = os.getenv("AUTOCLIP_DATA_DIR")
    if configured_data_dir:
        data_dir = Path(configured_data_dir).expanduser()
    elif is_desktop_mode():
        app_dir = os.getenv("AUTOCLIP_APP_DIR", "~/Library/Application Support/AutoClip")
        data_dir = Path(app_dir).expanduser()
    else:
        # 항상 프로젝트 루트 아래의 data 디렉터리를 사용하며, config.py와 일치시킨다
        data_dir = get_project_root() / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir

def get_projects_directory() -> Path:
    """프로젝트 디렉터리를 가져온다"""
    projects_dir = get_data_directory() / "projects"
    projects_dir.mkdir(parents=True, exist_ok=True)
    return projects_dir

def get_output_directory() -> Path:
    """출력 디렉터리를 가져온다"""
    output_dir = get_data_directory() / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir

def get_project_directory(project_id: str) -> Path:
    """프로젝트 디렉터리를 가져온다"""
    project_dir = get_projects_directory() / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    return project_dir

def get_project_raw_directory(project_id: str) -> Path:
    """프로젝트 원본 파일 디렉터리를 가져온다"""
    raw_dir = get_project_directory(project_id) / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    return raw_dir





def get_settings_file_path() -> Path:
    """설정 파일 경로를 가져온다"""
    return get_data_directory() / "settings.json"

def get_uploads_directory() -> Path:
    """업로드 디렉터리를 가져온다"""
    uploads_dir = get_data_directory() / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    return uploads_dir

def get_temp_directory() -> Path:
    """임시 디렉터리를 가져온다"""
    temp_dir = get_data_directory() / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    return temp_dir







def get_log_file_path() -> Path:
    """로그 파일 경로를 가져온다"""
    configured_log_file = os.getenv("LOG_FILE")
    if configured_log_file:
        log_file = Path(configured_log_file).expanduser()
        log_file.parent.mkdir(parents=True, exist_ok=True)
        return log_file
    if is_desktop_mode() or os.getenv("AUTOCLIP_DATA_DIR"):
        logs_dir = get_data_directory() / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        return logs_dir / "backend.log"
    return get_project_root() / "backend.log"

def get_cache_directory() -> Path:
    """캐시 디렉터리를 가져온다"""
    cache_dir = get_data_directory() / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def cleanup_temp_files(max_age_hours: int = 24):
    """임시 파일을 정리한다"""
    import time
    temp_dir = get_temp_directory()
    current_time = time.time()
    
    for file_path in temp_dir.iterdir():
        if file_path.is_file():
            file_age = current_time - file_path.stat().st_mtime
            if file_age > (max_age_hours * 3600):
                try:
                    file_path.unlink()
                except Exception as e:
                    print(f"임시 파일 정리 실패: {file_path}, 오류: {e}")

