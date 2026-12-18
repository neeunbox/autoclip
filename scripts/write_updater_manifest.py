#!/usr/bin/env python3
"""서명된 업데이트 산출물을 Tauri updater의 latest.json으로 쓴다.

GitHub Release 다운로드 URL은 파일 이름의 공백을 점으로 바꾸므로, 여기서도 같은 규칙으로 URL을 만든다.
어떤 플랫폼에 산출물이나 .sig가 없으면 그 플랫폼을 건너뛰고, 플랫폼이 하나도 없으면 파일을 쓰지 않는다(종료 코드 0).
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

REPO_DEFAULT = "zhouxiaoka/autoclip"


def github_asset_url(repo: str, tag: str, filename: str) -> str:
    safe = filename.replace(" ", ".")
    return f"https://github.com/{repo}/releases/download/{tag}/{safe}"


def read_signature(artifact: Path) -> Optional[str]:
    sig = Path(str(artifact) + ".sig")
    if not sig.is_file():
        return None
    text = sig.read_text(encoding="utf-8").strip()
    return text or None


def collect_platforms(
    *,
    repo: str,
    tag: str,
    artifacts: dict[str, Optional[Path]],
) -> dict[str, dict[str, str]]:
    platforms: dict[str, dict[str, str]] = {}
    for platform, path in artifacts.items():
        if path is None:
            continue
        if not path.is_file():
            raise SystemExit(f"산출물을 찾을 수 없습니다: {path}")
        signature = read_signature(path)
        if not signature:
            print(f"NOTE: {platform} 건너뜀({path.name}.sig 없음)")
            continue
        platforms[platform] = {
            "signature": signature,
            "url": github_asset_url(repo, tag, path.name),
        }
    return platforms


def _version_section(text: str, version: str) -> str | None:
    ver = version.lstrip("v")
    match = re.search(
        rf"^## \[{re.escape(ver)}\][^\n]*\n(.*?)(?=^## \[|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        return None
    return match.group(1).strip()


def _highlights(section: str) -> str | None:
    """`### 用户更新要点` 或 `### 要点` 부터 다음 `##` / `###` 제목 사이의 본문이며 제목 줄은 포함하지 않는다."""
    match = re.search(
        r"^### (?:用户更新要点|要点)[^\n]*\n(.*?)(?=^#{2,3} |\Z)",
        section,
        re.MULTILINE | re.DOTALL,
    )
    if not match:
        return None
    return match.group(1).strip()


def _cap(body: str, limit: int) -> str:
    if len(body) <= limit:
        return body
    return body[:limit].rstrip() + "…"


def changelog_notes(version: str, changelog: Path, limit: int = 1200) -> str:
    """`### 要点`이 있으면 그 본문만 쓰고, 없으면 버전 단락의 앞 limit개 문자를 쓴다. 해당 버전이 없으면 빈 문자열."""
    if not changelog.is_file():
        return ""
    section = _version_section(changelog.read_text(encoding="utf-8"), version)
    if section is None:
        return ""
    highlights = _highlights(section)
    if highlights is not None:
        return _cap(highlights, limit)
    return _cap(section, limit)


def build_manifest(
    *,
    version: str,
    notes: str,
    pub_date: str,
    platforms: dict[str, dict[str, str]],
) -> dict:
    return {
        "version": version.lstrip("v"),
        "notes": notes,
        "pub_date": pub_date,
        "platforms": platforms,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Write Tauri updater latest.json")
    parser.add_argument("--version", required=True, help="앱 버전, 예: 1.2.2 또는 v1.2.2")
    parser.add_argument("--tag", help="GitHub Release tag, 기본값 v{version}")
    parser.add_argument("--notes", default="", help="업데이트 설명, --changelog에 해당 단락이 있으면 변경 이력을 우선함")
    parser.add_argument("--changelog", type=Path, help="CHANGELOG.md, 해당 버전 단락을 뽑아 notes에 기록")
    parser.add_argument("--repo", default=REPO_DEFAULT)
    parser.add_argument("--out", required=True, help="latest.json 출력 경로")
    parser.add_argument("--pub-date", help="ISO-8601, 기본값은 현재 UTC")
    parser.add_argument("--darwin-aarch64", type=Path)
    parser.add_argument("--darwin-x86_64", type=Path)
    parser.add_argument("--windows-x86_64", type=Path)
    parser.add_argument("--linux-x86_64", type=Path)
    args = parser.parse_args()

    version = args.version.lstrip("v")
    tag = args.tag or f"v{version}"
    notes = args.notes
    if args.changelog:
        from_log = changelog_notes(version, args.changelog)
        if from_log:
            notes = from_log
    if not notes:
        notes = f"AutoClip Desktop v{version}"
    pub_date = args.pub_date or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )
    artifacts = {
        "darwin-aarch64": args.darwin_aarch64,
        "darwin-x86_64": args.darwin_x86_64,
        "windows-x86_64": args.windows_x86_64,
        "linux-x86_64": args.linux_x86_64,
    }
    platforms = collect_platforms(repo=args.repo, tag=tag, artifacts=artifacts)
    if not platforms:
        print("NOTE: 서명된 플랫폼이 없어 latest.json을 쓰지 않습니다(업데이트 확인은 정상적으로 실패 처리됨)")
        return 0

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = build_manifest(version=version, notes=notes, pub_date=pub_date, platforms=platforms)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK wrote {out} ({', '.join(platforms)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
