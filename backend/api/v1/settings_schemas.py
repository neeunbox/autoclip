"""Pydantic schemas for /api/v1/settings/* endpoints."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, validator

from backend import __version__
from backend.services import ai_model_settings as ai_models


class ModelSettingsUpdate(ai_models.ModelSettings):
    edited_fields: set[str] | None = None


class ConnectionModelsRequest(BaseModel):
    connection: ai_models.Connection
    refresh: bool = False


class ConnectionTestRequest(BaseModel):
    connection: ai_models.Connection
    model: str = Field(min_length=1, max_length=200)
    vision: bool = False
    purpose: Literal['analysis', 'vision', 'cover', 'transcription'] = 'analysis'
    probe_kind: Literal['quick', 'trial'] = 'quick'
    language: Literal['zh', 'en'] = 'zh'


class BasicSettings(BaseModel):
    """기본 설정"""
    app_name: str = Field(default="AutoClip Desktop", description="앱 이름")
    app_version: str = Field(default=__version__, description="앱 버전")
    debug_mode: bool = Field(default=False, description="디버그 모드")
    auto_start: bool = Field(default=True, description="자동 시작")


class ServiceSettings(BaseModel):
    """서비스 설정"""
    host: str = Field(default="127.0.0.1", description="서비스 호스트")
    port: int = Field(default=8000, description="서비스 포트")
    max_memory_usage: int = Field(default=2048, description="최대 메모리 사용량(MB)")

    @validator('port')
    def validate_port(cls, v):
        if not 1024 <= v <= 65535:
            raise ValueError('포트 번호는 1024-65535 사이여야 합니다')
        return v

    @validator('max_memory_usage')
    def validate_memory(cls, v):
        if not 512 <= v <= 8192:
            raise ValueError('메모리 사용 제한은 512-8192MB 사이여야 합니다')
        return v


class ApiKeys(BaseModel):
    """API 키 설정"""
    model_config = ConfigDict(hide_input_in_errors=True)
    dashscope: str = Field(default="", description="Tongyi Qianwen(通义千问) API 키")
    openai: str = Field(default="", description="OpenAI API 키")
    gemini: str = Field(default="", description="Gemini API 키")
    siliconflow: str = Field(default="", description="SiliconFlow API 키(독립 제공자가 아니며 기존 설정 호환용으로만 유지)")
    deepseek: str = Field(default="", description="DeepSeek 공식 API 키")
    kimi: str = Field(default="", description="Kimi / Moonshot(月之暗面) API 키")
    glm: str = Field(default="", description="Zhipu(智谱) GLM API 키")
    grok: str = Field(default="", description="xAI Grok API 키")
    infistar: str = Field(default="", description="Infistar (无限星河) API 키")
    api88: str = Field(default="", description="88API API 키")
    apimart: str = Field(default="", description="APIMart API 키")
    cometapi: str = Field(default="", description="CometAPI API 키")
    novita: str = Field(default="", description="Novita AI API 키")
    poyo: str = Field(default="", description="PoYo AI API 키")
    seed: str = Field(default="", description="Volcano Ark(火山方舟) Seed / Doubao(豆包) API 키")
    jimeng_access: str = Field(default="", description="Jimeng AI(即梦) 액세스 키")
    jimeng_secret: str = Field(default="", description="Jimeng AI(即梦) 시크릿 키")


class ApiSettings(BaseModel):
    """API 설정"""
    api_keys: ApiKeys = Field(default_factory=ApiKeys, description="API 키")
    api_provider: str = Field(
        default="dashscope",
        description="현재 LLM 제공자(dashscope / openai / gemini / deepseek / seed / kimi / glm / grok / infistar / api88 / apimart, 또는 로컬 프리셋 ollama / lmstudio)",
    )
    api_base_url: str = Field(
        default="",
        description="OpenAI 호환 인터페이스 주소. provider=openai일 때 비어 있으면 공식 주소, 로컬 프리셋에서 비어 있으면 프리셋 기본 주소 사용",
    )
    api_model: str = Field(default="qwen-plus", description="기본 모델")
    api_max_tokens: int = Field(default=4096, description="최대 Token 수")
    api_timeout: int = Field(default=30, description="API 타임아웃(초)")

    @validator('api_timeout')
    def validate_timeout(cls, v):
        if not 5 <= v <= 300:
            raise ValueError('API 타임아웃은 5-300초 사이여야 합니다')
        return v


class ProcessingSettings(BaseModel):
    """처리 설정"""
    processing_chunk_size: int = Field(default=5000, description="처리 청크 크기")
    processing_min_score: float = Field(default=0.7, description="최소 점수 임계값")
    processing_max_clips: int = Field(default=5, description="모음당 최대 클립 수")
    processing_max_retries: int = Field(default=3, description="최대 재시도 횟수")

    @validator('processing_chunk_size')
    def validate_chunk_size(cls, v):
        if not 1000 <= v <= 10000:
            raise ValueError('처리 청크 크기는 1000-10000 사이여야 합니다')
        return v

    @validator('processing_min_score')
    def validate_min_score(cls, v):
        if not 0.1 <= v <= 1.0:
            raise ValueError('최소 점수 임계값은 0.1-1.0 사이여야 합니다')
        return v


class LogSettings(BaseModel):
    """로그 설정"""
    log_level: str = Field(default="INFO", description="로그 레벨")
    log_retention_days: int = Field(default=7, description="로그 보관 일수")

    @validator('log_level')
    def validate_log_level(cls, v):
        if v not in ['DEBUG', 'INFO', 'WARNING', 'ERROR']:
            raise ValueError('로그 레벨은 DEBUG, INFO, WARNING, ERROR 중 하나여야 합니다')
        return v

    @validator('log_retention_days')
    def validate_retention_days(cls, v):
        if not 1 <= v <= 30:
            raise ValueError('로그 보관 일수는 1-30일 사이여야 합니다')
        return v


class PathSettings(BaseModel):
    """경로 설정"""
    data_directory: str = Field(description="데이터 디렉터리")
    cache_directory: str = Field(description="캐시 디렉터리")
    temp_directory: str = Field(description="임시 디렉터리")


class UpdateDataDirRequest(BaseModel):
    """데이터 디렉터리 업데이트 요청"""
    new_data_directory: str = Field(description="새 데이터 디렉터리 경로")
    migrate: bool = Field(default=True, description="기존 디렉터리 데이터 이전 여부")


class DesktopSettings(BaseModel):
    """전체 Desktop 설정"""
    basic: BasicSettings = Field(default_factory=BasicSettings)
    service: ServiceSettings = Field(default_factory=ServiceSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)
    processing: ProcessingSettings = Field(default_factory=ProcessingSettings)
    logs: LogSettings = Field(default_factory=LogSettings)
    paths: PathSettings | None = Field(default=None, description="경로 설정")


class TestApiRequest(BaseModel):
    provider: str
    api_key: str = ""
    base_url: str | None = None   # openai 전용: 호환 인터페이스 주소
    model: str | None = None      # 테스트 요청에 사용할 모델(호환 인터페이스는 서버에 실제로 있는 모델명이어야 함)
