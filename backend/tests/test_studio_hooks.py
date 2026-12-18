"""Unit and HTTP tests for Hook Studio v1 (opening headlines + grounded highlight lead-in + AudioTrack schema)."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.v1 import studio as studio_api
from backend.core.database import get_db
from backend.core.failure_attribution import ModelResponseInvalid
from backend.services.studio import hooks, nle_export
from backend.services.studio.models import AudioTrack, Draft, Packaging, PackagingCue, Scene


def _draft_with_cues() -> tuple[Draft, list[tuple[float, float, str]]]:
    cues = [
        (0.0, 2.2, '안녕하세요, 오늘은 AI 클립 이야기입니다'),
        (3.5, 6.4, '많은 사람이 팟캐스트 하나 편집에 두 시간을 씁니다'),
        (14.0, 16.8, '내용이 나쁜 게 아니라 시청자가 알맹이를 못 본 겁니다'),
        (24.0, 26.6, '클립의 90%는 밋밋한 첫 3초에서 끝납니다'),
        (29.0, 31.8, '이제 10분이면 완성본 다섯 편을 뽑을 수 있습니다'),
    ]
    draft = Draft(
        id='d-hook-1',
        title='AI 시대의 콘텐츠 복리',
        aspect='portrait',
        layout='crop',
        scenes=[
            Scene(id='s1', label='오프닝에서 문제 제기', start=0.0, end=12.0, crop_x=0.5),
            Scene(id='s2', label='핵심 결론', start=13.5, end=33.0, crop_x=0.65),
        ],
        packaging=Packaging(
            template='interview_zh',
            audience_language='zh',
            captions_enabled=True,
            cues=[PackagingCue(start=a, end=b, text=t) for a, b, t in cues],
        ),
    )
    return draft, cues


def test_extract_highlight_candidates_skips_opening_and_stays_inside_scene_bounds():
    draft, cues = _draft_with_cues()
    cands = hooks.extract_highlight_candidates(draft, cues)
    assert len(cands) >= 3
    # First cue at 0.0s is skipped so the opening never repeats itself
    assert all(c.start >= 3.0 for c in cands)
    assert all(1.6 <= c.duration <= 4.8 for c in cands)
    assert any('90%' in c.quote and c.start == pytest.approx(24.0) for c in cands)


def test_generate_hook_package_enforces_angles_sanitizes_clickbait_and_rejects_hallucinated_ids():
    draft, cues = _draft_with_cues()

    def fake_llm(_system, payload):
        valid_id = payload['candidates'][-1]['id']
        return {
            'variants': [
                {'angle': 'contrarian', 'text': '震惊！剪得越精细反而没人看？', 'recommended_style': 'editorial'},
                {'angle': 'result', 'text': '10분에 5편 완성, 효율 두 배', 'recommended_style': 'comic'},
                {'angle': 'question', 'text': '왜 당신의 팟캐스트 클립은 늘 500회에서 멈출까?', 'recommended_style': 'unknown_style'},
            ],
            'highlights': [
                {'id': 'H999_FAKE', 'reason': 'hallucinated'},
                {'id': valid_id, 'reason': 'strong punchline'},
            ],
        }

    pkg = hooks.generate_hook_package(draft, cues, strategy_id='douyin', llm_fn=fake_llm)
    assert [v['angle'] for v in pkg['variants']] == ['contrarian', 'result', 'question']
    assert not pkg['variants'][0]['text'].startswith('震惊')
    assert pkg['variants'][2]['recommended_style'] == 'frosted'
    # Hallucinated H999_FAKE is dropped; only verified candidate ID survives
    assert len(pkg['highlights']) == 1
    assert pkg['highlights'][0]['id'] != 'H999_FAKE'
    assert pkg['highlights'][0]['reason'] == 'strong punchline'


def test_generate_hook_package_raises_on_invalid_llm_shape():
    draft, cues = _draft_with_cues()
    with pytest.raises(ModelResponseInvalid):
        hooks.generate_hook_package(draft, cues, llm_fn=lambda *_: {'variants': []})


def test_scene_hook_role_and_audio_tracks_schema_and_nle_marker(tmp_path):
    source = tmp_path / 'raw.mp4'
    source.write_bytes(b'fake')
    draft = Draft(
        id='d-hook-nle',
        title='Hook NLE Test',
        aspect='portrait',
        layout='crop',
        scenes=[
            Scene(id='hook-1', label='하이라이트 먼저', role='hook', start=24.0, end=26.6, crop_x=0.65),
            Scene(id='s1', label='본편 시작', role='main', start=0.0, end=10.0, crop_x=0.5),
        ],
        audio_tracks=[
            AudioTrack(
                id='dub-en',
                kind='dubbing',
                language='en',
                file_rel='output/studio/stems/dub-en.wav',
                clip_start=0.0,
                gain_db=-1.5,
                provider='seed_audio_1_5',
            ),
        ],
    )
    assert draft.audio_tracks is not None and draft.audio_tracks[0].provider == 'seed_audio_1_5'
    ir = nle_export.build_nle_ir('p1', draft, source, {'width': 1920, 'height': 1080, 'fps': 30.0, 'duration': 40.0})
    assert ir.scenes[0].role == 'hook'
    assert ir.scenes[0].label.startswith('[HOOK]')
    assert '[HOOK]' in nle_export.render_premiere_xml(ir)
    assert '[HOOK]' in nle_export.render_edl(ir)


def test_http_hook_variants_route(monkeypatch):
    draft, _ = _draft_with_cues()
    monkeypatch.setattr(studio_api, 'project_or_404', lambda pid, db: object())
    monkeypatch.setattr(studio_api.store, 'read', lambda pid: {'drafts': [draft.model_dump()], 'output_variants': []})
    monkeypatch.setattr(
        'backend.services.studio.hooks.generate_hook_package',
        lambda body, cues, strategy_id=None: {
            'variants': [{'id': 'hook-contrarian', 'angle': 'contrarian', 'text': '인사말로 시작하지 마세요', 'recommended_style': 'editorial'}],
            'highlights': [{'id': 'H1', 'scene_id': 's2', 'start': 24.0, 'end': 26.6, 'clip_start': 24.0, 'duration': 2.6, 'quote': '클립의 90%는 첫 3초에서 끝납니다', 'reason': '하이라이트 문장'}],
        },
    )

    monkeypatch.setenv('AUTOCLIP_FLAGS', 'studio_hook_studio_v1=on')
    app = FastAPI()
    app.include_router(studio_api.router, prefix='/api/v1/studio')
    app.dependency_overrides[get_db] = lambda: None
    client = TestClient(app)

    res = client.post('/api/v1/studio/p1/hook-variants', json=draft.model_dump())
    assert res.status_code == 200
    body = res.json()
    assert body['variants'][0]['angle'] == 'contrarian'
    assert body['highlights'][0]['start'] == pytest.approx(24.0)


def test_http_hook_variants_feature_flag_kill_switch(monkeypatch):
    draft, _ = _draft_with_cues()
    monkeypatch.setenv('AUTOCLIP_FLAGS', 'studio_hook_studio_v1=off')
    app = FastAPI()
    app.include_router(studio_api.router, prefix='/api/v1/studio')
    app.dependency_overrides[get_db] = lambda: None
    client = TestClient(app)

    res = client.post('/api/v1/studio/p1/hook-variants', json=draft.model_dump())
    assert res.status_code == 503
    assert res.json()['detail']['code'] == 'disabled'
