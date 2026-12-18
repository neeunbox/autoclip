"""시각적 이해 모델 설정입니다.

기본값은 텍스트 모델(mode=text_model)을 재사용합니다. 같은 제공자·key·모델로 이미지 메시지를 바로 보내므로 사용자는 한 번만 설정하면 됩니다.
모델이 멀티모달인지는 model_catalog.supports_vision으로 판단합니다. 텍스트 전용 모델은 「화면을 볼 수 없음」으로 간주하여
비전 분석과 비전 1차 선별을 자동으로 사용하지 않고 자막만 씁니다. 이전 독립 비전 인터페이스(mode=custom)도 계속 호환됩니다.

이전 데이터 호환: vision-settings.json이 있지만 mode 필드가 없으면 custom으로 봅니다.
저장한 적은 없지만 .env에 AUTOCLIP_VISION_BASE_URL이 설정된 경우(Docker)에도 custom으로 보고 환경 변수를 씁니다.

이미지를 볼 수 있는지는 추측하지 않습니다. 「이미지 이해 테스트」를 통과하면 base_url + 모델을 기록하고, 설정이 바뀌면 미검증 상태로 돌아갑니다.
유료 비전 호출은 여전히 analysis_preferences의 명시적 동의로 제어하며, 여기서는 엔드포인트만 제공합니다.
"""
from backend.core.failure_codes import UserFacingError
import contextvars
from contextlib import contextmanager
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlparse
from pydantic import BaseModel, Field, field_validator, model_validator
from backend.core.path_utils import get_data_directory
from backend.core.custom_request_options import CustomRequestOptions

_lock = threading.RLock()
VisionMode = Literal['text_model', 'custom']


class VisionSettingsInput(CustomRequestOptions):
    mode: VisionMode = 'custom'
    base_url: str = Field(default='', max_length=1000)
    model: str = Field(default='', max_length=200)
    api_key: str | None = Field(default=None, max_length=2000)
    clear_key: bool = False
    timeout: int = Field(default=180, ge=10, le=300)

    @field_validator('base_url')
    @classmethod
    def validate_url(cls, value):
        value = value.strip().rstrip('/')
        if value.endswith('/chat/completions'):
            value = value[:-len('/chat/completions')]
        if not value:
            return value
        parsed = urlparse(value)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise UserFacingError('키나 쿼리 매개변수를 제외한 전체 HTTP(S) API 루트 주소를 입력해 주세요')
        return value

    @model_validator(mode='after')
    def custom_needs_endpoint(self):
        self.model = self.model.strip()
        if self.mode == 'custom':
            if not self.base_url:
                raise UserFacingError('키나 쿼리 매개변수를 제외한 전체 HTTP(S) API 루트 주소를 입력해 주세요')
            if not self.model:
                raise UserFacingError('모델 이름을 입력해 주세요')
        return self


def _path():
    return get_data_directory() / 'vision-settings.json'


def _saved():
    path = _path()
    if not path.exists():
        return None
    value = json.loads(path.read_text(encoding='utf-8'))
    value.setdefault('mode', 'custom')
    return value


def _environment():
    from dotenv import dotenv_values
    from backend.core.path_utils import get_project_root
    env = {**dotenv_values(get_project_root() / '.env'), **os.environ}
    base = env.get('AUTOCLIP_VISION_BASE_URL') or env.get('SEEDANCE_BASE_URL', '')
    if not base:
        return None
    return {'mode': 'custom', 'base_url': base, 'api_key': env.get('AUTOCLIP_VISION_API_KEY') or env.get('SEEDANCE_API_KEY', ''),
            'model': env.get('AUTOCLIP_VISION_MODEL', 'doubao-seed-2-1-pro-260915'), 'timeout': 180, 'source': 'environment'}


def text_model_endpoint():
    """텍스트 모델의 OpenAI 호환 엔드포인트입니다. 로컬이거나 설정되지 않았으면 None을 반환합니다."""
    try:
        from backend.core.llm_manager import get_llm_manager
        return get_llm_manager().openai_compatible_endpoint()
    except Exception:  # noqa: BLE001 - 설정을 읽지 못하면 미구성으로 보며 자막 분석에는 영향을 주지 않음
        return None


def _with_text_model(stored):
    from backend.core.model_catalog import supports_vision
    endpoint = text_model_endpoint() or {'base_url': '', 'api_key': '', 'model': ''}
    text_model = endpoint.get('model', '')
    if not supports_vision(text_model, endpoint.get('base_url', '')):
        # 텍스트 전용 모델: 비전 엔드포인트로 쓰지 않아 지원하지 않는 모델에 이미지를 보내지 않도록 함
        endpoint = {'base_url': '', 'api_key': '', 'model': ''}
    return {**endpoint, 'mode': 'text_model', 'text_model': text_model, 'timeout': stored.get('timeout', 180),
            'verified': stored.get('verified')}


def effective():
    from backend.services import ai_model_settings as ai
    try:
        settings = ai.load()
    except Exception:
        raise UserFacingError('저장된 모델 설정을 고쳐야 합니다. 「설정 → 서비스 제공자 및 모델」에서 고치고 저장한 뒤 생성해 주세요.') from None
    if settings:
        endpoint = ai.vision_endpoint(settings)
        binding = settings.vision or settings.analysis
        from backend.services.studio.failure_identity import settings_identity
        return {**(endpoint or {'base_url': '', 'api_key': '', 'model': ''}),
                'provider': ai.connection_for(settings, binding).provider if binding else '',
                # the identity of THIS connection, frozen with the endpoint it resolves to.
                'identity': settings_identity(settings, 'vision'),
                'model_source': binding.model_source if binding else None,
                'mode': 'custom' if settings.vision else 'text_model', 'source': 'connections',
                'text_model': binding.model if binding else '', 'timeout': settings.vision_timeout}
    saved = _saved()
    if saved is not None:
        if saved['mode'] == 'text_model':
            return {**_with_text_model(saved), 'source': 'saved'}
        return {**saved, 'source': 'saved'}
    env = _environment()
    if env is not None:
        return env
    return {**_with_text_model({}), 'source': 'default'}


def _fingerprint(config):
    return f"{(config.get('base_url') or '').rstrip('/')}|{config.get('model') or ''}"


def public(config=None):
    value = config or effective()
    verified = value.get('verified') or {}
    return {
        'mode': value.get('mode', 'custom'),
        'base_url': value.get('base_url', ''),
        'model': value.get('model', ''),
        'timeout': value.get('timeout', 180),
        'source': value.get('source', ''),
        'has_key': bool(value.get('api_key')),
        'configured': bool(value.get('base_url') and value.get('model')),
        # 텍스트 모델을 따르지만 텍스트만 처리할 수 있음
        'text_only': value.get('mode') == 'text_model' and bool(value.get('text_model')) and not value.get('model'),
        # 현재 엔드포인트가 테스트를 통과해야 「이미지를 볼 수 있음」으로 인정하며, 모델이나 주소가 바뀌면 무효가 됨
        'verified': bool(verified) and verified.get('fingerprint') == _fingerprint(value),
        'verified_at': verified.get('at') if verified.get('fingerprint') == _fingerprint(value) else None,
    }


def merge(body: VisionSettingsInput):
    previous = _saved() or _environment() or {}
    if body.mode == 'text_model':
        return {'mode': 'text_model', 'timeout': body.timeout, 'verified': previous.get('verified')}
    value = body.model_dump(exclude={'api_key', 'clear_key', 'http_headers', 'reasoning_effort', 'extra_body'})
    from backend.core.custom_request_options import request_options
    value.update(request_options(body))
    old_custom = previous.get('mode', 'custom') == 'custom'
    old_key = previous.get('api_key', '') if old_custom else ''
    old_headers = (previous.get('http_headers') or {}) if old_custom else {}
    previous_base = (previous.get('base_url') or '').strip().rstrip('/').removesuffix('/chat/completions')
    changed_address = old_custom and previous_base != body.base_url
    if changed_address and old_key and body.api_key is None and not body.clear_key:
        raise UserFacingError("엔드포인트가 변경되었습니다. API 키를 다시 입력하세요.")
    if body.http_headers is None and old_headers:
        if changed_address:
            raise UserFacingError('서비스 주소가 바뀌었습니다. HTTP Headers를 다시 입력해 주세요')
        value['http_headers'] = dict(old_headers)
    value['api_key'] = '' if body.clear_key else body.api_key if body.api_key is not None else old_key
    value['verified'] = previous.get('verified')
    return value


def _write(config):
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(config, stream, ensure_ascii=False, indent=2)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def save(body):
    with _lock:
        _write(merge(body))
        return public(effective())


def _resolve(body):
    """테스트용 전체 엔드포인트입니다. text_model은 현재 저장된 텍스트 모델을, custom은 양식에 입력한 값을 씁니다."""
    stored = merge(body)
    if body.mode == 'text_model':
        resolved = _with_text_model(stored)
        if not resolved['base_url'] or not resolved['model']:
            raise UserFacingError('현재 텍스트 모델은 이미지 인터페이스 테스트를 지원하지 않습니다. 먼저 AI 모델 설정을 저장하거나 다른 비전 모델을 선택해 주세요')
        return resolved
    return stored


_tested_identity = contextvars.ContextVar('vision_tested_identity', default=None)


@contextmanager
def testing_identity(identity):
    """the identity of the saved connection a settings-page test runs on."""
    token = _tested_identity.set(dict(identity) if identity else None)
    try:
        yield
    finally:
        _tested_identity.reset(token)


def test(body, *, auth_mode: str = '', connection_id: str = ''):
    from backend.services.studio.intelligence import vision_call
    from backend.core.llm_concurrency import bypass_llm_concurrency
    import base64, struct, zlib
    config = _resolve(body)
    if auth_mode == 'oauth_siwc':
        config = {**config, 'auth_mode': 'oauth_siwc', 'connection_id': connection_id or 'chatgpt_subscription'}
    identity = _tested_identity.get()  # else the sent config's identity
    if identity:
        config = {**config, 'provider': identity.get('provider', ''), 'identity': dict(identity)}
    def chunk(kind, data):
        return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data))
    image = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', 32, 32, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress((b'\0' + b'\xff\0\0' * 32) * 32)) + chunk(b'IEND', b'')
    with bypass_llm_concurrency():
        result = vision_call([{'type': 'text', 'text': 'Identify the dominant color of this test image. Return only JSON: {"color":"red|green|blue|other"}.'}, {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + base64.b64encode(image).decode()}}], config=config)
    if result.get('color', '').lower() != 'red':
        raise UserFacingError('인터페이스는 응답했지만 이미지 인식 테스트를 통과하지 못했습니다. 선택한 모델이 이미지 입력을 지원하는지 확인해 주세요')
    # 검증을 통과한 엔드포인트를 기록합니다. 저장된 설정만 표시를 갱신하며, 저장되지 않은 양식 값의 테스트 통과는 디스크에 쓰지 않습니다.
    with _lock:
        saved = _saved()
        if saved is not None and _fingerprint(_with_text_model(saved) if saved['mode'] == 'text_model' else saved) == _fingerprint(config):
            saved['verified'] = {'fingerprint': _fingerprint(config), 'at': datetime.now(timezone.utc).isoformat()}
            _write(saved)
    return {'ok': True, 'message': '연결 및 이미지 이해 테스트 통과', 'model': config.get('model', '')}
