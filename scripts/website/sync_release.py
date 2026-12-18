#!/usr/bin/env python3
"""공식 사이트의 「현재 정식 버전」 정보를 GitHub Release와 동기화한다.

draft도 prerelease도 아닌 Release만 받는다. tag를 주지 않으면
``/releases/latest``(GitHub의 Latest, 프리릴리스 제외)를 사용한다. 명시한 tag가 여전히
프리릴리스나 초안이면 바로 실패하며 파일은 바꾸지 않는다. 플랫폼 설치 패키지가 없어도 마찬가지로 실패하고, 페이지는 마지막으로 성공한 정식 버전을 유지한다.

바꾸는 것: 다운로드 링크, 설치 패키지 크기, 홈 페이지 버전 안내, noscript 소개, 게시 튜토리얼의
「현재 정식 버전」, llms 요약의 현재 버전과 크기,``data/release.json``、
위 페이지들의 sitemap lastmod.

바꾸지 않는 것: 사례 이름, 기능이 처음 등장한 버전(예: 자 v1.3.2, 1.4 게임 비주얼,
1.5.0 첫 출력 사례).

    python3 scripts/sync_release.py
    python3 scripts/sync_release.py v1.5.8
    python3 scripts/sync_release.py --check
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = "zhouxiaoka/autoclip"
SITE = "https://zhouxiaoka.github.io/autoclip_intro/"
VERSION = r"\d+\.\d+\.\d+"
MAC_ASSET = re.compile(rf"^AutoClip\.Desktop_(?P<ver>{VERSION})_aarch64\.dmg$")
WIN_ASSET = re.compile(rf"^AutoClip\.Desktop_(?P<ver>{VERSION})_x64-setup\.exe$")
CLI_ASSET = re.compile(rf"^autoclip-(?P<ver>{VERSION})-cli-mcp\.zip$")

# 게시 튜토리얼 8개 언어에서 「현재 정식 버전」이 있는 위치. 과거 버전 「自 v1.3.2」는 이 패턴에 포함되지 않는다.
PUBLISH_SLOTS = (
    (rf"现为 v{VERSION}", "现为 v{version}"),
    (rf"current release \(v{VERSION}\)", "current release (v{version})"),
    (rf"現在 v{VERSION}", "現在 v{version}"),
    (rf"지금 v{VERSION}", "지금 v{version}"),
    (rf"versión actual \(v{VERSION}\)", "versión actual (v{version})"),
    (rf"versão atual \(v{VERSION}\)", "versão atual (v{version})"),
    (rf"сейчас v{VERSION}", "сейчас v{version}"),
    (rf"version actuelle \(v{VERSION}\)", "version actuelle (v{version})"),
)

SITEMAP_LOCS = (
    f"{SITE}",
    f"{SITE}en/",
    f"{SITE}guides/publish/",
    f"{SITE}llms.txt",
    f"{SITE}llms-full.txt",
)


def site_root_from(start: Path) -> Path:
    for candidate in (start, *start.parents):
        if (candidate / "index.html").is_file() and (candidate / "llms.txt").is_file():
            return candidate
    raise SystemExit("공식 사이트 루트 디렉터리를 찾을 수 없습니다(index.html과 llms.txt가 필요)")


def fail(message: str) -> None:
    raise SystemExit(message)


def fetch_release(tag: str | None, opener=None) -> dict:
    url = f"https://api.github.com/repos/{REPO}/releases/" + (f"tags/{tag}" if tag else "latest")
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "autoclip-intro-sync",
            "Cache-Control": "no-cache",
        },
    )
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with (opener or urllib.request.urlopen)(req, timeout=30) as resp:
            payload = json.load(resp)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        fail(f"GitHub Release API를 사용할 수 없어 페이지는 그대로 유지합니다:{exc.__class__.__name__}")
    if not isinstance(payload, dict):
        fail("GitHub Release API가 알아볼 수 없는 내용을 반환해 페이지는 그대로 유지합니다")
    return payload


def require_stable(release: dict, requested_tag: str | None) -> str:
    tag = str(release.get("tag_name") or "")
    if not re.fullmatch(rf"v{VERSION}", tag):
        fail(f"알아볼 수 없는 tag를 거부합니다: {tag or '(비어 있음)'}")
    if requested_tag and requested_tag != tag:
        fail(f"요청한 tag {requested_tag}와 API가 반환한 {tag}가 달라 페이지는 그대로 유지합니다")
    if release.get("draft") or release.get("prerelease"):
        kind = "초안" if release.get("draft") else "프리릴리스"
        fail(f"{kind} {tag}을(를) 거부합니다. 공식 사이트는 정식 Latest만 따르므로 페이지는 그대로 유지합니다")
    return tag[1:]


def pick_assets(release: dict, version: str) -> dict[str, dict]:
    found: dict[str, dict] = {}
    patterns = {"mac": MAC_ASSET, "win": WIN_ASSET, "cli": CLI_ASSET}
    for asset in release.get("assets") or []:
        name = str(asset.get("name") or "")
        for key, pattern in patterns.items():
            match = pattern.match(name)
            if not match:
                continue
            if match.group("ver") != version:
                fail(f"{release.get('tag_name')} 의 {name} 버전이 tag와 달라 페이지는 그대로 유지합니다")
            size = asset.get("size")
            url = asset.get("browser_download_url")
            if not isinstance(size, int) or size <= 0 or not url:
                fail(f"{name}의 크기 또는 다운로드 주소가 없어 페이지는 그대로 유지합니다")
            found[key] = {
                "name": name,
                "bytes": size,
                "size_mb": round(size / 1024 / 1024),
                "url": url,
            }
    missing = [key for key in ("mac", "win") if key not in found]
    if missing:
        fail(
            f"{release.get('tag_name')} 데스크톱 설치 패키지 {missing}이(가) 없습니다."
            "해당 플랫폼 빌드가 실패했거나 아직 업로드 중일 수 있어 페이지는 그대로 유지합니다"
        )
    ordered = {key: found[key] for key in ("mac", "win", "cli") if key in found}
    return ordered


def release_document(release: dict, version: str, assets: dict[str, dict]) -> dict:
    return {
        "source": "github-release",
        "repository": REPO,
        "tag": release["tag_name"],
        "version": version,
        "draft": False,
        "prerelease": False,
        "published_at": release.get("published_at") or "",
        "html_url": release.get("html_url") or f"https://github.com/{REPO}/releases/tag/{release['tag_name']}",
        "download_page": f"https://github.com/{REPO}/releases/latest",
        "assets": assets,
    }


def _sub_count(pattern: str, repl, text: str, minimum: int, label: str) -> str:
    updated, count = re.subn(pattern, repl, text)
    if count < minimum:
        fail(f"{label}이(가) {count}곳만 발견되었고 최소 {minimum}곳이 필요합니다. 페이지가 잘못 써지는 것을 막기 위해 이번에는 파일을 바꾸지 않습니다")
    return updated


def patch_index(html: str, version: str, assets: dict[str, dict]) -> str:
    html = _sub_count(
        rf"(?<=/v){VERSION}(?=/)",
        version,
        html,
        2,
        "다운로드 링크",
    )
    html = _sub_count(
        rf"(?<=Desktop_){VERSION}(?=_)",
        version,
        html,
        2,
        "설치 패키지 파일 이름",
    )
    html = _sub_count(
        rf'("softwareVersion": "){VERSION}(")',
        rf"\g<1>{version}\2",
        html,
        1,
        "softwareVersion",
    )
    html = _sub_count(
        rf"(data-i18n=\"hero\.note\">)v{VERSION}",
        rf"\g<1>v{version}",
        html,
        1,
        "hero.note 기본 문구",
    )
    html = _sub_count(
        rf"(['\"]hero\.note['\"]\s*:\s*['\"])v{VERSION}",
        rf"\g<1>v{version}",
        html,
        2,
        "hero.note 문구",
    )
    html = _sub_count(rf"当前版本 {VERSION}", f"当前版本 {version}", html, 1, "중문 소개 버전")
    html = _sub_count(rf"v{VERSION} for Windows", f"v{version} for Windows", html, 1, "영문 소개 버전")
    sizes = iter((assets["mac"]["size_mb"], assets["win"]["size_mb"]))

    def _size(match: re.Match) -> str:
        try:
            size = next(sizes)
        except StopIteration:
            fail("다운로드 카드의 크기 표기가 두 곳보다 많아 페이지는 그대로 유지합니다")
        return f"{match.group(1)}v{version} · {size} MB</span>"

    html, count = re.subn(
        rf'(<span class="ver">)v{VERSION} · \d+ MB</span>',
        _size,
        html,
    )
    if count != 2:
        fail(f"다운로드 카드 크기가 {count}곳에서 발견되었고 2곳이어야 합니다. 페이지는 그대로 유지합니다")
    return html


def patch_publish(html: str, version: str) -> str:
    for pattern, template in PUBLISH_SLOTS:
        html = _sub_count(pattern, template.format(version=version), html, 1, f"게시 튜토리얼 {pattern}")
    if len(re.findall(r"自 v1\.3\.2", html)) < 1:
        fail("게시 튜토리얼에서 「自 v1.3.2」가 사라져 중단했습니다")
    return html


def patch_llms(text: str, version: str) -> str:
    text = _sub_count(rf"Version {VERSION} ships", f"Version {version} ships", text, 1, "llms.txt 영문 버전")
    text = _sub_count(rf"(?<=。){VERSION}(?= 同时提供)", version, text, 1, "llms.txt 중문 버전")
    return text


def patch_llms_full(text: str, version: str, assets: dict[str, dict], published_at: str) -> str:
    day = published_at[:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}T.*", published_at or "") else None
    if day:
        text = _sub_count(r"(?<=Updated: )\d{4}-\d{2}-\d{2}", day, text, 1, "llms-full 업데이트 날짜")
    text = _sub_count(
        rf"## Current product \({VERSION}\)",
        f"## Current product ({version})",
        text,
        1,
        "llms-full 현재 버전 제목",
    )
    text = _sub_count(
        rf"macOS ~\d+ MB, Windows ~\d+ MB",
        f"macOS ~{assets['mac']['size_mb']} MB, Windows ~{assets['win']['size_mb']} MB",
        text,
        1,
        "llms-full 설치 패키지 크기",
    )
    text = _sub_count(rf"(?<=。){VERSION}(?= 提供 Windows)", version, text, 1, "llms-full 중문 버전")
    if "Official AutoClip 1.5.0" not in text or "same 1.5 pipeline" not in text:
        fail("llms-full의 과거 사례나 1.5 파이프라인 서술이 바뀌어 중단했습니다")
    return text


def patch_sitemap(xml: str, day: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return xml
    for loc in SITEMAP_LOCS:
        pattern = rf"(<loc>{re.escape(loc)}</loc>\s*<lastmod>)\d{{4}}-\d{{2}}-\d{{2}}(</lastmod>)"
        xml, count = re.subn(pattern, rf"\g<1>{day}\2", xml, count=1)
        if count != 1:
            fail(f"sitemap에 {loc}이(가) 없어 페이지는 그대로 유지합니다")
    return xml


def render(root: Path, release: dict, requested_tag: str | None = None) -> dict[str, str]:
    version = require_stable(release, requested_tag)
    assets = pick_assets(release, version)
    document = release_document(release, version, assets)
    published = document["published_at"]
    day = published[:10] if published else ""
    files = {
        "index.html": patch_index((root / "index.html").read_text(encoding="utf-8"), version, assets),
        "guides/publish/index.html": patch_publish(
            (root / "guides/publish/index.html").read_text(encoding="utf-8"), version
        ),
        "llms.txt": patch_llms((root / "llms.txt").read_text(encoding="utf-8"), version),
        "llms-full.txt": patch_llms_full(
            (root / "llms-full.txt").read_text(encoding="utf-8"), version, assets, published
        ),
        "sitemap.xml": patch_sitemap((root / "sitemap.xml").read_text(encoding="utf-8"), day),
        "data/release.json": json.dumps(document, ensure_ascii=False, indent=2) + "\n",
    }
    return files


def apply_files(root: Path, files: dict[str, str], check: bool) -> list[str]:
    changed = []
    for rel, content in files.items():
        path = root / rel
        current = path.read_text(encoding="utf-8") if path.is_file() else None
        if current != content:
            changed.append(rel)
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
    return changed


def rebuild_pages(root: Path, check: bool) -> bool:
    scripts = root / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from build_search_pages import build

    previous = os.getcwd()
    os.chdir(root)
    try:
        return bool(build(check))
    finally:
        os.chdir(previous)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tag", nargs="?", help="예: v1.5.8, 지정하지 않으면 GitHub Latest(프리릴리스 제외)")
    parser.add_argument("--check", action="store_true", help="비교만 하고 파일은 쓰지 않으며, 뒤처져 있으면 종료 코드 1")
    parser.add_argument("--root", type=Path, help="공식 사이트 루트 디렉터리, 기본값은 이 파일 위치에서 위로 올라가며 찾음")
    args = parser.parse_args(argv)

    root = args.root.resolve() if args.root else site_root_from(Path(__file__).resolve().parent)
    try:
        release = fetch_release(args.tag or None)
        files = render(root, release, args.tag or None)
    except SystemExit:
        raise
    changed = apply_files(root, files, args.check)
    pages_changed = False
    if not args.check and changed:
        pages_changed = rebuild_pages(root, check=False)
        # 영문 정적 페이지는 생성기가 쓴 뒤, 생성 결과 자체가 옛 버전으로 돌아가지 않았는지 다시 확인한다.
        files = render(root, release, args.tag or None)
        drifted = apply_files(root, files, check=True)
        if drifted:
            fail("영문 페이지를 생성한 뒤 게시 슬롯이 다시 일치하지 않습니다:" + ", ".join(drifted))
    elif args.check:
        pages_changed = rebuild_pages(root, check=True)
    if not changed and not pages_changed:
        print(f"공식 사이트가 정식 버전 {release['tag_name']}와 일치합니다")
        return 0
    if args.check:
        print("공식 사이트의 게시 정보가 뒤처져 있습니다:" + ", ".join(changed + (["generated pages"] if pages_changed else [])))
        return 1
    print(f"정식 버전 {release['tag_name']}에 동기화했습니다: " + ", ".join(changed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
