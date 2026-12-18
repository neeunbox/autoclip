"""Success-rate terminals are posted by settle_attempt, once, even if the frontend is gone."""
import io
import json
import threading
import time
from urllib.error import HTTPError

import pytest

from backend.core import project_cancellation
from backend.services.studio import attempts, jobs, store
from backend.services.studio import terminal_outbox
from backend.services.studio.terminal_outbox import pending_ids, replay_unsent, wait_until_idle


def _project(tmp_path, monkeypatch):
    monkeypatch.setenv('AUTOCLIP_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('AUTOCLIP_APP_DIR', str(tmp_path))
    monkeypatch.setenv('AUTOCLIP_MODE', 'desktop')
    monkeypatch.setenv('AUTOCLIP_BUILD_ENVIRONMENT', 'production')
    monkeypatch.delenv('AUTOCLIP_POSTHOG_KEY', raising=False)
    monkeypatch.delenv('VITE_PUBLIC_POSTHOG_KEY', raising=False)
    store.directory('p').mkdir(parents=True)
    (tmp_path / 'analytics.json').write_text('{"distinct_id":"018f6b2a-7c3d-7b2a-8c11-111111111111"}', encoding='utf-8')


def _remember(posted, req):
    """Telemetry assertions only see PostHog events. A diagnostics upload has no event name."""
    body = json.loads(req.data.decode())
    if isinstance(body, dict) and isinstance(body.get('event'), str):
        posted.append(body)


def _capture(monkeypatch):
    posted = []

    def fake(req, timeout=0):
        _remember(posted, req)
        raise OSError('tests do not send')

    monkeypatch.setattr('urllib.request.urlopen', fake)
    monkeypatch.setattr('backend.services.studio.terminal_outbox._RETRY_DELAYS', ())
    return posted


def _open(pid='p'):
    def mutate(data):
        receipt = attempts.open_attempt(data, 'generation', now=store.now())
        data['generation'] = {'status': 'rendering', 'attempt_id': receipt['attempt_id'], 'auto_start': True,
                              'requested_platforms': ['douyin'], 'created_at': store.now()}
        data['analysis'] = {'status': 'running', 'phase': 'rendering', 'run_id': 'run-1'}
        data['output_variants'] = [{'id': 'v1', 'draft_id': 'd1', 'strategy_id': 'douyin', 'status': 'running',
                                    'produced_by_attempt': receipt['attempt_id']}]
        data.setdefault('drafts', [])
        data.setdefault('jobs', [])
    store.change(pid, mutate)


def test_frontend_disconnect_still_emits_one_terminal(tmp_path, monkeypatch):
    """제작 시작 후 프런트엔드가 더는 연결하지 않는 경우: 작업이 끝나면 종료 이벤트는 한 번만 보내고, 다시 정산해도 추가하지 않습니다."""
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    posted = _capture(monkeypatch)
    _open()
    assert posted == []  # 아직 실행 중이라 종료 상태 없음

    def finish(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    assert store.change('p', finish) is True
    assert store.change('p', finish) is False  # 종료 상태가 이미 기록되어 두 번째는 멱등
    store.change('p', lambda data: jobs._finish_generation(data))  # 렌더링과 취소가 같은 함수를 탐
    assert wait_until_idle()
    assert len(posted) == 1
    body = posted[0]
    assert body['event'] == 'studio_generation_finished'
    assert body['distinct_id'] == '018f6b2a-7c3d-7b2a-8c11-111111111111'
    props = body['properties']
    assert props['runtime'] == 'desktop' and props['analytics_environment'] == 'production'
    assert props['outcome'] == 'success'
    assert props['$insert_id'].endswith(':finished')
    assert 'error' not in props and 'sk-' not in json.dumps(props)


def test_failure_terminal_is_idempotent_and_off_when_telemetry_is_off(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch)
    posted = _capture(monkeypatch)
    _open()

    def fail(data):
        return store.settle_attempt(data, kind='fail', error='제공업체 원본 오류 sk-secret', error_code='timeout',
                                    context={'failure_stage': 'production'})

    assert store.change('p', fail) is True
    assert store.change('p', fail) is False
    assert posted == []  # key가 없어 보내지 않음
    assert pending_ids() == []
    assert not (tmp_path / 'terminal-outbox.json').exists()
    assert store.read('p')['generation']['error'] == '제공업체 원본 오류 sk-secret'
    assert store.read('p')['generation']['error_code'] == 'timeout'
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    (tmp_path / 'privacy.json').write_text('{"analytics": false}', encoding='utf-8')
    store.directory('q').mkdir(parents=True)

    def open_quiet(data):
        receipt = attempts.open_attempt(data, 'generation', now=store.now())
        data['generation'] = {'status': 'rendering', 'attempt_id': receipt['attempt_id'], 'auto_start': True,
                              'requested_platforms': ['douyin'], 'created_at': store.now()}
        data['output_variants'] = [{'id': 'v1', 'draft_id': 'd1', 'strategy_id': 'douyin', 'status': 'running',
                                    'produced_by_attempt': receipt['attempt_id']}]
        data.setdefault('drafts', [])
        data.setdefault('jobs', [])
    store.change('q', open_quiet)

    def finish_quiet(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    (tmp_path / 'terminal-outbox.json').write_text(
        '{"pending":[{"insert_id":"studio-v1:old:finished","event":"studio_generation_finished","properties":{"outcome":"success","$insert_id":"studio-v1:old:finished"},"envelope":{}}]}',
        encoding='utf-8')
    assert store.change('q', finish_quiet) is True
    assert posted == []  # key는 있지만 원격 측정이 꺼져 새 종료 상태도 보내지 않음
    assert pending_ids() == []  # 원격 측정을 끌 때 아직 보내지 않은 것도 함께 지움


def test_read_does_not_persist_an_interrupted_run(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch)
    path = store.directory('p') / 'metadata' / 'studio.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'generation': {'status': 'production', 'auto_start': True},
                                'analysis': {'status': 'running', 'phase': 'production', 'run_id': 'r', 'instance': 'previous-process'},
                                'drafts': [], 'jobs': [], 'output_variants': []}), encoding='utf-8')
    seen = store.read('p')
    assert json.loads(path.read_text(encoding='utf-8'))['generation']['status'] == 'production'
    assert seen['generation']['status'] == 'production'
    healed = store.recover('p')
    assert healed['generation']['status'] == 'failed'
    assert json.loads(path.read_text(encoding='utf-8'))['generation']['status'] == 'failed'


def test_stuck_post_does_not_hold_the_studio_lock(tmp_path, monkeypatch):
    """전송이 멈춰도 다른 스레드는 PostHog를 기다리지 않고 스튜디오 잠금을 얻습니다. 바깥쪽 with lock도 같습니다."""
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    monkeypatch.setattr('backend.services.studio.terminal_outbox._RETRY_DELAYS', ())
    posted = []
    entered, release_send = threading.Event(), threading.Event()

    def fake(req, timeout=0):
        _remember(posted, req)
        entered.set()
        assert release_send.wait(5)
        raise OSError('tests do not send')

    monkeypatch.setattr('urllib.request.urlopen', fake)
    _open()
    acquired, errors = {}, []

    def finish(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    def writer():
        try:
            with store.lock:
                assert store.change('p', finish) is True
        except Exception as error:  # noqa: BLE001 - surface the writer failure on the main thread
            errors.append(error)
            release_send.set()

    def other():
        if not entered.wait(3):
            acquired['error'] = 'send did not start'
            return
        started = time.monotonic()
        try:
            store.lock.acquire()
        except Exception as error:  # noqa: BLE001
            acquired['error'] = type(error).__name__
            release_send.set()
            return
        acquired['elapsed'] = time.monotonic() - started
        store.lock.release()
        release_send.set()

    worker, waiter = threading.Thread(target=writer), threading.Thread(target=other)
    worker.start()
    waiter.start()
    worker.join(8)
    waiter.join(8)
    release_send.set()
    assert wait_until_idle()
    assert not errors, errors
    assert acquired.get('error') is None
    assert acquired['elapsed'] < 1.0
    assert len(posted) == 1 and posted[0]['properties']['$insert_id'].endswith(':finished')
    assert store.change('p', finish) is False
    assert len(posted) == 1
    assert store.read('p')['generation']['status'] == 'completed'


def test_shutdown_does_not_wait_for_a_stuck_post(tmp_path, monkeypatch):
    started, release, done = threading.Event(), threading.Event(), threading.Event()

    def slow():
        started.set()
        release.wait(3)
        done.set()

    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    monkeypatch.setattr('backend.services.studio.terminal_outbox._send_pending', slow)
    project_cancellation._shutting_down = True
    store._deferred_terminals.events = [{
        'event': 'studio_generation_finished',
        'properties': {'outcome': 'success', '$insert_id': 'studio-v1:t-shutdown:finished'},
    }]
    try:
        began = time.monotonic()
        store._deliver_deferred_terminals()
        elapsed = time.monotonic() - began
        assert elapsed < 0.5
        assert started.wait(2)
    finally:
        project_cancellation._shutting_down = False
        release.set()
    assert done.wait(2)
    assert wait_until_idle()
    assert store._deferred_terminals.events is None


class _Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return b''


def test_offline_settle_replays_once_after_restart(tmp_path, monkeypatch):
    """정산할 때 네트워크가 끊긴 경우: 호출자는 네트워크를 기다리지 않습니다. 재시작 후 같은 $insert_id를 한 번 다시 보내고, 그다음에는 보내지 않습니다."""
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    seen = []

    def offline(req, timeout=0):
        _remember(seen, req)
        if len(seen) == 1:
            time.sleep(1.2)
        raise OSError('offline')

    monkeypatch.setattr('urllib.request.urlopen', offline)
    monkeypatch.setattr('backend.services.studio.terminal_outbox._RETRY_DELAYS', (0, 0, 0))
    _open()

    def finish(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    began = time.monotonic()
    assert store.change('p', finish) is True
    assert time.monotonic() - began < 0.8
    assert wait_until_idle(4)
    assert len(seen) == 1 + 3
    insert_id = seen[0]['properties']['$insert_id']
    assert insert_id.endswith(':finished')
    assert pending_ids() == [insert_id]
    assert 'phc_' not in (tmp_path / 'terminal-outbox.json').read_text(encoding='utf-8')

    posted = []

    def online(req, timeout=0):
        _remember(posted, req)
        return _Response()

    monkeypatch.setattr('urllib.request.urlopen', online)
    replay_unsent()
    assert wait_until_idle()
    assert len(posted) == 1
    assert posted[0]['properties']['$insert_id'] == insert_id
    assert pending_ids() == []
    replay_unsent()
    assert wait_until_idle()
    assert len(posted) == 1


def test_queued_terminal_keeps_the_settle_time(tmp_path, monkeypatch):
    """다시 보낼 때는 정산 당시의 시각을 쓰므로 출시 전 이벤트가 출시 후로 집계되지 않습니다."""
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    posted = _capture(monkeypatch)
    _open()

    def finish(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    assert store.change('p', finish) is True
    assert wait_until_idle()
    queued = json.loads((tmp_path / 'terminal-outbox.json').read_text(encoding='utf-8'))['pending'][0]
    assert posted[0]['timestamp'] == queued['timestamp']
    assert posted[0]['timestamp'].endswith('Z')
    (tmp_path / 'terminal-outbox.json').write_text(json.dumps({'pending': [{
        'insert_id': 'studio-v1:before-release:finished',
        'event': 'studio_generation_finished',
        'properties': {'outcome': 'success', '$insert_id': 'studio-v1:before-release:finished'},
        'envelope': {},
        'timestamp': '2026-01-01T00:00:00Z',
    }]}), encoding='utf-8')

    def online(req, timeout=0):
        _remember(posted, req)
        return _Response()

    monkeypatch.setattr('urllib.request.urlopen', online)
    replay_unsent()
    assert wait_until_idle()
    assert posted[-1]['timestamp'] == '2026-01-01T00:00:00Z'
    assert pending_ids() == []
    (tmp_path / 'terminal-outbox.json').write_text(json.dumps({'pending': [{
        'insert_id': 'studio-v1:no-stamp:finished',
        'event': 'studio_generation_finished',
        'properties': {'outcome': 'success', '$insert_id': 'studio-v1:no-stamp:finished'},
        'envelope': {},
    }]}), encoding='utf-8')
    replay_unsent()
    assert wait_until_idle()
    assert 'timestamp' not in posted[-1]
    assert pending_ids() == []


def test_terminal_queue_drops_the_oldest_when_full(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    monkeypatch.setattr(terminal_outbox, '_kick', lambda: None)
    limit = terminal_outbox._QUEUE_LIMIT
    terminal_outbox.accept([
        {'event': 'studio_generation_finished', 'properties': {
            'outcome': 'success', '$insert_id': f'studio-v1:t{i}:finished',
        }}
        for i in range(limit + 5)
    ])
    queued = pending_ids()
    assert len(queued) == limit
    assert queued[0] == 'studio-v1:t5:finished'
    assert queued[-1] == f'studio-v1:t{limit + 4}:finished'


def test_rejected_terminal_is_dropped_without_retry(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    calls = []

    def rejected(req, timeout=0):
        _remember(calls, req)
        raise HTTPError(req.full_url, 400, 'bad', {}, io.BytesIO(b''))

    monkeypatch.setattr('urllib.request.urlopen', rejected)
    _open()

    def finish(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    assert store.change('p', finish) is True
    assert wait_until_idle()
    assert len(calls) == 1
    assert pending_ids() == []


@pytest.mark.parametrize('status', [408, 429])
def test_request_timeout_and_rate_limit_stay_queued(tmp_path, monkeypatch, status):
    """408과 429는 5xx와 같습니다: 이 프로세스가 백오프한 뒤에도 대기열에 남아 다음 시작 때 다시 보낼 수 있습니다."""
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    sleeps = []
    real_sleep = time.sleep

    def pause(seconds):
        if seconds >= 1:
            sleeps.append(seconds)
            return
        real_sleep(seconds)

    monkeypatch.setattr(terminal_outbox.time, 'sleep', pause)
    calls = []

    def limited(req, timeout=0):
        _remember(calls, req)
        raise HTTPError(req.full_url, status, 'later', {}, io.BytesIO(b''))

    monkeypatch.setattr('urllib.request.urlopen', limited)
    _open()

    def finish(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    assert store.change('p', finish) is True
    assert wait_until_idle()
    assert sleeps == list(terminal_outbox._RETRY_DELAYS)
    assert len(calls) == 1 + len(terminal_outbox._RETRY_DELAYS)
    assert pending_ids() == [calls[0]['properties']['$insert_id']]

    posted = []

    def online(req, timeout=0):
        _remember(posted, req)
        return _Response()

    monkeypatch.setattr('urllib.request.urlopen', online)
    replay_unsent()
    assert wait_until_idle()
    assert len(posted) == 1
    assert pending_ids() == []


def test_server_error_retries_with_backoff_then_stays_queued(tmp_path, monkeypatch):
    _project(tmp_path, monkeypatch)
    monkeypatch.setenv('AUTOCLIP_POSTHOG_KEY', 'phc_test')
    sleeps = []
    real_sleep = time.sleep

    def pause(seconds):
        if seconds >= 1:
            sleeps.append(seconds)
            return
        real_sleep(seconds)

    monkeypatch.setattr(terminal_outbox.time, 'sleep', pause)
    calls = []

    def unavailable(req, timeout=0):
        _remember(calls, req)
        raise HTTPError(req.full_url, 500, 'unavailable', {}, io.BytesIO(b''))

    monkeypatch.setattr('urllib.request.urlopen', unavailable)
    _open()

    def finish(data):
        data['output_variants'][0]['status'] = 'completed'
        return store.settle_attempt(data, kind='finish')

    assert store.change('p', finish) is True
    assert wait_until_idle()
    assert sleeps == list(terminal_outbox._RETRY_DELAYS)
    assert len(calls) == 1 + len(terminal_outbox._RETRY_DELAYS)
    assert pending_ids() == [calls[0]['properties']['$insert_id']]

    posted = []

    def online(req, timeout=0):
        _remember(posted, req)
        return _Response()

    monkeypatch.setattr('urllib.request.urlopen', online)
    replay_unsent()
    assert wait_until_idle()
    assert len(posted) == 1
    assert pending_ids() == []
    assert sleeps == list(terminal_outbox._RETRY_DELAYS)


def test_flush_terminal_events_is_gone():
    assert not hasattr(attempts, 'flush_terminal_events')
