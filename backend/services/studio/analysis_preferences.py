"""Explicit analysis preferences, independent from configured model capabilities.

Foundation for dual routing. Callers must wire this contract into planning and
production before exposing a mode selector; this module does not switch routes.
"""
from backend.core.failure_codes import UserFacingError
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictBool, model_validator

from backend.core.path_utils import get_data_directory

AnalysisMode = Literal['subtitle', 'auto', 'visual']
_lock = threading.RLock()


class AnalysisPreferences(BaseModel):
    model_config = ConfigDict(extra='forbid')
    # 기본 스마트 선택: 멀티모달 모델은 먼저 화면 몇 장을 뽑아 소재를 판단하고, 텍스트 전용 모델은 자동으로 자막만 사용합니다.
    # 「스마트 / 비전」을 선택하면 이 단계의 비전 호출에 동의한 것이며, 설정 페이지 카드에 비용이 표시됩니다. 화면을 전혀 보지 않으려면 자막 분석을 선택하세요.
    analysis_mode: AnalysisMode = 'auto'
    allow_visual_screening: StrictBool | None = None

    @model_validator(mode='after')
    def subtitle_is_text_only(self):
        # 명시하지 않았을 때 따르는 방식: 스마트 / 비전 = 가져올 때 화면 몇 장을 보는 것을 허용; 자막 = 보지 않음
        if self.allow_visual_screening is None:
            self.allow_visual_screening = self.analysis_mode != 'subtitle'
        if self.analysis_mode == 'subtitle' and self.allow_visual_screening:
            raise UserFacingError('자막 분석에서는 비전 1차 선별을 사용할 수 없습니다')
        return self


def settings_path() -> Path:
    return get_data_directory() / 'analysis-preferences.json'


def load() -> AnalysisPreferences:
    """No saved preference → smart selection (auto). Visual calls still need a multimodal model.

    An invalid saved preference is an error, never permission to spend money.
    The caller should preserve source material and ask for corrected settings.
    """
    from backend.services import ai_model_settings as ai
    settings = ai.load()
    if settings:
        return AnalysisPreferences(analysis_mode=settings.analysis_mode,
                                   allow_visual_screening=settings.allow_visual_screening)
    with _lock:
        path = settings_path()
        if not path.exists():
            return AnalysisPreferences()
        try:
            return AnalysisPreferences.model_validate_json(path.read_text(encoding='utf-8'))
        except (ValueError, UnicodeError) as error:
            raise UserFacingError('분석 환경설정을 읽을 수 없습니다. 다시 설정해 주세요. 비전 호출은 아직 승인되지 않았습니다') from error


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _mirror_into_model_settings(validated: AnalysisPreferences) -> None:
    """Keep ai-model-settings.json in sync when it is the load() source of truth.

    PUT /studio/analysis-preferences used to write only analysis-preferences.json.
    load() prefers ai-model-settings when that file exists, so a visual write
    returned 200 then immediately read back as auto (1.5.7 Mac QA / W157 visual).
    Mirror the two fields without re-running ai_model_settings.save validation
    (visual mode may be chosen before a multimodal model is bound).
    """
    from pydantic import ValidationError
    from backend.services import ai_model_settings as ai
    with ai._lock:
        target = ai.path()
        if not target.exists():
            return
        try:
            current = ai.load()
        except (ValueError, TypeError, OSError, UnicodeError, ValidationError):
            return
        if current is None:
            return
        screening = bool(validated.allow_visual_screening)
        if (current.analysis_mode == validated.analysis_mode
                and current.allow_visual_screening == screening):
            return
        try:
            updated = ai.ModelSettings.model_validate(current.model_copy(update={
                'analysis_mode': validated.analysis_mode,
                'allow_visual_screening': screening,
            }).model_dump())
        except ValidationError:
            return
        _write_json(target, updated.model_dump())


def save(preferences: AnalysisPreferences) -> AnalysisPreferences:
    # Revalidate even model_construct/model_copy inputs before persisting them.
    validated = AnalysisPreferences.model_validate(preferences.model_dump())
    with _lock:
        _write_json(settings_path(), validated.model_dump())
        _mirror_into_model_settings(validated)
    return validated


def visual_screening_allowed(preferences: AnalysisPreferences, *, vision_configured: bool) -> bool:
    """Capability alone is not consent. This never initiates a model request."""
    return (preferences.analysis_mode != 'subtitle'
            and preferences.allow_visual_screening is True
            and vision_configured is True)
