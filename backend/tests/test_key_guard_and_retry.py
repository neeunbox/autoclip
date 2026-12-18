"""API 키 보호와 중복 게시 방지 회귀 테스트."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.services import publish_capabilities as caps
from backend.services import publish_records as rec_svc


def _record(status: str) -> dict:
    return {
        "record_id": "rec-x",
        "channel": "upload_post",
        "status": status,
        "platforms": ["youtube"],
        "results": [{"platform": "youtube", "status": status}],
    }


@pytest.mark.parametrize("status", ["completed", "scheduled", "submitted"])
def test_retry_refuses_records_that_did_not_fail(monkeypatch, status):
    monkeypatch.setattr(rec_svc, "find_record_file", lambda rid, project_id=None: (Path("x.json"), "p1", _record(status)))
    with pytest.raises(caps.PublishValidationError) as exc:
        rec_svc.retry_record("rec-x")
    assert exc.value.code == "not_retryable"


def test_available_models_never_sends_saved_key_to_request_base_url(monkeypatch):
    from backend.api.v1 import settings as settings_module
    from backend.api.v1 import settings_probe
    from backend.core import model_catalog

    seen = {}

    async def fake_list(provider, api_key, base_url, refresh):
        seen.update(api_key=api_key, base_url=base_url)
        return SimpleNamespace(catalog={}, as_dict=lambda: {})

    monkeypatch.setattr(model_catalog, "list_available_models", fake_list)
    monkeypatch.setattr(settings_module, "_load_raw_settings", lambda: object())
    monkeypatch.setattr(settings_probe, "_saved_provider_api_key", lambda s, p: "sk-saved")
    monkeypatch.setattr(settings_module, "_effective_llm_settings", lambda: {"provider": "openai", "base_url": "https://good.example/v1"})

    asyncio.run(settings_probe.get_available_models(provider="openai", base_url="https://evil.example/v1"))
    assert seen == {"api_key": "sk-saved", "base_url": ""}

    asyncio.run(settings_probe.get_available_models(provider="openai", base_url="https://good.example/v1/"))
    assert seen["base_url"] == "https://good.example/v1/"


def test_cli_override_never_writes_plaintext_key(tmp_path: Path, monkeypatch):
    from backend.core import llm_manager
    from backend.services import local_runner

    monkeypatch.setenv("AUTOCLIP_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("backend.core.path_utils.get_data_directory", lambda: tmp_path)
    monkeypatch.setattr(llm_manager, "_llm_manager", None, raising=False)
    try:
        info = local_runner.configure_llm(local_runner.LLMOverride(
            provider="openai", model="m", base_url="https://api.example.test/v1", api_key="sk-plaintext-123"))
    finally:
        monkeypatch.setattr(llm_manager, "_llm_manager", None, raising=False)
    files = list(tmp_path.glob("cli-settings-*.json"))
    assert len(files) == 1
    assert "sk-plaintext-123" not in files[0].read_text(encoding="utf-8")
    assert info.get("available")  # 로더가 봉인된 키를 다시 풀어 쓴다


def test_retry_refuses_explicit_platform_already_posted(monkeypatch):
    rec = _record("partial")
    rec["platforms"] = ["youtube", "tiktok"]
    rec["results"] = [{"platform": "youtube", "status": "completed"}, {"platform": "tiktok", "status": "failed"}]
    monkeypatch.setattr(rec_svc, "find_record_file", lambda rid, project_id=None: (Path("x.json"), "p1", rec))
    with pytest.raises(caps.PublishValidationError) as exc:
        rec_svc.retry_record("rec-x", platforms=["youtube"])
    assert exc.value.code == "not_retryable"


def test_retry_twice_sends_only_once(monkeypatch, tmp_path: Path):
    """재시도는 새 기록을 만들고 원래 기록은 '실패'로 남는다. 두 번째 재시도는 막혀야 한다."""
    path = tmp_path / "rec-x.json"
    path.write_text(json.dumps(_record("failed")), encoding="utf-8")
    monkeypatch.setattr(rec_svc, "find_record_file",
                        lambda rid, project_id=None: (path, "p1", json.loads(path.read_text(encoding="utf-8"))))
    monkeypatch.setattr(rec_svc, "validate_publish_request", lambda *a, **k: None)
    sent = []
    monkeypatch.setattr("backend.services.upload_post_publisher.start_publish",
                        lambda req: sent.append(req) or {"ok": True, "job_id": "j1", "status": "queued"})
    assert rec_svc.retry_record("rec-x")["ok"] is True
    with pytest.raises(caps.PublishValidationError) as exc:
        rec_svc.retry_record("rec-x")
    assert exc.value.code == "already_retried"
    assert len(sent) == 1


def test_retry_mark_is_undone_when_sending_fails(monkeypatch, tmp_path: Path):
    path = tmp_path / "rec-x.json"
    path.write_text(json.dumps(_record("failed")), encoding="utf-8")
    monkeypatch.setattr(rec_svc, "find_record_file",
                        lambda rid, project_id=None: (path, "p1", json.loads(path.read_text(encoding="utf-8"))))
    monkeypatch.setattr(rec_svc, "validate_publish_request", lambda *a, **k: None)

    def boom(req):
        raise RuntimeError("network")
    monkeypatch.setattr("backend.services.upload_post_publisher.start_publish", boom)
    with pytest.raises(RuntimeError):
        rec_svc.retry_record("rec-x")
    assert "retried_at" not in json.loads(path.read_text(encoding="utf-8"))
