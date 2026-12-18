"""Write-ahead receipts at the actual model transport boundary for OBS projects."""

import hashlib
import json
import uuid

from sqlalchemy import text
from backend.core.database import session_scope
from backend.core.project_cancellation import current
from . import settings
from .models import ObsCall, ObsCapture

# A private UUID namespace identifies OBS workers without DB reads for ordinary projects.
_NODE = '0b5a07c11e01'
_PROCESS = str(uuid.uuid4())


def project_id(session_id):
    return str(uuid.uuid5(uuid.NAMESPACE_OID, session_id))[:-12] + _NODE


def is_obs(pid=None):
    pid = pid if pid is not None else current()
    return bool(pid and pid.endswith(_NODE) and pid[14:15] == '5')


class CallPaused(RuntimeError):
    def __init__(self, message: str, *, uncertain: bool = False, code: str = 'provider_error', user_message: str = ''):
        super().__init__(message)
        self.uncertain = uncertain
        self.code = code
        self.user_message = user_message or 'OBS 자동 영상 제작이 일시 중지되었습니다. 「설정 → 앱 → OBS Studio」에서 상태를 확인해 주세요.'


def run(role, base, model, inputs, send):
    pid = current()
    if not is_obs(pid):
        return send()
    recipients, digest = settings.overview()
    signature = hashlib.sha256(
        json.dumps([role, base, model, inputs], sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    with session_scope() as db:
        # Serialize budget reservation, enable/disable and cache checks across workers.
        db.execute(text('BEGIN IMMEDIATE'))
        cfg = settings.config(db)
        receipt = db.query(ObsCapture).filter_by(project_id=pid).one()
        if receipt.status not in ('dispatching', 'submitted'):
            raise CallPaused('OBS automation paused')
        if (
            not cfg.consent
            or digest != cfg.consent
            or receipt.epoch != cfg.consent_epoch
            or not any(
                r['role'] == role and r['model'] == model and r['base'] == base.rstrip('/')
                for r in recipients
            )
        ):
            receipt.status = 'paused'
            db.commit()
            raise CallPaused(
                'OBS model consent changed',
                user_message='모델 설정 또는 자동 영상 제작 권한이 변경되어 이번 자동 제작을 일시 중지했습니다. OBS 설정에서 다시 확인해 주세요.',
            )
        if (
            db.query(ObsCall)
            .filter(ObsCall.project_id == pid, ObsCall.result.is_(None), ObsCall.process != _PROCESS)
            .first()
        ):
            receipt.status = 'uncertain'
            db.commit()
            raise CallPaused(
                'OBS model response unknown after restart',
                uncertain=True,
                user_message='앱 재시작 전에 결과가 확인되지 않은 모델 요청이 있어, 중복 과금을 막기 위해 자동 재시도를 중지했습니다.',
            )
        cached = db.query(ObsCall).filter_by(project_id=pid, signature=signature).first()
        if cached:
            if cached.result is not None:
                return json.loads(cached.result)
            raise CallPaused(
                'OBS model response pending',
                uncertain=True,
                user_message='모델 요청 결과가 확인 대기 중이어서 중복 과금을 막기 위해 자동 재시도를 중지했습니다.',
            )
        if db.query(ObsCall).filter_by(project_id=pid).count() >= cfg.max_calls:
            receipt.status = 'limit'
            db.commit()
            raise CallPaused(
                'OBS model call limit reached',
                code='rate_limited',
                user_message='이번 OBS 자동 영상 제작의 모델 요청 횟수 상한에 도달했습니다. OBS 설정에서 상한을 조정한 뒤 직접 가져올 수 있습니다.',
            )
        db.add(ObsCall(project_id=pid, signature=signature, process=_PROCESS))
        db.commit()
    try:
        result = send()
        serialized = json.dumps(result, ensure_ascii=False)
        with session_scope() as db:
            db.query(ObsCall).filter_by(project_id=pid, signature=signature).update({'result': serialized})
            db.commit()
        return result
    except BaseException as exc:
        with session_scope() as db:
            if isinstance(exc, CallPaused) and not exc.uncertain:
                # Deterministic client/auth/rate-limit rejections did not complete a billable
                # reply; record an actionable capture state instead of masking it as uncertain.
                next_status = 'setup_required' if exc.code in ('authentication', 'permission_denied', 'bad_endpoint') else 'paused'
                db.query(ObsCall).filter_by(project_id=pid, signature=signature, result=None).delete()
                db.query(ObsCapture).filter_by(project_id=pid).update({'status': next_status})
            else:
                db.query(ObsCapture).filter_by(project_id=pid).update({'status': 'uncertain'})
            db.commit()
        raise


def chat(role, base, body, key, timeout):
    import requests
    from backend.core.llm_stream import budget_watch
    from backend.core.llm_providers import http_chat_body

    def send():
        with requests.post(
            base.rstrip('/') + '/chat/completions',
            json=http_chat_body(body),
            headers={'Authorization': 'Bearer ' + key} if key else {},
            timeout=timeout,
            stream=True,
            allow_redirects=False,
        ) as response:
            if response.status_code != 200:
                status = response.status_code
                if status == 401:
                    raise CallPaused(
                        f'OBS model HTTP {status}',
                        uncertain=False,
                        code='authentication',
                        user_message='모델 API Key가 올바르지 않거나 만료되었습니다. 모델 설정에서 갱신한 뒤 다시 시도해 주세요.',
                    )
                if status == 403:
                    raise CallPaused(
                        f'OBS model HTTP {status}',
                        uncertain=False,
                        code='permission_denied',
                        user_message='현재 토큰에는 해당 모델 권한이 없습니다. 모델 설정에서 확인한 뒤 다시 시도해 주세요.',
                    )
                if status == 429:
                    raise CallPaused(
                        f'OBS model HTTP {status}',
                        uncertain=False,
                        code='rate_limited',
                        user_message='모델 서비스에서 요청 제한이 걸렸거나 사용 한도가 부족하여 자동 재시도를 중지했습니다.',
                    )
                if status in (400, 404):
                    raise CallPaused(
                        f'OBS model HTTP {status}',
                        uncertain=False,
                        code='bad_endpoint' if status == 404 else 'provider_error',
                        user_message='모델 요청 파라미터 또는 API 주소가 서비스 제공업체에 거부되었습니다. 모델 설정을 확인해 주세요.',
                    )
                raise CallPaused(f'OBS model HTTP {status}', uncertain=True)
            response.encoding = 'utf-8'
            with budget_watch(response):
                # Reuse the Studio SSE / JSON parser, including its size and time limits.
                from backend.core.llm_stream import _collect_requests

                return _collect_requests(response).as_completion()

    return run(role, base, body['model'], body, send)
