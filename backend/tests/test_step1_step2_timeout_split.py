"""Red-first regressions for Step 1 outline and Step 2 timeline timeout/context-length chunk splitting."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.pipeline import step1_outline, step2_timeline
from backend.pipeline.failures import PipelineFailure


def _make_long_srt(count: int = 16) -> str:
    blocks = []
    for idx in range(1, count + 1):
        start_s = (idx - 1) * 10
        end_s = idx * 10
        sh, sm, ss = start_s // 3600, (start_s % 3600) // 60, start_s % 60
        eh, em, es = end_s // 3600, (end_s % 3600) // 60, end_s % 60
        line = f"제{idx}단락은 인공지능 실무 적용의 핵심 경험과 사례를 다룹니다." * 3
        blocks.append(f"{idx}\n{sh:02d}:{sm:02d}:{ss:02d},000 --> {eh:02d}:{em:02d}:{es:02d},000\n{line}\n")
    return "\n".join(blocks)


def _http_error(status: int, message: str) -> Exception:
    exc = RuntimeError(message)
    exc.status_code = status
    return exc


def test_step1_splits_large_chunk_on_timeout_and_recovers_both_halves(tmp_path, monkeypatch):
    prompt = tmp_path / "outline.txt"
    prompt.write_text("개요 추출", encoding="utf-8")
    seen_lengths: list[int] = []

    class SplitLLM:
        def call_with_retry(self, _prompt, input_data=None, **_kw):
            text = (input_data or {}).get("text", "")
            seen_lengths.append(len(text))
            if len(text) >= 1000:
                raise TimeoutError("read timeout on oversized chunk")
            if "제1단락" in text:
                return json.dumps([{"title": "전반부 핵심 관점", "subtopics": ["사례 1"]}], ensure_ascii=False)
            return json.dumps([{"title": "후반부 핵심 관점", "subtopics": ["사례 2"]}], ensure_ascii=False)

    monkeypatch.setattr(step1_outline, "LLMClient", lambda: SplitLLM())
    extractor = step1_outline.OutlineExtractor(metadata_dir=tmp_path / "meta", prompt_files={"outline": prompt})
    srt = tmp_path / "long.srt"
    srt.write_text(_make_long_srt(16), encoding="utf-8")

    outlines = extractor.extract_outline(srt)
    titles = [o["title"] for o in outlines]
    assert titles == ["전반부 핵심 관점", "후반부 핵심 관점"]
    assert len(seen_lengths) == 3
    assert seen_lengths[0] >= 1000
    assert seen_lengths[1] < seen_lengths[0] and seen_lengths[2] < seen_lengths[0]


def test_step1_splits_large_chunk_on_context_too_long_and_keeps_surviving_half(tmp_path, monkeypatch):
    prompt = tmp_path / "outline.txt"
    prompt.write_text("개요 추출", encoding="utf-8")

    class HalfSurvivesLLM:
        def call_with_retry(self, _prompt, input_data=None, **_kw):
            text = (input_data or {}).get("text", "")
            if len(text) >= 1000:
                raise _http_error(413, "maximum context length exceeded")
            if "제1단락" in text:
                return json.dumps([{"title": "살아남은 전반부 주제", "subtopics": ["요점"]}], ensure_ascii=False)
            raise TimeoutError("second half timed out")

    monkeypatch.setattr(step1_outline, "LLMClient", lambda: HalfSurvivesLLM())
    extractor = step1_outline.OutlineExtractor(metadata_dir=tmp_path / "meta", prompt_files={"outline": prompt})
    srt = tmp_path / "long.srt"
    srt.write_text(_make_long_srt(16), encoding="utf-8")

    outlines = extractor.extract_outline(srt)
    assert [o["title"] for o in outlines] == ["살아남은 전반부 주제"]


def test_step1_does_not_split_auth_error_on_large_chunk(tmp_path, monkeypatch):
    prompt = tmp_path / "outline.txt"
    prompt.write_text("개요 추출", encoding="utf-8")
    calls = 0

    class AuthFailLLM:
        def call_with_retry(self, _prompt, input_data=None, **_kw):
            nonlocal calls
            calls += 1
            raise _http_error(401, "invalid_api_key")

    monkeypatch.setattr(step1_outline, "LLMClient", lambda: AuthFailLLM())
    extractor = step1_outline.OutlineExtractor(metadata_dir=tmp_path / "meta", prompt_files={"outline": prompt})
    srt = tmp_path / "long.srt"
    srt.write_text(_make_long_srt(16), encoding="utf-8")

    with pytest.raises(PipelineFailure) as caught:
        extractor.extract_outline(srt)
    assert calls == 1
    assert caught.value.upstream_error_type == "invalid_key"


def _make_step2_fixture(tmp_path: Path, entry_count: int = 16):
    prompt = tmp_path / "timeline.txt"
    prompt.write_text("타임라인 추출", encoding="utf-8")
    meta = tmp_path / "meta"
    meta.mkdir(parents=True, exist_ok=True)
    srt_chunks = meta / "step1_srt_chunks"
    srt_chunks.mkdir(parents=True, exist_ok=True)
    entries = []
    for idx in range(1, entry_count + 1):
        s = (idx - 1) * 10
        e = idx * 10
        entries.append({
            "index": idx,
            "start_time": f"00:{s // 60:02d}:{s % 60:02d},000",
            "end_time": f"00:{e // 60:02d}:{e % 60:02d},000",
            "text": f"제{idx}문장은 시스템 구조와 장애 대응 설계를 설명합니다." * 2,
        })
    (srt_chunks / "chunk_0.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    outlines = [
        {"title": "구조 설계", "subtopics": ["장애 대응"], "chunk_index": 0},
        {"title": "실무 적용", "subtopics": ["대량 동시 처리"], "chunk_index": 0},
    ]
    extractor = step2_timeline.TimelineExtractor(metadata_dir=meta, prompt_files={"timeline": prompt})
    return extractor, outlines


def test_step2_splits_large_srt_chunk_on_timeout_and_deduplicates(tmp_path):
    extractor, outlines = _make_step2_fixture(tmp_path, entry_count=16)
    seen_lengths: list[int] = []

    def fake_call(_prompt, input_data=None, **_kw):
        srt_text = (input_data or {}).get("srt_text", "")
        seen_lengths.append(len(srt_text))
        if len(srt_text) >= 1200:
            raise TimeoutError("read timed out")
        if "제1문장" in srt_text:
            return json.dumps([
                {"outline": "구조 설계", "start_time": "00:00:00,000", "end_time": "00:00:50,000", "content": ["장애 대응"]},
                {"outline": "경계 주제", "start_time": "00:01:00,000", "end_time": "00:01:30,000", "content": ["겹침"]},
            ], ensure_ascii=False)
        return json.dumps([
            {"outline": "경계 주제", "start_time": "00:01:00,000", "end_time": "00:01:30,000", "content": ["겹침"]},
            {"outline": "실무 적용", "start_time": "00:01:30,000", "end_time": "00:02:30,000", "content": ["대량 동시 처리"]},
        ], ensure_ascii=False)

    extractor.llm_client.call_with_retry = fake_call
    result = extractor.extract_timeline(outlines)
    assert [item["outline"] for item in result] == ["구조 설계", "경계 주제", "실무 적용"]
    assert len(seen_lengths) == 3
    assert extractor.extraction_report["chunks"][0]["outcome"] == "parsed"


def test_step2_splits_large_srt_chunk_on_context_too_long_and_keeps_surviving_half(tmp_path):
    extractor, outlines = _make_step2_fixture(tmp_path, entry_count=16)

    def fake_call(_prompt, input_data=None, **_kw):
        srt_text = (input_data or {}).get("srt_text", "")
        if len(srt_text) >= 1200:
            raise _http_error(413, "context_length_exceeded")
        if "제1문장" in srt_text:
            return json.dumps([
                {"outline": "구조 설계", "start_time": "00:00:00,000", "end_time": "00:00:50,000", "content": ["장애 대응"]},
            ], ensure_ascii=False)
        raise TimeoutError("second half timed out")

    extractor.llm_client.call_with_retry = fake_call
    result = extractor.extract_timeline(outlines)
    assert [item["outline"] for item in result] == ["구조 설계"]
    assert extractor.extraction_report["chunks"][0]["outcome"] == "parsed"


def test_step2_does_not_split_auth_error_on_large_chunk(tmp_path):
    extractor, outlines = _make_step2_fixture(tmp_path, entry_count=16)
    calls = 0

    def fake_call(_prompt, input_data=None, **_kw):
        nonlocal calls
        calls += 1
        raise _http_error(401, "invalid_api_key")

    extractor.llm_client.call_with_retry = fake_call
    result = extractor.extract_timeline(outlines)
    assert result == []
    assert calls == 1
    assert extractor.extraction_report["chunks"][0]["outcome"] == "call_failed"
    assert extractor.extraction_report["chunks"][0]["upstream_error_type"] == "invalid_key"


def test_is_splittable_rejects_permanent_401_even_with_context_length_text():
    exc = _http_error(401, "invalid_api_key; maximum context length is 8192")
    assert step1_outline.is_splittable_chunk_error(exc) is False


def test_step1_timeout_split_runs_within_real_llm_manager_chunk_budget(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from backend.core.llm_manager import LLMManager

    monkeypatch.setattr("time.sleep", lambda _s: None)
    prompt = tmp_path / "outline.txt"
    prompt.write_text("개요 추출", encoding="utf-8")

    manager = LLMManager.__new__(LLMManager)
    manager._reload_if_settings_changed = lambda: None
    manager._snapshot_call_route = lambda: SimpleNamespace(settings={"model_source": "user"})
    seen_lengths: list[int] = []

    def fake_call(_prompt, input_data=None, **_kw):
        text = (input_data or {}).get("text", "")
        seen_lengths.append(len(text))
        if len(text) >= 1000:
            raise TimeoutError("parent timeout")
        if "제1단락" in text:
            return json.dumps([{"title": "예산 내 전반부", "subtopics": ["하나"]}], ensure_ascii=False)
        return json.dumps([{"title": "예산 내 후반부", "subtopics": ["둘"]}], ensure_ascii=False)

    manager.call = fake_call
    monkeypatch.setattr(step1_outline, "LLMClient", lambda: SimpleNamespace(call_with_retry=manager.call_with_retry))

    extractor = step1_outline.OutlineExtractor(metadata_dir=tmp_path / "meta", prompt_files={"outline": prompt})
    srt = tmp_path / "long.srt"
    srt.write_text(_make_long_srt(16), encoding="utf-8")

    outlines = extractor.extract_outline(srt)
    assert [o["title"] for o in outlines] == ["예산 내 전반부", "예산 내 후반부"]
    assert len(seen_lengths) == 3


def test_step2_truncated_json_finish_reason_length_triggers_split(tmp_path):
    from backend.core import llm_usage

    extractor, outlines = _make_step2_fixture(tmp_path, entry_count=16)
    seen_lengths: list[int] = []

    def fake_call(_prompt, input_data=None, **_kw):
        srt_text = (input_data or {}).get("srt_text", "")
        seen_lengths.append(len(srt_text))
        if len(srt_text) >= 1200:
            llm_usage.set_last_finish_reason("length")
            return '[{"outline": "구조 설계", "start_time": "00:00:00,000"'  # truncated invalid JSON
        llm_usage.set_last_finish_reason("stop")
        if "제1문장" in srt_text:
            return json.dumps([
                {"outline": "구조 설계", "start_time": "00:00:00,000", "end_time": "00:00:50,000", "content": ["장애 대응"]},
            ], ensure_ascii=False)
        return json.dumps([
            {"outline": "실무 적용", "start_time": "00:01:30,000", "end_time": "00:02:30,000", "content": ["대량 동시 처리"]},
        ], ensure_ascii=False)

    extractor.llm_client.call_with_retry = fake_call
    result = extractor.extract_timeline(outlines)
    assert [item["outline"] for item in result] == ["구조 설계", "실무 적용"]
    assert len(seen_lengths) == 3
    assert extractor.extraction_report["chunks"][0]["outcome"] == "parsed"


def test_step1_splittable_chunk_preserves_candidate_progression_on_rate_limit(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from backend.core import llm_degrade
    from backend.core.llm_manager import LLMManager

    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(llm_degrade, "candidates_for_call", lambda _s: ("m1", "m2", "m3"))
    prompt = tmp_path / "outline.txt"
    prompt.write_text("개요 추출", encoding="utf-8")

    manager = LLMManager.__new__(LLMManager)
    manager._reload_if_settings_changed = lambda: None
    manager._snapshot_call_route = lambda: SimpleNamespace(settings={"model_source": "preset"})
    visited: list[str] = []

    def fake_call(_prompt, input_data=None, *, model=None, **_kw):
        visited.append(str(model))
        if model in {"m1", "m2"}:
            err = RuntimeError("rate_limit_exceeded")
            err.status_code = 429
            err.code = "rate_limit_exceeded"
            raise err
        return json.dumps([{"title": "세 번째 후보 성공", "subtopics": ["복구"]}], ensure_ascii=False)

    manager.call = fake_call
    monkeypatch.setattr(step1_outline, "LLMClient", lambda: SimpleNamespace(call_with_retry=manager.call_with_retry))

    extractor = step1_outline.OutlineExtractor(metadata_dir=tmp_path / "meta", prompt_files={"outline": prompt})
    srt = tmp_path / "long.srt"
    srt.write_text(_make_long_srt(16), encoding="utf-8")

    outlines = extractor.extract_outline(srt)
    assert visited == ["m1", "m2", "m3"]
    assert [o["title"] for o in outlines] == ["세 번째 후보 성공"]


def test_step1_left_half_503_does_not_starve_right_half_under_chunk_cap(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from backend.core.llm_manager import LLMManager

    monkeypatch.setattr("time.sleep", lambda _s: None)
    prompt = tmp_path / "outline.txt"
    prompt.write_text("개요 추출", encoding="utf-8")

    manager = LLMManager.__new__(LLMManager)
    manager._reload_if_settings_changed = lambda: None
    manager._snapshot_call_route = lambda: SimpleNamespace(settings={"model_source": "user"})

    def fake_call(_prompt, input_data=None, **_kw):
        text = (input_data or {}).get("text", "")
        if len(text) >= 1000:
            raise TimeoutError("parent timeout")
        if "제1단락" in text:
            err = RuntimeError("service_unavailable")
            err.status_code = 503
            raise err
        return json.dumps([{"title": "오른쪽 절반 생존", "subtopics": ["최소 보장"]}], ensure_ascii=False)

    manager.call = fake_call
    monkeypatch.setattr(step1_outline, "LLMClient", lambda: SimpleNamespace(call_with_retry=manager.call_with_retry))

    extractor = step1_outline.OutlineExtractor(metadata_dir=tmp_path / "meta", prompt_files={"outline": prompt})
    srt = tmp_path / "long.srt"
    srt.write_text(_make_long_srt(16), encoding="utf-8")

    outlines = extractor.extract_outline(srt)
    assert [o["title"] for o in outlines] == ["오른쪽 절반 생존"]


def test_step2_empty_truncated_response_triggers_split(tmp_path):
    from backend.core import llm_usage

    extractor, outlines = _make_step2_fixture(tmp_path, entry_count=16)

    def fake_call(_prompt, input_data=None, **_kw):
        srt_text = (input_data or {}).get("srt_text", "")
        if len(srt_text) >= 1200:
            llm_usage.set_last_finish_reason("length")
            return ""
        llm_usage.set_last_finish_reason("stop")
        if "제1문장" in srt_text:
            return json.dumps([
                {"outline": "구조 설계", "start_time": "00:00:00,000", "end_time": "00:00:50,000", "content": ["장애 대응"]},
            ], ensure_ascii=False)
        return json.dumps([
            {"outline": "실무 적용", "start_time": "00:01:30,000", "end_time": "00:02:30,000", "content": ["대량 동시 처리"]},
        ], ensure_ascii=False)

    extractor.llm_client.call_with_retry = fake_call
    result = extractor.extract_timeline(outlines)
    assert [item["outline"] for item in result] == ["구조 설계", "실무 적용"]
