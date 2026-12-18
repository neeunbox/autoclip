"""Tauri updater latest.json 생성."""
import importlib.util
import json
import re
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "write_updater_manifest.py"
_SPEC = importlib.util.spec_from_file_location("write_updater_manifest", _SCRIPT)
assert _SPEC and _SPEC.loader
_mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_mod)


def test_github_asset_url_replaces_spaces():
    url = _mod.github_asset_url("zhouxiaoka/autoclip", "v1.2.2", "AutoClip Desktop_1.2.2_x64-setup.exe")
    assert url.endswith("/AutoClip.Desktop_1.2.2_x64-setup.exe")
    assert " " not in url


def test_collect_platforms_skips_unsigned(tmp_path: Path):
    artifact = tmp_path / "AutoClip.Desktop_1.2.2_aarch64.app.tar.gz"
    artifact.write_bytes(b"app")
    platforms = _mod.collect_platforms(
        repo="zhouxiaoka/autoclip",
        tag="v1.2.2",
        artifacts={"darwin-aarch64": artifact, "windows-x86_64": None},
    )
    assert platforms == {}


def test_collect_platforms_includes_signed(tmp_path: Path):
    artifact = tmp_path / "AutoClip.Desktop_1.2.2_aarch64.app.tar.gz"
    artifact.write_bytes(b"app")
    Path(str(artifact) + ".sig").write_text("minisign-signature\n", encoding="utf-8")
    platforms = _mod.collect_platforms(
        repo="zhouxiaoka/autoclip",
        tag="v1.2.2",
        artifacts={"darwin-aarch64": artifact},
    )
    assert platforms["darwin-aarch64"]["signature"] == "minisign-signature"
    assert platforms["darwin-aarch64"]["url"].endswith(
        "/releases/download/v1.2.2/AutoClip.Desktop_1.2.2_aarch64.app.tar.gz"
    )


def _notes_before_highlights(version: str, changelog: Path, limit: int = 1200) -> str:
    """2026-10-21 이전의 추출 방식: 버전 구간 전체를 쓰고 limit을 넘으면 글자 단위로 자른다."""
    text = changelog.read_text(encoding="utf-8")
    ver = version.lstrip("v")
    match = re.search(
        rf"^## \[{re.escape(ver)}\][^\n]*\n(.*?)(?=^## \[|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        return ""
    body = match.group(1).strip()
    if len(body) <= limit:
        return body
    return body[:limit].rstrip() + "…"


def test_changelog_notes_uses_only_highlights(tmp_path: Path):
    log = tmp_path / "CHANGELOG.md"
    log.write_text(
        "## [1.5.7] - 2026-10-21\n\n"
        "### 要点\n\n"
        "사용자에게 보여 줄 설명입니다.\n\n"
        "- 첫 번째 항목\n"
        "- 두 번째 항목\n\n"
        "### 详细改动\n\n"
        "- 엔지니어링 세부 사항 llm_auth_invalid\n\n"
        "## [1.5.6] - 2026-10-01\n\n"
        "- 이전 버전\n",
        encoding="utf-8",
    )
    notes = _mod.changelog_notes("1.5.7", log)
    assert notes == "사용자에게 보여 줄 설명입니다.\n\n- 첫 번째 항목\n- 두 번째 항목"
    assert "### 要点" not in notes
    assert "llm_auth_invalid" not in notes
    assert "이전 버전" not in notes


def test_changelog_notes_without_highlights_matches_the_old_window(tmp_path: Path):
    body = "- 이전 동작 " + ("甲" * 2000)
    log = tmp_path / "CHANGELOG.md"
    log.write_text(
        "## [1.5.7] - 2026-10-21\n\n"
        f"{body}\n\n"
        "## [1.5.6] - 2026-10-01\n\n"
        "- 다음 구간\n",
        encoding="utf-8",
    )
    notes = _mod.changelog_notes("v1.5.7", log)
    assert notes == _notes_before_highlights("v1.5.7", log)
    assert notes == body[:1200].rstrip() + "…"
    assert "다음 구간" not in notes


def test_changelog_notes_caps_a_long_highlights_block(tmp_path: Path):
    highlights = "测" * 1500
    log = tmp_path / "CHANGELOG.md"
    log.write_text(
        "## [1.5.7] - 2026-10-21\n\n"
        "### 要点\n\n"
        f"{highlights}\n\n"
        "### 详细改动\n\n"
        "- 나오면 안 됨\n",
        encoding="utf-8",
    )
    notes = _mod.changelog_notes("1.5.7", log)
    assert notes == ("测" * 1200) + "…"
    assert len(notes) == 1201
    assert "나오면 안 됨" not in notes
    assert "### 要点" not in notes


def test_changelog_notes_uses_only_that_version(tmp_path: Path):
    log = tmp_path / "CHANGELOG.md"
    log.write_text(
        "## [1.4.0] - 2026-09-22\n\n- 앱 내 업데이트 알림\n\n## [1.3.1] - 2026-09-21\n\n- 이전 버전\n",
        encoding="utf-8",
    )
    notes = _mod.changelog_notes("v1.4.0", log)
    assert "앱 내 업데이트 알림" in notes
    assert "이전 버전" not in notes
    assert _mod.changelog_notes("9.9.9", log) == ""


def test_changelog_notes_supports_bilingual_user_highlights_section(tmp_path: Path):
    log = tmp_path / "CHANGELOG.md"
    log.write_text(
        "## [1.6.2] - 2026-11-26\n\n"
        "### 用户更新要点\n\n"
        "#### 中文\n"
        "- 모델 연결 안정성 수정\n\n"
        "#### English\n"
        "- Improved model connection stability\n\n"
        "### 详细改动\n\n"
        "- 내부 SQLite NullPool 구현 세부 사항\n",
        encoding="utf-8",
    )
    notes = _mod.changelog_notes("1.6.2", log)
    assert "#### 中文" in notes
    assert "#### English" in notes
    assert "Improved model connection stability" in notes
    assert "NullPool" not in notes


def test_build_manifest_strips_v_prefix():
    payload = _mod.build_manifest(
        version="v1.2.2",
        notes="hello",
        pub_date="2026-09-07T00:00:00Z",
        platforms={"darwin-aarch64": {"signature": "sig", "url": "https://example.com/a"}},
    )
    assert payload["version"] == "1.2.2"
    assert json.loads(json.dumps(payload))["version"] == "1.2.2"


def test_release_notes_renders_english_first_then_chinese():
    import scripts.release_notes as release_notes

    body = release_notes.build("v1.6.4")
    en_idx = body.index("## English")
    zh_idx = body.index("## 中文")
    dl_en_idx = body.index("### Download & Install")
    dl_zh_idx = body.index("### 下载与安装")
    assert en_idx < dl_en_idx < zh_idx < dl_zh_idx
    assert "### Highlights" in body[en_idx:zh_idx]
    assert "### What's New" in body[en_idx:zh_idx]
    assert "### Fixes & Improvements" in body[en_idx:zh_idx]
    assert "### 更新要点" in body[zh_idx:]
    assert "### 추가" in body[zh_idx:]
    assert "### 수정 및 개선" in body[zh_idx:]
    # Legacy Chinese-detailed changelog entry still splits highlights cleanly
    legacy = release_notes.build("v1.6.3")
    assert legacy.index("## English") < legacy.index("## 中文")
    assert "### Highlights" in legacy[: legacy.index("## 中文")]
    assert "### 추가" in legacy[legacy.index("## 中文") :]
