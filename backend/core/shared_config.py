"""
설정 파일 - API 키, 파일 경로 등 설정 정보를 관리한다
새로운 설정 관리 시스템과 하위 호환을 지원한다
"""
import os
import json
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from pydantic import BaseModel, validator
from enum import Enum

from . import path_utils

# 영상 분류 열거형
class VideoCategory(str, Enum):
    DEFAULT = "default"
    KNOWLEDGE = "knowledge"
    BUSINESS = "business"
    OPINION = "opinion"
    EXPERIENCE = "experience"
    SPEECH = "speech"
    CONTENT_REVIEW = "content_review"
    ENTERTAINMENT = "entertainment"

# 영상 분류 설정
VIDEO_CATEGORIES_CONFIG = {
    VideoCategory.DEFAULT: {
        "name": "기본값",
        "description": "일반 영상 콘텐츠, 대부분의 상황에 적합",
        "icon": "🎬",
        "color": "#4facfe"
    },
    VideoCategory.KNOWLEDGE: {
        "name": "교육·과학",
        "description": "교육, 과학, 기술 공유 등 지식 콘텐츠",
        "icon": "📚",
        "color": "#52c41a"
    },
    VideoCategory.BUSINESS: {
        "name": "경제·금융",
        "description": "사업 분석, 경제 소식, 투자 등",
        "icon": "💼",
        "color": "#faad14"
    },
    VideoCategory.OPINION: {
        "name": "의견·논평",
        "description": "의견, 논평, 토론 등",
        "icon": "💭",
        "color": "#722ed1"
    },
    VideoCategory.EXPERIENCE: {
        "name": "경험 공유",
        "description": "생활 경험, 기술 공유, 실용 팁 등",
        "icon": "🌟",
        "color": "#13c2c2"
    },
    VideoCategory.SPEECH: {
        "name": "강연·토크쇼",
        "description": "강연, 토크쇼, 인터뷰 등 말하기 콘텐츠",
        "icon": "🎤",
        "color": "#eb2f96"
    },
    VideoCategory.CONTENT_REVIEW: {
        "name": "해설",
        "description": "영화·게임 해설, 작품 분석 등",
        "icon": "🎭",
        "color": "#f5222d"
    },
    VideoCategory.ENTERTAINMENT: {
        "name": "엔터테인먼트",
        "description": "예능, 공연 등 가벼운 콘텐츠",
        "icon": "🎪",
        "color": "#fa8c16"
    }
}

# 프로젝트 루트 디렉터리
PROJECT_ROOT = path_utils.get_project_root()

# 입력 파일 경로
INPUT_DIR = PROJECT_ROOT / "input"
INPUT_VIDEO = INPUT_DIR / "input.mp4"
INPUT_SRT = INPUT_DIR / "input.srt"
INPUT_TXT = INPUT_DIR / "input.txt"

# 출력 디렉터리
DATA_DIR = path_utils.get_data_directory()
OUTPUT_DIR = path_utils.get_output_directory()
CLIPS_DIR = OUTPUT_DIR / "clips"
COLLECTIONS_DIR = OUTPUT_DIR / "collections"
METADATA_DIR = OUTPUT_DIR / "metadata"

# Prompt 파일 경로
PROMPT_DIR = Path(__file__).parent.parent / "prompt"
PROMPT_FILES = {
    "outline": PROMPT_DIR / "outline.txt",
    "timeline": PROMPT_DIR / "timeline.txt", 
    "recommendation": PROMPT_DIR / "recommendation.txt",
    "title": PROMPT_DIR / "title.txt",
    "clustering": PROMPT_DIR / "clustering.txt",
    "collection_title": PROMPT_DIR / "collection_title.txt"
}

# API 설정
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
MODEL_NAME = "qwen-plus"  # 통의천문 모델 이름

# 음성 인식 설정
SPEECH_RECOGNITION_METHOD = os.getenv("SPEECH_RECOGNITION_METHOD", "whisper_local")
SPEECH_RECOGNITION_LANGUAGE = os.getenv("SPEECH_RECOGNITION_LANGUAGE", "auto")
SPEECH_RECOGNITION_MODEL = os.getenv("SPEECH_RECOGNITION_MODEL", "base")
SPEECH_RECOGNITION_TIMEOUT = int(os.getenv("SPEECH_RECOGNITION_TIMEOUT", "1000"))

# 처리 파라미터
CHUNK_SIZE = 5000  # 텍스트 분할 크기
MIN_SCORE_THRESHOLD = 0.7  # 최저 점수 임계값
MAX_CLIPS_PER_COLLECTION = 5  # 컬렉션당 최대 클립 수

# 추가: 토픽 추출 제어 파라미터
MIN_TOPIC_DURATION_MINUTES = 2  # 토픽 최소 길이(분)
MAX_TOPIC_DURATION_MINUTES = 12  # 토픽 최대 길이(분)
TARGET_TOPIC_DURATION_MINUTES = 5  # 토픽 목표 길이(분)
MIN_TOPICS_PER_CHUNK = 3  # 텍스트 블록당 최소 토픽 수
MAX_TOPICS_PER_CHUNK = 8  # 텍스트 블록당 최대 토픽 수

# 출력 디렉터리가 존재하도록 보장한다
for dir_path in [CLIPS_DIR, COLLECTIONS_DIR, METADATA_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)

# 새로운 설정 관리 시스템
class Settings(BaseModel):
    """시스템 설정"""
    dashscope_api_key: Optional[str] = ""
    model_name: str = "qwen-plus"
    chunk_size: int = 5000
    min_score_threshold: float = 0.7
    max_clips_per_collection: int = 5
    max_retries: int = 3
    timeout_seconds: int = 30
    # 토픽 추출 제어 파라미터 추가
    min_topic_duration_minutes: int = 2
    max_topic_duration_minutes: int = 12
    target_topic_duration_minutes: int = 5
    min_topics_per_chunk: int = 3
    max_topics_per_chunk: int = 8
    # 음성 인식 설정
    speech_recognition_method: str = "whisper_local"
    speech_recognition_language: str = "auto"
    speech_recognition_model: str = "base"
    speech_recognition_timeout: int = 1000
    # Bilibili 업로드 설정 (bilitool 관련 기능 제거됨)
    # bilibili_auto_upload: bool = False
    # bilibili_default_tid: int = 21  # 기본 파티션: 일상
    # bilibili_max_concurrent_uploads: int = 3
    # bilibili_upload_timeout_minutes: int = 30
    # bilibili_auto_generate_tags: bool = True
    # bilibili_tag_limit: int = 12
    
    @validator('min_score_threshold')
    def validate_score_threshold(cls, v):
        if not 0 <= v <= 1:
            raise ValueError('점수 임계값은 0~1 사이여야 합니다')
        return v
    
    @validator('chunk_size')
    def validate_chunk_size(cls, v):
        if v <= 0:
            raise ValueError('분할 크기는 0보다 커야 합니다')
        return v

@dataclass
class APIConfig:
    """API 설정"""
    model_name: str = "qwen-plus"
    api_key: Optional[str] = None
    base_url: str = "https://dashscope.aliyuncs.com"
    max_tokens: int = 4096

@dataclass
class ProcessingConfig:
    """처리 설정"""
    chunk_size: int = 5000
    min_score_threshold: float = 0.7
    max_clips_per_collection: int = 5
    max_retries: int = 3
    timeout_seconds: int = 30

# @dataclass
# class BilibiliConfig:
#     """Bilibili 업로드 설정 (bilitool 관련 기능 제거됨)"""
#     auto_upload: bool = False
#     default_tid: int = 21  # 기본 파티션: 일상
#     max_concurrent_uploads: int = 3
#     upload_timeout_minutes: int = 30
#     auto_generate_tags: bool = True
#     tag_limit: int = 12

@dataclass
class PathConfig:
    """경로 설정"""
    project_root: Path = field(default_factory=lambda: PROJECT_ROOT)
    data_dir: Path = field(default_factory=path_utils.get_data_directory)
    uploads_dir: Path = field(default_factory=path_utils.get_uploads_directory)
    output_dir: Path = field(default_factory=path_utils.get_output_directory)
    prompt_dir: Path = field(default_factory=lambda: Path(__file__).parent.parent / "prompt")
    temp_dir: Path = field(default_factory=path_utils.get_temp_directory)

class ConfigManager:
    """설정 관리자"""
    
    def __init__(self):
        self.settings = Settings()
        self._load_settings()
        self._setup_prompt_files()
    
    def _load_settings(self):
        """설정을 불러온다"""
        # 환경 변수에서 불러온다
        if os.getenv("DASHSCOPE_API_KEY"):
            self.settings.dashscope_api_key = os.getenv("DASHSCOPE_API_KEY")
        
        # 설정 파일에서 불러온다
        config_file = path_utils.get_settings_file_path()
        if config_file.exists():
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                    for key, value in config_data.items():
                        if hasattr(self.settings, key):
                            setattr(self.settings, key, value)
            except Exception as e:
                print(f"설정 파일 불러오기 실패: {e}")
    
    def _setup_prompt_files(self):
        """프롬프트 파일을 설정한다"""
        self.prompt_files = PROMPT_FILES.copy()
        
        # 프롬프트 디렉터리가 존재하도록 보장한다
        PROMPT_DIR.mkdir(parents=True, exist_ok=True)
        
        # 기본 프롬프트 파일을 생성한다
        default_prompts = {
            "outline.txt": "다음 영상 내용을 분석하여 주요 화제와 구조를 추출해 주세요:\n\n{content}",
            "timeline.txt": "다음 화제의 구체적인 시간 구간을 찾아 주세요:\n\n{content}",
            "recommendation.txt": "다음 내용의 품질과 추천도를 평가해 주세요:\n\n{content}",
            "title.txt": "다음 내용에 대해 시선을 끄는 제목을 만들어 주세요:\n\n{content}",
            "clustering.txt": "다음 화제를 주제별로 묶어 주세요:\n\n{content}"
        }
        
        for filename, content in default_prompts.items():
            file_path = PROMPT_DIR / filename
            if not file_path.exists():
                try:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(content)
                except Exception as e:
                    print(f"프롬프트 파일 생성 실패 {filename}: {e}")
    
    def get_api_config(self) -> APIConfig:
        """API 설정을 가져온다"""
        return APIConfig(
            model_name=self.settings.model_name,
            api_key=self.settings.dashscope_api_key
        )
    
    def get_processing_config(self) -> ProcessingConfig:
        """처리 설정을 가져온다"""
        return ProcessingConfig(
            chunk_size=self.settings.chunk_size,
            min_score_threshold=self.settings.min_score_threshold,
            max_clips_per_collection=self.settings.max_clips_per_collection,
            max_retries=self.settings.max_retries,
            timeout_seconds=self.settings.timeout_seconds
        )
    
    def get_path_config(self) -> PathConfig:
        """경로 설정을 가져온다"""
        return PathConfig()
    
    # def get_bilibili_config(self) -> BilibiliConfig:
    #     """Bilibili 업로드 설정을 가져온다 (bilitool 관련 기능 제거됨)"""
    #     return BilibiliConfig(
    #         auto_upload=self.settings.bilibili_auto_upload,
    #         default_tid=self.settings.bilibili_default_tid,
    #         max_concurrent_uploads=self.settings.bilibili_max_concurrent_uploads,
    #         upload_timeout_minutes=self.settings.bilibili_upload_timeout_minutes,
    #         auto_generate_tags=self.settings.bilibili_auto_generate_tags,
    #         tag_limit=self.settings.bilibili_tag_limit
    #     )
    
    def ensure_project_directories(self, project_id: str):
        """프로젝트 디렉터리 구조가 존재하도록 보장한다"""
        paths = self.get_project_paths(project_id)
        
        for path in paths.values():
            if isinstance(path, Path):
                path.mkdir(parents=True, exist_ok=True)
    
    def get_project_paths(self, project_id: str) -> Dict[str, Path]:
        """프로젝트 경로 설정을 가져온다"""
        data_dir = self.get_path_config().data_dir
        projects_dir = data_dir / "projects"
        project_base = projects_dir / project_id
        
        return {
            "project_base": project_base,
            "input_dir": project_base / "raw",  # raw 디렉터리로 변경
            "output_dir": project_base / "output",
            "clips_dir": project_base / "output" / "clips",
            "collections_dir": project_base / "output" / "collections",
            "metadata_dir": project_base / "output" / "metadata",
            "logs_dir": project_base / "logs",
            "temp_dir": project_base / "temp"
        }
    
    
    def update_settings(self, **kwargs):
        """설정을 업데이트한다"""
        for key, value in kwargs.items():
            if hasattr(self.settings, key):
                setattr(self.settings, key, value)
        
        self._save_settings()
    
    def _save_settings(self):
        """설정을 파일에 저장한다"""
        config_file = path_utils.get_settings_file_path()
        config_file.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(self.settings.dict(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"설정 파일 저장 실패: {e}")
    
    def export_config(self) -> Dict[str, Any]:
        """설정을 내보낸다"""
        return {
            "api_config": {
                "model_name": self.settings.model_name,
                "api_key": self.settings.dashscope_api_key[:8] + "..." if self.settings.dashscope_api_key else None
            },
            "processing_config": {
                "chunk_size": self.settings.chunk_size,
                "min_score_threshold": self.settings.min_score_threshold,
                "max_clips_per_collection": self.settings.max_clips_per_collection,
                "max_retries": self.settings.max_retries,
                "timeout_seconds": self.settings.timeout_seconds
            },
            # "bilibili_config": {
            #     "auto_upload": self.settings.bilibili_auto_upload,
            #     "default_tid": self.settings.bilibili_default_tid,
            #     "max_concurrent_uploads": self.settings.bilibili_max_concurrent_uploads,
            #     "upload_timeout_minutes": self.settings.bilibili_upload_timeout_minutes,
            #     "auto_generate_tags": self.settings.bilibili_auto_generate_tags,
            #     "tag_limit": self.settings.bilibili_tag_limit
            # },  # bilitool 관련 기능 제거됨
            "paths": {
                "project_root": str(self.get_path_config().project_root),
                "data_dir": str(self.get_path_config().data_dir),
                "uploads_dir": str(self.get_path_config().uploads_dir),
                "output_dir": str(self.get_path_config().output_dir),
                "prompt_dir": str(self.get_path_config().prompt_dir)
            }
        }

# 영상 분류에 따라 prompt 파일 경로를 가져온다
def get_prompt_files(video_category: str = VideoCategory.DEFAULT) -> Dict[str, Path]:
    """
    영상 분류에 해당하는 prompt 파일 경로를 가져온다
    분류 전용 prompt 파일이 없으면 기본 prompt 파일로 되돌린다
    """
    category_prompt_dir = PROMPT_DIR / video_category
    default_prompt_files = PROMPT_FILES.copy()
    
    # 분류 디렉터리가 있으면 분류 전용 prompt 파일을 사용해 본다
    if category_prompt_dir.exists():
        category_prompt_files = {}
        for key, default_path in default_prompt_files.items():
            category_file = category_prompt_dir / default_path.name
            if category_file.exists():
                category_prompt_files[key] = category_file
            else:
                # 기본 파일로 되돌린다
                category_prompt_files[key] = default_path
        return category_prompt_files
    
    # 분류 디렉터리가 없으면 기본 prompt 파일을 반환한다
    return default_prompt_files

# 전역 설정 관리자 인스턴스를 생성한다
config_manager = ConfigManager()

