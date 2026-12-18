#!/usr/bin/env python3
"""최근 Discussions와 아직 닫히지 않은 feature issue를 하나의 신호 문서로 모은다.

의미 클러스터링은 Agent가 한다. 여기서는 정렬하고 단어 겹침만 표시해, 스크립트가 제품을 이해하는 척하지 않게 한다.

사용법
  python3 scripts/feature_signals.py
  python3 scripts/feature_signals.py --json
  python3 scripts/feature_signals.py --days 30
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from community_board import (  # noqa: E402
    discussion_heat,
    fetch_discussions,
    fetch_open_issues,
    find_overlaps,
)


def _parse_iso(value: str) -> dt.datetime | None:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def _trunc(text: str, limit: int = 80) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_report(discussions: dict, issues: dict, *, since: dt.datetime) -> dict:
    posts = []
    for item in discussions.get("items") or []:
        created = _parse_iso(item.get("created_at") or "")
        updated = _parse_iso(item.get("updated_at") or "")
        stamp = updated or created
        if stamp is not None and stamp < since:
            continue
        posts.append({**item, "heat": discussion_heat(item)})
    posts.sort(key=lambda item: (-item["heat"], item.get("created_at") or "", item["id"]))

    backlog = []
    stray = []
    for item in issues.get("items") or []:
        labels = item.get("labels") or []
        tracked = item.get("status") or ("feature" in labels)
        if not tracked:
            continue
        row = {k: v for k, v in item.items() if k != "text"}
        row["text"] = item.get("text") or ""
        if item.get("status"):
            backlog.append(row)
        else:
            stray.append(row)

    overlap_input = [
        {"id": item["id"], "title": item["title"], "text": item.get("text") or ""}
        for item in [*posts, *backlog, *stray]
    ]
    return {
        "window": {"since": since.isoformat(), "days": None},
        "discussions": {"ok": discussions.get("ok", False), "note": discussions.get("note") or "", "items": posts},
        "backlog": backlog,
        "stray_feature_issues": [{k: v for k, v in item.items() if k != "text"} for item in stray],
        "overlaps": find_overlaps(overlap_input),
        "issues_note": "" if issues.get("ok") else issues.get("note") or "",
    }


def render_markdown(report: dict) -> str:
    posts = report["discussions"]["items"]
    lines = ["# Feature Signals", ""]
    if not report["discussions"]["ok"]:
        lines.append(f"Discussions를 읽지 못했습니다:{report['discussions']['note']}")
    else:
        lines.append(f"기간 내 토론 **{len(posts)}**건. 인기도 = 찬성×2 + 댓글 + 반응이며 정렬에만 사용합니다.")
    if report["issues_note"]:
        lines.append(f"Issue를 읽지 못했습니다:{report['issues_note']}")
    lines.append("")
    lines.append("## 토론")
    if report["discussions"]["ok"] and not posts:
        lines.append("- 이 기간에는 토론이 없습니다.")
    for item in posts[:20]:
        lines.append(
            f"- {item['heat']:>3}  [{item['category']}] [{_trunc(item['title'], 60)}]({item['url']})"
            f"  ↑{item['upvotes']}  💬{item['comments']}"
        )
    if len(posts) > 20:
        lines.append(f"- … 그 외 {len(posts) - 20}건")
    lines.append("")
    lines.append("## 중복 가능성")
    if not report["overlaps"]:
        lines.append("- 단어 겹침이 충분하지 않습니다. 의미상 중복인지는 여전히 사람이 판단합니다.")
    for row in report["overlaps"][:12]:
        lines.append(f"- `{row['a']}` × `{row['b']}` · 공유 단어 {', '.join(row['shared'])}")
    lines.append("")
    lines.append("## 이미 로드맵에 있음")
    if not report["backlog"]:
        lines.append("- status:* 라벨이 붙은 open issue가 없습니다.")
    for item in report["backlog"]:
        lines.append(f"- `{item['status']}` [#{item['number']}]({item['url']}) {_trunc(item['title'], 70)}")
    lines.append("")
    lines.append("## feature 라벨은 있지만 아직 로드맵에 없음")
    if not report["stray_feature_issues"]:
        lines.append("- 없음.")
    for item in report["stray_feature_issues"]:
        lines.append(f"- [#{item['number']}]({item['url']}) {_trunc(item['title'], 70)}")
    lines.append("")
    lines.append("Agent는 클러스터링과 정렬만 산출합니다. 토론 하나를 Planned나 Building으로 옮기기 전에는 사람의 확인을 기다려야 합니다.")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=args.days)
    report = build_report(fetch_discussions(), fetch_open_issues(), since=since)
    report["window"]["days"] = args.days
    if args.json:
        for item in report["discussions"]["items"]:
            item.pop("text", None)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
