"""AutoClip을 opencode CLI에 연결합니다(opencode.json의 mcp 설정).

opencode(https://opencode.ai)의 로컬 MCP server는 설정 파일의 mcp 섹션에 작성합니다:

    {
      "mcp": {
        "autoclip": { "type": "local", "command": ["/abs/path/autoclip", "mcp"], "enabled": true }
      }
    }

- 전역 설정: `~/.config/opencode/opencode.json`(`OPENCODE_CONFIG` / `XDG_CONFIG_HOME`으로 경로 변경 가능)
- 프로젝트 설정: `<프로젝트>/opencode.json`; opencode는 여러 곳의 설정을 병합하며 프로젝트 설정이 전역을 덮어씁니다
- `.json`과 `.jsonc`가 함께 있으면 opencode는 json을 먼저 읽고 jsonc를 나중에 읽습니다(뒤쪽이 같은 이름의 키를 덮어씀):
  jsonc만 있으면 그 파일에 바로 쓰고, 둘 다 있으면서 jsonc에 이미 mcp 섹션이 있으면 쓰기를 거부합니다("쓰기는 성공했지만 실제로는 예전 설정이 로드되는" 상황을 방지)

해당 CLI: `autoclip mcp install opencode`(`--scope project`는 프로젝트 설정에 쓰고, `--print`는 조각만 출력).
이 모듈은 설정 읽기/쓰기와 명령 탐지만 수행하며 백엔드의 무거운 의존성을 import 하지 않아 CLI와 테스트에서 따로 쓰기 편합니다.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

OPENCODE_SCHEMA = "https://opencode.ai/config.json"
DEFAULT_SERVER_NAME = "autoclip"


def detect_server() -> Dict[str, Any]:
    """MCP server를 시작할 명령을 탐지합니다: PATH의 autoclip → autoclip-mcp → python -m backend.mcp_server."""
    exe = shutil.which("autoclip")
    if exe:
        return {"command": [exe, "mcp"], "cwd": None, "environment": None, "kind": "autoclip"}
    exe = shutil.which("autoclip-mcp")
    if exe:
        return {"command": [exe], "cwd": None, "environment": None, "kind": "autoclip-mcp"}
    repo_root = Path(__file__).resolve().parents[2]
    env = {"PYTHONPATH": str(repo_root)}
    cwd = str(repo_root) if (repo_root / "backend" / "mcp_server.py").is_file() else None
    return {
        "command": [sys.executable or "python", "-m", "backend.mcp_server"],
        "cwd": cwd,
        "environment": env,
        "kind": "module",
    }


def opencode_config_path(scope: str = "global", project_dir: Optional[Path] = None) -> Path:
    """대상 설정 파일: global → ~/.config/opencode/opencode.json; project → <디렉터리>/opencode.json."""
    if scope == "project":
        base = Path(project_dir).expanduser() if project_dir else Path.cwd()
        return base / "opencode.json"
    override = os.environ.get("OPENCODE_CONFIG")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return config_home / "opencode" / "opencode.json"


def build_entry(server: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """opencode `mcp` 섹션의 autoclip 항목(type=local)."""
    server = server or detect_server()
    entry: Dict[str, Any] = {"type": "local", "command": list(server["command"]), "enabled": True}
    if server.get("cwd"):
        entry["cwd"] = server["cwd"]
    if server.get("environment"):
        entry["environment"] = dict(server["environment"])
    return entry


def render_snippet(entry: Dict[str, Any], name: str = DEFAULT_SERVER_NAME) -> str:
    """opencode 설정에 수동으로 병합할 때 쓰는 JSON 조각."""
    return json.dumps({"mcp": {name: entry}}, ensure_ascii=False, indent=2)


def _strip_comments(text: str) -> str:
    """// 와 /* */ 주석을 제거합니다. 문자열(이스케이프 포함) 안의 내용은 건드리지 않습니다."""
    out: List[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] not in "\r\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_trailing_commas(text: str) -> str:
    """객체 / 배열 끝의 불필요한 쉼표를 제거합니다. 문자열 안의 쉼표는 건드리지 않습니다."""
    out: List[str] = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse_config_text(text: str) -> Tuple[Dict[str, Any], bool]:
    """opencode 설정 텍스트를 파싱하여 (data, JSONC 관대 모드를 거쳤는지 여부)를 반환합니다.

    먼저 엄격한 JSON으로 파싱하고, 실패하면 주석과 후행 쉼표를 허용합니다(opencode는 공식적으로 JSONC를 지원).
    둘 다 실패하면 json.JSONDecodeError를 발생시킵니다.
    """
    text = text.lstrip("\ufeff")  # Windows 편집기는 UTF-8 BOM을 붙일 수 있음
    try:
        data = json.loads(text)
        lenient = False
    except json.JSONDecodeError:
        data = json.loads(_strip_trailing_commas(_strip_comments(text)))
        lenient = True
    if not isinstance(data, dict):
        raise json.JSONDecodeError("opencode 설정의 최상위는 JSON 객체여야 합니다", text, 0)
    return data, lenient


def install_opencode(
    target: Path,
    *,
    server: Optional[Dict[str, Any]] = None,
    name: str = DEFAULT_SERVER_NAME,
    force: bool = False,
    discover_jsonc: bool = True,
) -> Dict[str, Any]:
    """autoclip을 opencode 설정에 씁니다(병합 쓰기: 다른 키는 건드리지 않고, 재설치해도 같은 이름 항목의 사용자 정의 필드를 유지).

    보고서를 반환합니다: ok / action / path / entry / snippet / backup / warnings / error / hint.
    action 값은 created / updated / unchanged / manual; manual = 파일을 쓰지 않았으며,
    사용자가 snippet을 수동으로 병합해야 함(설정 파싱 실패, 또는 주석이 있는데 force를 주지 않은 경우).
    discover_jsonc=False이면 target에 엄격하게 쓰며, OPENCODE_CONFIG로 명시한 파일에 사용합니다.
    """
    server = server or detect_server()
    entry = build_entry(server)
    report: Dict[str, Any] = {
        "ok": False,
        "action": "manual",
        "path": str(target),
        "entry": entry,
        "snippet": render_snippet(entry, name=name),
        "backup": None,
        "warnings": [],
        "error": None,
        "hint": None,
    }

    # opencode.json / opencode.jsonc가 함께 있으면 opencode는 json을 먼저 읽고 jsonc를 나중에 읽음(뒤쪽이 덮어씀):
    # jsonc만 있으면 jsonc에 씀; 둘 다 있고 jsonc에 이미 mcp 섹션이 있으면 쓰기를 거부하여 "성공했지만 적용되지 않는" 상황을 방지.
    write_target = target
    if discover_jsonc and target.name == "opencode.json":
        jsonc_path = target.with_name("opencode.jsonc")
        if jsonc_path.is_file():
            if not target.is_file():
                write_target = jsonc_path
            else:
                try:
                    jsonc_data, _ = parse_config_text(jsonc_path.read_text(encoding="utf-8-sig"))
                except Exception as e:  # noqa: BLE001
                    report.update(
                        error=f"같은 디렉터리의 opencode.jsonc를 파싱할 수 없습니다: {e}",
                        hint="opencode.jsonc가 opencode.json을 덮어씁니다. 먼저 이를 처리하거나 아래 조각을 수동으로 병합해 주세요",
                    )
                    return report
                if isinstance(jsonc_data.get("mcp"), dict):
                    report.update(
                        error="opencode.json과 opencode.jsonc가 함께 있고 jsonc에 이미 mcp 섹션이 있습니다(json을 덮어씀)."
                              "계속 쓰면 「성공했지만 실제로는 적용되지 않는」 상황이 생깁니다",
                        hint=f"설정을 하나만 남기거나, 아래 조각을 {jsonc_path.name}에 수동으로 병합해 주세요",
                    )
                    return report
    report["path"] = str(write_target)

    exists = write_target.is_file()
    data: Dict[str, Any] = {}
    lenient = False
    if exists:
        try:
            data, lenient = parse_config_text(write_target.read_text(encoding="utf-8-sig"))
        except Exception as e:  # noqa: BLE001
            report.update(error=f"기존 설정을 파싱할 수 없습니다: {e}", hint="실수로 삭제되는 것을 막기 위해 아래 조각을 설정에 수동으로 병합해 주세요")
            return report
        if lenient and not force:
            report.update(
                error="기존 설정에 주석 / 후행 쉼표(JSONC)가 있어 다시 쓰면 주석이 사라지므로 건드리지 않았습니다",
                hint=f"받아들일 수 있다면 --force를 붙여 다시 실행하세요({write_target.name}.bak으로 먼저 백업됨)",
            )
            return report
    if write_target is not target:
        report["warnings"].append("opencode.json을 찾지 못해 이번에는 opencode.jsonc에 썼습니다(우선순위가 더 높음)")

    mcp = data.get("mcp")
    if mcp is not None and not isinstance(mcp, dict):
        report.update(action="error", error="설정의 mcp 필드가 객체가 아니므로 변경하지 않았습니다", hint="mcp 필드를 수동으로 정리한 뒤 다시 시도해 주세요")
        return report
    mcp = dict(mcp or {})

    # 재설치는 설치기가 담당하는 필드(type / command / 모듈 대체용 cwd와 PYTHONPATH)만 갱신하고,
    # 같은 이름 항목 안의 사용자 자신의 environment, timeout, enabled 등 설정은 유지함.
    existing_entry = mcp.get(name)
    merged = entry
    if isinstance(existing_entry, dict):
        merged = dict(existing_entry)
        merged["type"] = entry["type"]
        merged["command"] = entry["command"]
        if server.get("kind") == "module":
            env = dict(merged.get("environment") or {})
            for k, v in (entry.get("environment") or {}).items():
                if k == "PYTHONPATH":
                    # 현재 설치 경로를 우선하면서 사용자의 추가 모듈 경로는 유지; 중복 설치 시 다시 추가하지 않음.
                    paths = env[k].split(os.pathsep) if env.get(k) else []
                    env[k] = os.pathsep.join([v, *(p for p in paths if p != v)])
                else:
                    env.setdefault(k, v)
            if env:
                merged["environment"] = env
            if entry.get("cwd"):
                merged["cwd"] = entry["cwd"]
    report["entry"] = merged
    report["snippet"] = render_snippet(merged, name=name)

    if exists and existing_entry == merged:
        report.update(ok=True, action="unchanged")
        return report

    data.setdefault("$schema", OPENCODE_SCHEMA)
    mcp[name] = merged
    data["mcp"] = mcp

    backup: Optional[Path] = None
    if exists:
        backup = write_target.with_name(write_target.name + ".bak")
        shutil.copy2(write_target, backup)
    write_target.parent.mkdir(parents=True, exist_ok=True)
    write_target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if lenient:
        report["warnings"].append(f"원래 설정의 주석 / 후행 쉼표는 유지되지 않았으며 순수 JSON으로 다시 썼습니다(백업: {backup})")
    if isinstance(existing_entry, dict) and existing_entry.get("enabled") is False:
        report["warnings"].append("기존 항목이 enabled=false여서 opencode가 로드하지 않습니다. 이번에는 이 필드를 변경하지 않았습니다")
    if server.get("kind") == "module":
        report["warnings"].append("PATH에 autoclip 명령이 없어 python -m backend.mcp_server로 대체했습니다(cwd / PYTHONPATH에 의존)")

    report.update(ok=True, action="updated" if exists else "created", backup=str(backup) if backup else None)
    return report
