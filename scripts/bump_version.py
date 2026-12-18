#!/usr/bin/env python3
"""
버전 번호를 한꺼번에 바꾸고 CHANGELOG를 롤링한다. 주간 업데이트용.

    python scripts/bump_version.py 1.3.0            # 파일 수정 + CHANGELOG 롤링, 커밋은 하지 않음
    python scripts/bump_version.py 1.3.0 --commit   # 이어서 git commit(tag는 찍지 않으며, tag는 사람이 찍음)
    python scripts/bump_version.py --check          # 각 위치의 버전 번호가 일치하는지만 검사(CI에서 사용 가능)

수정 대상:
  src-tauri/tauri.conf.json  "version"
  src-tauri/Cargo.toml       version = "..." ([package] 섹션)
  src-tauri/Cargo.lock       autoclip-desktop의 version
  pyproject.toml             version = "..." ([project] 섹션)
  server.json                최상위 "version"과 packages[].version
  mcpb/manifest.json         "version"
  mcpb/pyproject.toml        [project] version과 autoclip-mcp==... 의존성 버전
  backend/core/desktop_config.py  AUTOCLIP_APP_VERSION의 폴백 값
  backend/__init__.py        CLI / MCP의 __version__
  CHANGELOG.md               [未发布] → [X.Y.Z] - YYYY-MM-DD，그다음 빈 [未发布]를 삽입; 하단 compare 링크

`--check` 은 데스크톱 셸, Cargo, 데스크톱 폴백 값, __version__이 모두 X.Y.Z여야 한다.
pyproject의 배포 버전은 이와 같아도 되고, 같은 X.Y.Z의 PEP 440 post 릴리스여도 된다
(예: 제품 1.5.7, PyPI 1.5.7.post1). 다음번에 `bump_version.py X.Y.Z` 를 실행하면
pyproject도 새 제품 버전으로 함께 되돌린다.

표준 라이브러리만 사용한다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_URL = "https://github.com/zhouxiaoka/autoclip"

TAURI_CONF = ROOT / "src-tauri" / "tauri.conf.json"
CARGO_TOML = ROOT / "src-tauri" / "Cargo.toml"
CARGO_LOCK = ROOT / "src-tauri" / "Cargo.lock"
PYPROJECT = ROOT / "pyproject.toml"
SERVER_JSON = ROOT / "server.json"
MCPB_MANIFEST = ROOT / "packaging" / "mcpb" / "manifest.json"
MCPB_PYPROJECT = ROOT / "packaging" / "mcpb" / "pyproject.toml"
DESKTOP_CONFIG = ROOT / "backend" / "core" / "desktop_config.py"
PACKAGE_INIT = ROOT / "backend" / "__init__.py"
CHANGELOG = ROOT / "docs" / "CHANGELOG.md"

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
LOCK_VERSION = re.compile(r'(^name = "autoclip-desktop"\nversion = ")[^"]+("$)', re.MULTILINE)
MCPB_DEP_VERSION = re.compile(r'("autoclip-mcp==)[^"]+(")')
PYPROJECT_KEY = "pyproject.toml"
PYPI_VERSION_KEYS = frozenset({"pyproject.toml", "server.json:package", "mcpb/pyproject.toml:dep"})


def pypi_version_matches_product(product: str, pypi: str) -> bool:
    """PyPI 배포 번호가 제품 버전과 같거나, 1.5.7.post1 같은 post 릴리스인 경우."""
    if not SEMVER.fullmatch(product or ""):
        return False
    if pypi == product:
        return True
    return re.fullmatch(re.escape(product) + r"\.post[1-9]\d*", pypi or "") is not None


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _write(p: Path, s: str) -> None:
    p.write_text(s, encoding="utf-8")


# ------------------------------------------------------------------ readers ---

def current_versions() -> dict[str, str]:
    out: dict[str, str] = {}
    out["tauri.conf.json"] = json.loads(_read(TAURI_CONF))["version"]

    m = re.search(r'^\[package\][^\[]*?^version\s*=\s*"([^"]+)"', _read(CARGO_TOML), re.MULTILINE | re.DOTALL)
    out["Cargo.toml"] = m.group(1) if m else "?"

    m = LOCK_VERSION.search(_read(CARGO_LOCK))
    out["Cargo.lock"] = m.group(0).split('version = "', 1)[1].rstrip('"') if m else "?"

    m = re.search(r'^\[project\][^\[]*?^version\s*=\s*"([^"]+)"', _read(PYPROJECT), re.MULTILINE | re.DOTALL)
    out["pyproject.toml"] = m.group(1) if m else "?"

    if SERVER_JSON.is_file():
        srv = json.loads(_read(SERVER_JSON))
        out["server.json"] = str(srv.get("version") or "?")
        pkgs = srv.get("packages") or []
        out["server.json:package"] = str(pkgs[0].get("version") or "?") if pkgs and isinstance(pkgs[0], dict) else "?"

    if MCPB_MANIFEST.is_file():
        out["mcpb/manifest.json"] = str(json.loads(_read(MCPB_MANIFEST)).get("version") or "?")

    if MCPB_PYPROJECT.is_file():
        mcpb_text = _read(MCPB_PYPROJECT)
        m = re.search(r'^\[project\][^\[]*?^version\s*=\s*"([^"]+)"', mcpb_text, re.MULTILINE | re.DOTALL)
        out["mcpb/pyproject.toml"] = m.group(1) if m else "?"
        m_dep = MCPB_DEP_VERSION.search(mcpb_text)
        out["mcpb/pyproject.toml:dep"] = m_dep.group(0).split("==", 1)[1].rstrip('"') if m_dep else "?"

    m = re.search(r'os\.getenv\("AUTOCLIP_APP_VERSION",\s*"([^"]+)"\)', _read(DESKTOP_CONFIG))
    out["desktop_config.py"] = m.group(1) if m else "?"
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', _read(PACKAGE_INIT), re.MULTILINE)
    out["backend/__init__.py"] = m.group(1) if m else "?"
    return out


# ------------------------------------------------------------------ writers ---

def set_version(new: str) -> None:
    conf = json.loads(_read(TAURI_CONF))
    conf["version"] = new
    _write(TAURI_CONF, json.dumps(conf, ensure_ascii=False, indent=2) + "\n")

    def _sub_section(text: str, section: str) -> str:
        # 지정한 [section] 섹션의 첫 version =만 바꾸고, 의존성 표의 version은 건드리지 않는다
        pattern = re.compile(rf'(^\[{re.escape(section)}\][^\[]*?^version\s*=\s*")[^"]+(")', re.MULTILINE | re.DOTALL)
        new_text, n = pattern.subn(rf"\g<1>{new}\g<2>", text, count=1)
        if n != 1:
            raise SystemExit(f"[{section}] 섹션에서 version 필드를 찾지 못했습니다")
        return new_text

    _write(CARGO_TOML, _sub_section(_read(CARGO_TOML), "package"))
    locked, n = LOCK_VERSION.subn(rf'\g<1>{new}\g<2>', _read(CARGO_LOCK), count=1)
    if n != 1:
        raise SystemExit("Cargo.lock에서 autoclip-desktop 버전을 찾지 못했습니다")
    _write(CARGO_LOCK, locked)
    _write(PYPROJECT, _sub_section(_read(PYPROJECT), "project"))

    if SERVER_JSON.is_file():
        srv = json.loads(_read(SERVER_JSON))
        srv["version"] = new
        for pkg in srv.get("packages") or []:
            if isinstance(pkg, dict) and pkg.get("identifier") == "autoclip-mcp":
                pkg["version"] = new
        _write(SERVER_JSON, json.dumps(srv, ensure_ascii=False, indent=2) + "\n")

    if MCPB_MANIFEST.is_file():
        manifest = json.loads(_read(MCPB_MANIFEST))
        manifest["version"] = new
        _write(MCPB_MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    if MCPB_PYPROJECT.is_file():
        mcpb_text = _sub_section(_read(MCPB_PYPROJECT), "project")
        mcpb_text, dep_n = MCPB_DEP_VERSION.subn(rf'\g<1>{new}\g<2>', mcpb_text, count=1)
        if dep_n != 1:
            raise SystemExit("mcpb/pyproject.toml에서 autoclip-mcp== 의존성 버전을 찾지 못했습니다")
        _write(MCPB_PYPROJECT, mcpb_text)

    dc = _read(DESKTOP_CONFIG)
    dc_new, n = re.subn(r'(os\.getenv\("AUTOCLIP_APP_VERSION",\s*")[^"]+(")', rf"\g<1>{new}\g<2>", dc, count=1)
    if n != 1:
        raise SystemExit("desktop_config.py에서 AUTOCLIP_APP_VERSION 폴백 값을 찾지 못했습니다")
    _write(DESKTOP_CONFIG, dc_new)
    package, n = re.subn(r'(^__version__\s*=\s*")[^"]+("$)', rf"\g<1>{new}\g<2>", _read(PACKAGE_INIT), count=1, flags=re.MULTILINE)
    if n != 1:
        raise SystemExit("backend/__init__.py에서 __version__을 찾지 못했습니다")
    _write(PACKAGE_INIT, package)


def roll_changelog(new: str, today: str) -> None:
    text = _read(CHANGELOG)
    if f"## [{new}]" in text:
        print(f"CHANGELOG에 이미 [{new}]가 있어 롤링을 건너뜁니다")
        return
    if "## [未发布]" not in text:
        raise SystemExit("CHANGELOG.md에 `## [未发布]` 섹션이 없습니다")

    text = text.replace(
        "## [未发布]",
        f"## [未发布]\n\n_(이번 주에는 아직 변경 없음)_\n\n## [{new}] - {today}",
        1,
    )

    # 하단 링크: Unreleased를 새 tag로 향하게 하고 새 버전의 compare 링크를 추가
    prev = None
    m = re.search(r"^- \[Unreleased\]: .*/compare/v([\d.]+)\.\.\.HEAD$", text, re.MULTILINE)
    if m:
        prev = m.group(1)
        text = re.sub(
            r"^- \[Unreleased\]: .*$",
            f"- [Unreleased]: {REPO_URL}/compare/v{new}...HEAD",
            text,
            count=1,
            flags=re.MULTILINE,
        )
        link = (f"- [{new}]: {REPO_URL}/compare/v{prev}...v{new}" if prev != new
                else f"- [{new}]: {REPO_URL}/releases/tag/v{new}")
        text = text.replace(
            f"- [Unreleased]: {REPO_URL}/compare/v{new}...HEAD",
            f"- [Unreleased]: {REPO_URL}/compare/v{new}...HEAD\n{link}",
            1,
        )
    _write(CHANGELOG, text)


# --------------------------------------------------------------------- main ---

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version", nargs="?", help="새 버전 번호, 예: 1.3.0")
    ap.add_argument("--check", action="store_true", help="각 위치의 버전 번호가 일치하는지만 검사")
    ap.add_argument("--commit", action="store_true", help="수정 후 git commit -m 'chore: release vX.Y.Z'")
    ap.add_argument("--date", default=dt.datetime.now(tz=dt.timezone.utc).astimezone().date().isoformat(), help="CHANGELOG에 쓸 날짜, 기본값은 오늘")
    args = ap.parse_args(argv)

    versions = current_versions()
    if args.check or not args.version:
        product_versions = {k: v for k, v in versions.items() if k not in PYPI_VERSION_KEYS}
        distinct = set(product_versions.values())
        pypi = versions.get(PYPROJECT_KEY, "")
        pypi_versions = {k: v for k, v in versions.items() if k in PYPI_VERSION_KEYS}
        for k, v in versions.items():
            print(f"{k:24s} {v}")
        product = next(iter(distinct)) if len(distinct) == 1 else ""
        if (
            len(distinct) != 1
            or not pypi_version_matches_product(product, pypi)
            or any(v != pypi for v in pypi_versions.values())
        ):
            print("버전 번호가 일치하지 않습니다", file=sys.stderr)
            return 1
        if pypi == product:
            print(f"일치: {product}")
        else:
            print(f"일치: 제품 {product}, PyPI {pypi}")
        return 0

    new = args.version.lstrip("v")
    if not SEMVER.match(new):
        raise SystemExit(f"버전 번호는 X.Y.Z 형식이어야 합니다: {args.version}")

    set_version(new)
    roll_changelog(new, args.date)
    print(f"{', '.join(versions)}을(를) {new}(으)로 바꿨고 CHANGELOG를 [{new}] - {args.date}(으)로 롤링했습니다")

    if args.commit:
        candidates = (
            TAURI_CONF, CARGO_TOML, CARGO_LOCK, PYPROJECT,
            SERVER_JSON, MCPB_MANIFEST, MCPB_PYPROJECT,
            DESKTOP_CONFIG, PACKAGE_INIT, CHANGELOG,
        )
        files = [str(p.relative_to(ROOT)) for p in candidates if p.is_file()]
        subprocess.run(["git", "add", *files], cwd=ROOT, check=True)
        subprocess.run(["git", "commit", "-m", f"chore: release v{new}"], cwd=ROOT, check=True)
        print("비공개 후보 소스를 커밋했습니다. 다음 단계: 후보 브랜치를 푸시하고 tag 없는 Desktop Build를 실행하세요. 두 플랫폼 제품 검수와 Internal Acceptance를 통과한 뒤에야 검수된 커밋에 검수 영수증이 포함된 tag를 만듭니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
