"""
설정 엔드포인트는 데스크톱이 아닌 모드(Docker / 로컬 스크립트)에서도 쓸 수 있어야 한다(issue #100).

예전에는 GET/PUT /settings, /test-api, /current-provider 등이 모두 check_desktop_mode()에 막혀 400이 되어
Docker 사용자는 .env만 고칠 수 있었다. 여기서는 엔드포인트 함수를 직접 호출해 읽기, 쓰기, 핫 리로드, 환경 변수 표시가 모두 되는지 확인한다.
"""

import asyncio
import json

import pytest
from fastapi import HTTPException

from backend.core.desktop_config import DesktopPaths


@pytest.fixture
def web_mode(monkeypatch, tmp_path):
    for name in (
        "AUTOCLIP_DESKTOP_MODE", "AUTOCLIP_MODE", "TAURI_PLATFORM",
        "LLM_PROVIDER", "API_MODEL_NAME", "LLM_MODEL", "OPENAI_BASE_URL",
        "API_DASHSCOPE_API_KEY", "DASHSCOPE_API_KEY", "API_OPENAI_API_KEY", "OPENAI_API_KEY",
        "API_GEMINI_API_KEY", "GEMINI_API_KEY", "API_SILICONFLOW_API_KEY", "SILICONFLOW_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    from backend.api.v1 import settings as settings_api
    from backend.core import llm_manager as manager_module

    config = settings_api.get_desktop_config()
    monkeypatch.setattr(config, "paths", DesktopPaths(
        data_dir=tmp_path,
        cache_dir=tmp_path / "cache",
        temp_dir=tmp_path / "temp",
        database_url=f"sqlite:///{tmp_path / 'autoclip.db'}",
    ))

    # LLM 관리자는 같은 settings.json을 읽고 실제 사용자 폴더는 건드리지 않는다
    monkeypatch.setattr(manager_module.config_sync_service, "is_sync_needed", lambda: False)
    manager = manager_module.LLMManager(settings_file=tmp_path / "settings.json")
    monkeypatch.setattr(manager_module, "get_llm_manager", lambda: manager)

    assert settings_api.is_desktop_mode() is False
    return settings_api, tmp_path, manager


def _payload(settings_api, **api_overrides):
    api = {
        "api_keys": {"dashscope": "", "openai": "", "gemini": "AIza-test-key-1234567890", "siliconflow": ""},
        "api_provider": "gemini",
        "api_model": "gemini-2.5-flash",
    }
    api.update(api_overrides)
    return settings_api.DesktopSettings(api=settings_api.ApiSettings(**api))


def test_desktop_only_endpoints_still_guarded(web_mode):
    settings_api, _, _ = web_mode
    with pytest.raises(HTTPException) as exc:
        settings_api.check_desktop_mode()
    assert exc.value.status_code == 400


def test_get_settings_works_without_desktop_mode(web_mode):
    settings_api, tmp_path, _ = web_mode

    settings = asyncio.run(settings_api.get_settings())

    assert settings.api.api_provider == "dashscope"
    assert settings.paths is not None
    assert settings.paths.data_directory == str(tmp_path)


def test_get_settings_reflects_env_config_before_first_save(web_mode, monkeypatch):
    """Docker 사용자가 .env에 LLM_PROVIDER=gemini를 쓰면 설정 페이지 첫 화면에는 통의천문이 아니라 Gemini가 보여야 한다"""
    settings_api, _, manager = web_mode
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("API_MODEL_NAME", "gemini-2.5-flash")
    manager.settings = manager._load_settings()

    settings = asyncio.run(settings_api.get_settings())

    assert settings.api.api_provider == "gemini"
    assert settings.api.api_model == "gemini-2.5-flash"


def test_update_then_get_roundtrip_and_manager_reload(web_mode):
    settings_api, tmp_path, manager = web_mode
    assert manager.get_current_provider_info()["provider"] == "dashscope"

    result = asyncio.run(settings_api.update_settings(_payload(settings_api)))

    assert result["settings_file"] == str(tmp_path / "settings.json")
    from backend.core.secret_store import is_sealed, unseal_secret

    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["api"]["api_provider"] == "gemini"
    assert is_sealed(saved["api"]["api_keys"]["gemini"])
    assert unseal_secret(saved["api"]["api_keys"]["gemini"], data_dir=tmp_path) == "AIza-test-key-1234567890"

    reloaded = asyncio.run(settings_api.get_settings())
    assert reloaded.api.api_provider == "gemini"
    assert reloaded.api.api_model == "gemini-2.5-flash"

    # API 프로세스의 LLM 관리자는 즉시 바뀌고, worker 프로세스는 mtime으로 같은 다시 읽기 로직을 탄다
    info = manager.get_current_provider_info()
    assert info["provider"] == "gemini"
    assert info["model"] == "gemini-2.5-flash"


def test_current_provider_endpoint_works_without_desktop_mode(web_mode):
    settings_api, _, _ = web_mode
    asyncio.run(settings_api.update_settings(_payload(settings_api)))

    info = asyncio.run(settings_api.get_current_provider())

    assert info["provider"] == "gemini"
    assert info["model"] == "gemini-2.5-flash"


def test_test_api_endpoint_no_longer_requires_desktop_mode(web_mode):
    settings_api, _, _ = web_mode
    request = settings_api.TestApiRequest(provider="gemini", api_key="short")

    # 400으로 문전에서 막히지 않고 업무 검증(key가 너무 짧음)까지 도달했다
    result = asyncio.run(settings_api.test_api_connection(request))

    assert result["success"] is False
    assert "너무 짧" in result["error"]


def test_manager_error_log_omits_exception_payload(web_mode, monkeypatch, caplog):
    settings_api, _, manager = web_mode
    payload = 'fixture-private-content https://upstream.test/v1?key=fixture-private-key /private/fixture-user/file'

    def fail():
        raise RuntimeError(payload)

    monkeypatch.setattr(manager, 'get_current_provider_info', fail)
    with caplog.at_level('DEBUG', logger=settings_api.__name__):
        assert settings_api._effective_llm_settings() == {}
    assert 'RuntimeError' in caplog.text
    assert all(value not in caplog.text for value in (
        'fixture-private-content', 'https://', 'fixture-private-key', '/private/fixture-user/file',
    ))
