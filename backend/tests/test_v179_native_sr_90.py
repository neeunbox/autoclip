"""Regression tests for v1.7.9 Native SR 90%+ breakthrough (3 local_quick_cut root causes)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from backend.core.failure_codes import UserFacingError
from backend.pipeline import clip_finder
from backend.pipeline.editorial_v2.closure_verifier import verify_and_close_candidates
from backend.pipeline.editorial_v2.contracts import AlignedCandidate, NarrativeCandidate
from backend.pipeline.editorial_v2.discourse_index import build_discourse_document
from backend.pipeline.editorial_v2.narrative_finder import discover_narrative_candidates
from backend.pipeline.quality import to_srt_time
from backend.services.studio.jobs_parts import content_analysis
from backend.services.studio.jobs_parts.recovery_policy import DEFAULT_RECOVERY_POLICY
from backend.services.studio.models import Preferences


def _make_long_srt(num_rows: int = 360, sec_per_row: float = 10.0) -> list[dict]:
    """Generate a ~60-minute SRT with realistic text length (~60 chars/row)."""
    rows = []
    for i in range(num_rows):
        s = i * sec_per_row
        e = s + sec_per_row - 0.5
        rows.append(
            {
                "index": i + 1,
                "start_time": to_srt_time(s),
                "end_time": to_srt_time(e),
                "text": f"인공지능과 제품 성장을 다룬 심층 인터뷰의 {i + 1}번째 핵심 관점이며, 구체적인 사례와 데이터 분석을 담았습니다.",
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Suite 1: Ollama / LM Studio bounded retries & compact local window cap
# ---------------------------------------------------------------------------

def test_local_model_v1_bounds_windows_and_prevents_retry_storm():
    """Local models (Ollama/LM Studio) cap windows (<=12) and total retries so a 60m video never spins 100+ calls."""
    srt = _make_long_srt(num_rows=360, sec_per_row=10.0)
    calls = {"count": 0}

    def _flaky_local_call(prompt, payload):
        calls["count"] += 1
        # First window returns 1 valid clip; all other windows return invalid JSON
        if calls["count"] == 1:
            first_row = int(payload["rows"].splitlines()[0].split("|", 1)[0])
            return json.dumps(
                {
                    "clips": [
                        {
                            "start": first_row,
                            "end": first_row + 5,
                            "title": "로컬 모델이 한 번에 찾은 핵심 관점",
                            "reason": "질문과 답이 온전하고 정보 밀도가 높음",
                            "score": 0.85,
                        }
                    ]
                },
                ensure_ascii=False,
            )
        return "not valid json from small local model"

    clips = clip_finder.find_clips(srt, _flaky_local_call, threshold=0.7, window=clip_finder.LOCAL_WINDOW)
    assert len(clips) >= 1
    assert clips[0]["score_source"] == "llm"
    # Without local window sampling + retry cap, 60m LOCAL_WINDOW would make 40-100+ calls.
    assert calls["count"] <= 18


def test_local_model_v2_bounds_windows_and_retries():
    """Editorial v2 narrative_finder also caps local windows (<=12) and retry budget."""
    srt = _make_long_srt(num_rows=300, sec_per_row=10.0)
    doc = build_discourse_document(srt)
    calls = {"count": 0}

    def _always_bad_local_call(prompt, payload):
        calls["count"] += 1
        return "broken json"

    with pytest.raises(clip_finder.ClipFinderError):
        discover_narrative_candidates(doc, _always_bad_local_call, window=clip_finder.LOCAL_WINDOW)
    # Strictly bounded: <= 12 sampled windows + <= 6 global local retries
    assert calls["count"] <= 18


# ---------------------------------------------------------------------------
# Suite 2: chatgpt_subscription vision_unavailable_subtitle_fallback -> native text LLM
# ---------------------------------------------------------------------------

def test_recovery_policy_allows_vision_unavailable_subtitle_fallback(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"mp4")
    (tmp_path / "input.srt").write_text("1\n00:00:00,000 --> 00:00:05,000\nhello\n", encoding="utf-8")

    err = UserFacingError("비전 서비스를 사용할 수 없음", code="vision_unavailable_subtitle_fallback")
    assert DEFAULT_RECOVERY_POLICY.can_fallback_visual_to_subtitle(err, video, {"analysis_preferences": {"analysis_mode": "auto"}}) is True


def test_visual_unready_or_empty_routes_to_native_text_llm_not_local_quick_cut(monkeypatch, tmp_path):
    """When chatgpt_subscription lacks vision (ready()=False) or visual yields 0 drafts,
    Studio must route to native text LLM (run_content) instead of dropping into local_quick_cut."""
    video = tmp_path / "video.mp4"
    video.write_bytes(b"mp4")
    (tmp_path / "input.srt").write_text(
        "1\n00:00:00,000 --> 00:00:35,000\n온전한 원본 자막 내용 설명입니다.\n",
        encoding="utf-8",
    )

    native_clips = [
        {
            "id": "1",
            "start_time": "00:00:00,000",
            "end_time": "00:00:35,000",
            "start_time_seconds": 0.0,
            "end_time_seconds": 35.0,
            "generated_title": "원본 텍스트 모델이 뽑은 하이라이트 관점",
            "recommend_reason": "관점이 분명하고 온전함",
            "final_score": 0.88,
            "score_source": "llm",
        }
    ]
    lqc_called = {"count": 0}

    fake_jobs = SimpleNamespace(
        store=SimpleNamespace(read=lambda pid: {}),
        intelligence=SimpleNamespace(
            ready=lambda: False,
            _probe=lambda v: {"duration": 60.0, "audio": True},
            validate_scenes=lambda scenes, dur: None,
        ),
        _can_fallback_visual_to_subtitle=lambda err, vid, plan: True,
        run_content=lambda pid, vid, *a, **kw: native_clips,
        _drafts_from_content_clips=lambda pid, clips, prefs, dur, **kw: [
            {"id": "d1", "title": clips[0]["generated_title"], "fallback_origin": None, "scenes": [{"start": 0.0, "end": 35.0}]}
        ],
    )
    monkeypatch.setattr(content_analysis, "jobs_facade", lambda: fake_jobs)
    monkeypatch.setattr(
        content_analysis,
        "_build_visual_local_quick_cut_drafts",
        lambda *a, **kw: (lqc_called.__setitem__("count", lqc_called["count"] + 1) or [{"fallback_origin": "local_quick_cut"}]),
    )

    plan = {
        "recommended_analysis": "visual",
        "source_duration": 60.0,
        "preferences": Preferences(goal="highlight").model_dump(),
        "analysis_preferences": {"analysis_mode": "auto"},
    }
    drafts = content_analysis._content_drafts("proj-chatgpt-sub", plan, video)
    assert len(drafts) == 1
    assert drafts[0]["fallback_origin"] is None
    assert plan["degrade_reason"] == "vision_unavailable_subtitle_fallback"
    assert lqc_called["count"] == 0


# ---------------------------------------------------------------------------
# Suite 3: DeepSeek / Gemini zero-retry soft-threshold Top-K fallback
# ---------------------------------------------------------------------------

def test_editorial_v2_soft_threshold_preserves_valid_native_clips_when_strict_verifier_rejects_all(monkeypatch):
    """If DeepSeek/Gemini returns valid aligned clips (retry=0) and strict verifier rejects all of them,
    soft-threshold Top-K fallback preserves the best native LLM clips instead of emptying to local_quick_cut."""
    srt = _make_long_srt(num_rows=30, sec_per_row=5.0)
    doc = build_discourse_document(srt)

    cand1 = NarrativeCandidate(
        title="핵심 통찰 1: 제품 성장의 본질",
        reason="논리가 분명하고 온전함",
        thesis="성장은 유지율에서 나온다",
        start_row=2,
        end_row=8,
        start_quote="",
        end_quote="",
        payoff_quote="",
        standalone_score=0.78,
        arc_type="insight",
        window_index=0,
    )
    cand2 = NarrativeCandidate(
        title="핵심 통찰 2: 수익화의 완성",
        reason="사례가 구체적임",
        thesis="핵심 경험부터 잘 만든다",
        start_row=12,
        end_row=18,
        start_quote="",
        end_quote="",
        payoff_quote="",
        standalone_score=0.64,
        arc_type="story",
        window_index=0,
    )
    aligned = [
        AlignedCandidate(candidate=cand1, aligned_start_row=2, aligned_end_row=8, start_sec=10.0, end_sec=44.5),
        AlignedCandidate(candidate=cand2, aligned_start_row=12, aligned_end_row=18, start_sec=60.0, end_sec=94.5),
    ]

    # Force strict deterministic verifier to reject every candidate
    from backend.pipeline.editorial_v2 import closure_verifier as cv
    from backend.pipeline.editorial_v2.contracts import VerificationVerdict

    monkeypatch.setattr(
        cv,
        "_verify_candidate_deterministic",
        lambda d, a: VerificationVerdict(
            action="reject",
            start_row=a.aligned_start_row,
            end_row=a.aligned_end_row,
            start_sec=a.start_sec,
            end_sec=a.end_sec,
            standalone_score=a.candidate.standalone_score,
            reason="strict_rule_reject",
        ),
    )

    final_clips, report = verify_and_close_candidates(doc, aligned, call=None, max_clips=5, threshold=0.7)
    assert report["soft_threshold_fallback_used"] is True
    assert len(final_clips) == 2
    assert all(c.score_source == "llm" for c in final_clips)
    assert final_clips[0].title == "핵심 통찰 1: 제품 성장의 본질"


def test_clip_finder_parse_soft_fallback_keeps_valid_short_llm_clips():
    """clip_finder._parse keeps valid >=5s LLM clips via soft fallback instead of raising no valid clips."""
    srt = _make_long_srt(num_rows=40, sec_per_row=3.0)
    rows = [{"start": i * 3.0, "end": i * 3.0 + 2.8, "text": f"{i}번째 내용 문장입니다."} for i in range(40)]
    profile = clip_finder.profile_from_srt(srt)
    # 12s clip is shorter than strict min_allowed on longer profiles, but >= 5s and valid row range
    raw = json.dumps(
        {
            "clips": [
                {"start": 2, "end": 5, "title": "핵심 명언 풀이", "reason": "알찬 내용으로 고민을 정확히 짚음", "score": 0.82},
            ]
        },
        ensure_ascii=False,
    )
    parsed = clip_finder._parse(raw, 0, 39, rows, profile)
    assert len(parsed) == 1
    assert parsed[0]["title"] == "핵심 명언 풀이"


def test_local_413_after_split_budget_exhausted_drops_only_offending_window():
    """When local split budget is exhausted, a later HTTP 413 window drops cleanly instead of aborting earlier succeeded windows."""
    srt = _make_long_srt(num_rows=360, sec_per_row=10.0)
    calls = {"count": 0}

    class _Http413Error(Exception):
        status_code = 413

    def _mixed_local_call(prompt, payload):
        calls["count"] += 1
        if calls["count"] == 1:
            first_row = int(payload["rows"].splitlines()[0].split("|", 1)[0])
            return json.dumps(
                {
                    "clips": [
                        {
                            "start": first_row,
                            "end": first_row + 5,
                            "title": "앞 창에서 이미 성공한 결과",
                            "reason": "반드시 유지하고, 뒤이은 413 때문에 통째로 지워지면 안 됨",
                            "score": 0.9,
                        }
                    ]
                },
                ensure_ascii=False,
            )
        raise _Http413Error("413 context length exceeded")

    clips = clip_finder.find_clips(srt, _mixed_local_call, threshold=0.7, window=clip_finder.LOCAL_WINDOW)
    assert len(clips) >= 1
    assert clips[0]["generated_title"] == "앞 창에서 이미 성공한 결과"


def test_visual_empty_subtitle_fallback_propagates_hard_stop_errors(monkeypatch, tmp_path):
    """Hard stops (401/403/invalid_key/cancellation/budget) during visual->subtitle fallback must propagate, never salvage into LQC."""
    video = tmp_path / "video.mp4"
    video.write_bytes(b"mp4")
    (tmp_path / "input.srt").write_text("1\n00:00:00,000 --> 00:00:35,000\nhello\n", encoding="utf-8")

    fake_jobs = SimpleNamespace(
        store=SimpleNamespace(read=lambda pid: {}),
        intelligence=SimpleNamespace(
            ready=lambda: True,
            _probe=lambda v: {"duration": 60.0, "audio": True},
        ),
        analyze=lambda v, prefs, **kw: ([], {}),
        make_drafts=lambda events, prefs, instr, **kw: [],
        _can_fallback_visual_to_subtitle=lambda err, vid, plan: True,
        run_content=lambda pid, vid, *a, **kw: (_ for _ in ()).throw(UserFacingError("invalid api key", code="invalid_key")),
    )
    monkeypatch.setattr(content_analysis, "jobs_facade", lambda: fake_jobs)

    plan = {
        "recommended_analysis": "visual",
        "source_duration": 60.0,
        "preferences": Preferences(goal="highlight").model_dump(),
        "analysis_preferences": {"analysis_mode": "auto"},
    }
    with pytest.raises(UserFacingError) as exc_info:
        content_analysis._content_drafts("proj-hard-stop", plan, video)
    assert exc_info.value.code == "invalid_key"
