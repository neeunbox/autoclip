"""Regression tests for v1.7.3 99% Success Rate Wave 2 fixes."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.core import memory_guard
from backend.pipeline import clip_finder, json_salvage
from backend.pipeline.editorial_v2.discourse_index import build_discourse_document
from backend.pipeline.editorial_v2.narrative_finder import _parse_window_candidates
from backend.pipeline.quality import profile_for
from backend.services.studio import jobs, models
from backend.services.studio.jobs_parts import content_analysis, render_export


def test_json_salvage_recovers_fenced_trailing_comma_unescaped_newlines_and_truncated_arrays() -> None:
    # 1. Markdown fence + trailing comma + raw newline inside string
    dirty = """Here is your JSON output:
```json
{
  "clips": [
    {
      "start": 0,
      "end": 3,
      "title": "첫 번째 완결된 관점\n줄바꿈 포함",
      "score": 0.91,
    },
  ],
}
```
Hope this helps!"""
    parsed = json_salvage.salvage_json_payload(dirty)
    assert isinstance(parsed, dict)
    assert len(parsed["clips"]) == 1
    assert "첫 번째 완결된 관점" in parsed["clips"][0]["title"]

    # 2. Truncated mid-array after 2 complete objects (typical Gemini/Ollama max_tokens cutoff)
    truncated = (
        '{"clips": ['
        '{"start": 0, "end": 2, "title": "첫 번째 완전한 구간", "score": 0.9}, '
        '{"start": 3, "end": 5, "title": "두 번째 완전한 구간", "score": 0.85}, '
        '{"start": 6, "end": 9, "title": "세 번째는 잘림'
    )
    salvaged = json_salvage.salvage_json_payload(truncated)
    assert isinstance(salvaged, dict)
    assert len(salvaged["clips"]) == 2
    assert salvaged["clips"][0]["title"] == "첫 번째 완전한 구간"
    assert salvaged["clips"][1]["title"] == "두 번째 완전한 구간"

    # 3. Pure garbage still fails loudly
    with pytest.raises(ValueError):
        json_salvage.salvage_json_payload("not json at all without any objects")


def test_editorial_v2_and_clip_finder_parse_salvage_truncated_json_strings() -> None:
    subtitles = [
        {"index": 1, "start_time": "00:00:00,000", "end_time": "00:00:12,000", "text": "왜 많은 제품이 첫 주에 사용자를 대거 잃을까요?"},
        {"index": 2, "start_time": "00:00:12,200", "end_time": "00:00:26,000", "text": "사용자가 가치를 보기도 전에 무거운 설치 장벽을 세웠기 때문입니다."},
        {"index": 3, "start_time": "00:00:26,400", "end_time": "00:00:42,000", "text": "설치 단계를 정말 필요한 때로 미루자 첫 구매 전환이 곧바로 두 배가 됐습니다."},
    ]
    doc = build_discourse_document(subtitles, video_path=None)
    truncated = (
        '```json\n{"clips": ['
        '{"start": 0, "end": 2, "title": "첫 1분의 장벽 없애기", "thesis": "가치를 먼저 주고 구성 요소는 나중에 설치", "standalone_score": 0.92}, '
        '{"start": 1, "title": "잘림'
    )
    cands = _parse_window_candidates(truncated, 0, 2, doc, window_index=0)
    assert len(cands) == 1
    assert cands[0].title == "첫 1분의 장벽 없애기"

    rows = [{"start": r.start, "end": r.end, "text": r.text} for r in doc.rows]
    v1_clips = clip_finder._parse(truncated, 0, 2, rows, profile_for(doc.total_sec))
    assert len(v1_clips) == 1
    assert v1_clips[0]["title"] == "첫 1분의 장벽 없애기"


def test_memory_guard_clamps_whisper_threads_under_low_ram(monkeypatch) -> None:
    monkeypatch.setattr(memory_guard, "available_memory_mb", lambda: 1800)
    assert memory_guard.is_memory_constrained() is True
    assert memory_guard.recommended_whisper_cpu_threads() == 1

    monkeypatch.setattr(memory_guard, "available_memory_mb", lambda: 12000)
    monkeypatch.setattr(memory_guard, "total_memory_mb", lambda: 32768)
    assert memory_guard.is_memory_constrained() is False
    assert memory_guard.recommended_whisper_cpu_threads() >= 1


def test_render_export_reuses_completed_valid_mp4_and_rerenders_missing_file(tmp_path: Path, monkeypatch) -> None:
    draft = models.Draft(
        id="d-1",
        title="Reusable Clip",
        revision=1,
        aspect="portrait",
        scenes=[models.Scene(id="s-1", label="part", start=0.0, end=12.0)],
    )
    valid_mp4 = tmp_path / "done.mp4"
    valid_mp4.write_bytes(b"M" * 4096)

    completed_job = {
        "job_id": "job-existing",
        "status": "completed",
        "percent": 100,
        "draft_id": draft.id,
        "title": draft.title,
        "revision": draft.revision,
        "brand_outro": False,
        "template": "classic",
        "requested_template": "classic",
        "output_path": str(valid_mp4),
        "snapshot": draft.model_dump(),
    }
    state = {"jobs": [completed_job]}
    submitted: list[tuple] = []

    class _FakeStore:
        INSTANCE = "test-inst"
        lock = __import__("threading").RLock()

        @staticmethod
        def now():
            return "2026-12-09T00:00:00Z"

        @staticmethod
        def change(_pid, fn):
            return fn(state)

    class _FakeExecutor:
        def submit(self, *args, **kwargs):
            submitted.append((args, kwargs))

    monkeypatch.setattr(jobs, "store", _FakeStore())
    monkeypatch.setattr(jobs, "render_executor", _FakeExecutor())
    monkeypatch.setattr(
        "backend.services.output_branding.load_settings",
        lambda: SimpleNamespace(enabled=False),
    )

    # 1. Existing completed job with valid MP4 on disk -> reused without dispatching FFmpeg
    res = render_export.export("proj-1", draft, brand_outro=False)
    assert res["job_id"] == "job-existing"
    assert res["status"] == "completed"
    assert len(submitted) == 0

    # 2. If the file on disk is missing, export must NOT reuse it and must dispatch a fresh render
    valid_mp4.unlink()
    res2 = render_export.export("proj-1", draft, brand_outro=False)
    assert res2["job_id"] != "job-existing"
    assert res2["status"] == "queued"
    assert len(submitted) == 1


def test_content_drafts_rescues_empty_drafts_with_local_quick_cut_when_srt_exists(tmp_path: Path, monkeypatch) -> None:
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"fake-video")
    (tmp_path / "input.srt").write_text(
        "1\n00:00:00,000 --> 00:00:15,000\n첫 번째 완전한 설명입니다.\n\n"
        "2\n00:00:15,200 --> 00:00:32,000\n두 번째 완전한 설명으로 핵심 결론을 제시합니다.\n",
        encoding="utf-8",
    )

    plan = {
        "recommended_analysis": "subtitle",
        "preferences": {"goal": "content", "language": "source", "aspect": "portrait", "duration": 60},
        "source_duration": 35.0,
    }
    monkeypatch.setattr(jobs.store, "read", lambda _pid: {})
    monkeypatch.setattr(jobs, "run_content", lambda *args, **kwargs: [])
    monkeypatch.setattr(jobs.intelligence, "_probe", lambda _v: {"duration": 35.0, "audio": True})

    drafts = content_analysis._content_drafts("proj-rescue", plan, video, platforms=("douyin",))
    assert len(drafts) >= 1
    assert any(d.get("fallback_origin") == "local_quick_cut" for d in drafts)
