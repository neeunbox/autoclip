#!/usr/bin/env python3
"""
AutoClip 주간 피드백 리포트: GitHub 신규 issue + Discussions + PostHog 앱 내 피드백.

Cursor Automation(클라우드 cron)에서 돌리도록 설계했으며 로컬에서 수동으로 돌려도 된다. Python 3 표준 라이브러리에만 의존한다.
더 이상 Feishu 다차원 표를 읽지 않는다. UI가 8개 언어가 된 뒤로 표 양식이 UI 언어를 따라갈 수 없기 때문이다.

데이터 소스(없는 것은 건너뛰고 리포트에 표시)
  GitHub   : `gh` CLI(우선) 또는 GH_TOKEN + REST. Discussions 포함.
  PostHog  : POSTHOG_PERSONAL_API_KEY + POSTHOG_PROJECT_ID(HogQL 쿼리
             `feedback_submitted` / `survey sent` 이벤트).

전송
  FEISHU_WEBHOOK_URL(그룹 커스텀 봇 webhook, 선택적으로 FEISHU_WEBHOOK_SECRET 서명).
  webhook이 없으면 stdout에만 출력한다.

사용법
  python3 scripts/weekly_digest.py                # markdown 리포트 출력
  python3 scripts/weekly_digest.py --json         # 원시 데이터 출력(agent가 주제를 정리하도록)
  python3 scripts/weekly_digest.py --post         # 생성해서 Feishu로 전송
  python3 scripts/weekly_digest.py --post --message-file digest.md   # agent가 고쳐 쓴 텍스트를 전송
  python3 scripts/weekly_digest.py --days 14      # 기간 직접 지정
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

REPO = os.environ.get("AUTOCLIP_REPO", "zhouxiaoka/autoclip")
POSTHOG_HOST = os.environ.get("POSTHOG_HOST", "https://us.posthog.com").rstrip("/")

CATEGORY_LABEL = {"bug": "문제 발생", "idea": "원하는 기능", "feature": "원하는 기능", "other": "기타"}


# ---------------------------------------------------------------- helpers ---
def _http_json(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: Any = None, timeout: int = 30) -> Any:
    data = None
    hdrs = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw) if raw else {}


def _run(cmd: list[str], timeout: int = 60) -> tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def _parse_iso(s: str) -> dt.datetime | None:
    if not s:
        return None
    try:
        s = s.replace("Z", "+00:00")
        d = dt.datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d
    except ValueError:
        return None


def _trunc(s: str, n: int = 120) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- GitHub ---
def fetch_github(since: dt.datetime) -> dict[str, Any]:
    day = since.date().isoformat()
    out: dict[str, Any] = {"ok": False, "opened": [], "closed": [], "note": ""}
    fields = "number,title,labels,state,createdAt,closedAt,url,author"
    if shutil.which("gh"):
        try:
            rc, so, se = _run(["gh", "issue", "list", "--repo", REPO, "--state", "all", "--limit", "200",
                               "--search", f"created:>={day}", "--json", fields])
            if rc != 0:
                raise RuntimeError(se.strip())
            opened = json.loads(so or "[]")
            rc, so, se = _run(["gh", "issue", "list", "--repo", REPO, "--state", "closed", "--limit", "200",
                               "--search", f"closed:>={day}", "--json", fields])
            closed = json.loads(so or "[]") if rc == 0 else []
        except Exception as e:  # noqa: BLE001
            out["note"] = f"gh 실패: {e}"
            return out
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            out["note"] = "gh도 GH_TOKEN도 없습니다"
            return out
        hdr = {"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"}
        try:
            q = f"repo:{REPO} is:issue created:>={day}"
            r = _http_json(f"https://api.github.com/search/issues?q={urllib.parse.quote(q)}&per_page=100", headers=hdr)
            opened = [_gh_norm(i) for i in r.get("items", [])]
            q = f"repo:{REPO} is:issue closed:>={day}"
            r = _http_json(f"https://api.github.com/search/issues?q={urllib.parse.quote(q)}&per_page=100", headers=hdr)
            closed = [_gh_norm(i) for i in r.get("items", [])]
        except Exception as e:  # noqa: BLE001
            out["note"] = f"GitHub API 실패: {e}"
            return out

    def norm(i: dict[str, Any]) -> dict[str, Any]:
        return {
            "number": i.get("number"),
            "title": i.get("title", ""),
            "labels": [l.get("name") if isinstance(l, dict) else str(l) for l in i.get("labels", [])],
            "state": (i.get("state") or "").lower(),
            "created_at": i.get("createdAt") or i.get("created_at"),
            "url": i.get("url") or i.get("html_url"),
            "author": (i.get("author") or {}).get("login") if isinstance(i.get("author"), dict) else i.get("author"),
        }

    out.update(ok=True, opened=[norm(i) for i in opened], closed=[norm(i) for i in closed])
    return out


def _gh_norm(i: dict[str, Any]) -> dict[str, Any]:
    return {
        "number": i.get("number"), "title": i.get("title"), "labels": i.get("labels", []),
        "state": i.get("state"), "createdAt": i.get("created_at"), "closedAt": i.get("closed_at"),
        "url": i.get("html_url"), "author": {"login": (i.get("user") or {}).get("login")},
    }


# ---------------------------------------------------------------- PostHog ---
def fetch_posthog(since: dt.datetime, days: int) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": False, "items": [], "survey_responses": 0, "note": ""}
    key, pid = os.environ.get("POSTHOG_PERSONAL_API_KEY"), os.environ.get("POSTHOG_PROJECT_ID")
    if not (key and pid):
        out["note"] = "POSTHOG_PERSONAL_API_KEY / POSTHOG_PROJECT_ID가 없습니다"
        return out
    hdr = {"Authorization": f"Bearer {key}"}
    q = f"""
      SELECT timestamp, properties.category, properties.source, properties.stage, properties.text,
             properties.app_version, properties.os, properties.arch, properties.llm_provider, properties.llm_model,
             properties.error_message, properties.contact, distinct_id
      FROM events
      WHERE event = 'feedback_submitted' AND timestamp > now() - INTERVAL {int(days)} DAY
      ORDER BY timestamp DESC LIMIT 300
    """
    try:
        r = _http_json(f"{POSTHOG_HOST}/api/projects/{pid}/query/", method="POST", headers=hdr,
                       body={"query": {"kind": "HogQLQuery", "query": q}})
        cols = ["time", "category", "source", "stage", "text", "app_version", "os", "arch", "llm_provider",
                "llm_model", "error_message", "contact", "distinct_id"]
        for row in r.get("results", []):
            item = dict(zip(cols, row))
            out["items"].append(item)
        r2 = _http_json(f"{POSTHOG_HOST}/api/projects/{pid}/query/", method="POST", headers=hdr,
                        body={"query": {"kind": "HogQLQuery",
                                        "query": f"SELECT count() FROM events WHERE event = 'survey sent' AND timestamp > now() - INTERVAL {int(days)} DAY"}})
        res = r2.get("results") or [[0]]
        out["survey_responses"] = int(res[0][0] or 0)
        out["ok"] = True
    except urllib.error.HTTPError as e:
        out["note"] = f"PostHog HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}"
    except Exception as e:  # noqa: BLE001
        out["note"] = f"PostHog 실패: {e}"
    return out


def fetch_discussions(since: dt.datetime) -> dict[str, Any]:
    try:
        from community_board import fetch_discussions as load
    except ImportError as exc:
        return {"ok": False, "items": [], "note": f"토론을 읽을 수 없습니다: {exc}"}
    data = load()
    if not data.get("ok"):
        return data
    kept = []
    for item in data["items"]:
        stamp = _parse_iso(item.get("updated_at") or item.get("created_at") or "")
        if stamp is not None and stamp >= since:
            kept.append(item)
    return {"ok": True, "items": kept, "note": ""}


# ---------------------------------------------------------------- render ---
def render_markdown(data: dict[str, Any]) -> str:
    since, until = data["window"]["since"], data["window"]["until"]
    gh, talks, ph = data["github"], data["discussions"], data["posthog"]
    L: list[str] = []
    L.append(f"**AutoClip 피드백 주간 리포트** · {since[:10]} → {until[:10]}")
    L.append("")

    # 개요
    n_gh = len(gh["opened"]) if gh["ok"] else "—"
    n_talks = len(talks["items"]) if talks["ok"] else "—"
    n_ph = len(ph["items"]) if ph["ok"] else "—"
    L.append(f"GitHub 신규 issue **{n_gh}**(종료 {len(gh['closed']) if gh['ok'] else '—'}) · Discussions **{n_talks}** · 앱 내 피드백 **{n_ph}**")
    L.append("")

    # GitHub
    L.append(f"**GitHub**（[{REPO}](https://github.com/{REPO}/issues)）")
    if not gh["ok"]:
        L.append(f"- 읽지 못함:{gh['note']}")
    elif not gh["opened"]:
        L.append("- 이번 주에는 새 issue가 없습니다.")
    else:
        for i in gh["opened"][:15]:
            tag = f"[{', '.join(i['labels'])}] " if i["labels"] else ""
            st = "" if i["state"] == "open" else " ✓종료됨"
            L.append(f"- [#{i['number']}]({i['url']}) {tag}{_trunc(i['title'], 70)}{st}")
        if len(gh["opened"]) > 15:
            L.append(f"- … 그 외 {len(gh['opened']) - 15}건")
    L.append("")

    L.append(f"**Discussions**([열기](https://github.com/{REPO}/discussions))")
    if not talks["ok"]:
        L.append(f"- 읽지 못함:{talks['note']}")
    elif not talks["items"]:
        L.append("- 이 기간에는 토론이 없습니다. 기능 아이디어는 여기를 기준으로 하며, 앱 내 피드백에서 곧바로 로드맵 카드를 만들지 마세요.")
    else:
        for item in talks["items"][:15]:
            L.append(f"- [{item.get('category') or '—'}] [{_trunc(item['title'], 70)}]({item['url']}) ↑{item.get('upvotes') or 0}")
        if len(talks["items"]) > 15:
            L.append(f"- … 그 외 {len(talks['items']) - 15}건")
    L.append("")

    # PostHog
    L.append("**앱 내 피드백**(PostHog)")
    if not ph["ok"]:
        L.append(f"- 읽지 못함:{ph['note']}")
    elif not ph["items"]:
        L.append("- 이번 주에는 앱 내 피드백이 없습니다.")
    else:
        by_cat: dict[str, int] = {}
        by_src: dict[str, int] = {}
        for it in ph["items"]:
            by_cat[CATEGORY_LABEL.get(str(it.get("category")), str(it.get("category")))] = by_cat.get(CATEGORY_LABEL.get(str(it.get("category")), str(it.get("category"))), 0) + 1
            by_src[str(it.get("source") or "—")] = by_src.get(str(it.get("source") or "—"), 0) + 1
        L.append("- 분류:" + " · ".join(f"{k} {v}" for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1])) +
                 "; 출처: " + " · ".join(f"{k} {v}" for k, v in sorted(by_src.items(), key=lambda kv: -kv[1])) +
                 (f"; Survey 응답 {ph['survey_responses']}" if ph["survey_responses"] else ""))
        for it in ph["items"][:12]:
            meta = " · ".join(str(x) for x in [CATEGORY_LABEL.get(str(it.get("category")), it.get("category")), it.get("app_version"), it.get("os"),
                                              (f"{it.get('llm_provider')}/{it.get('llm_model')}" if it.get("llm_provider") else None)] if x)
            err = f"  `{_trunc(str(it['error_message']), 60)}`" if it.get("error_message") else ""
            L.append(f"- [{meta}] {_trunc(str(it.get('text') or ''), 90)}{err}")
        if len(ph["items"]) > 12:
            L.append(f"- … 그 외 {len(ph['items']) - 12}건")
    L.append("")
    L.append("_주제 정리와 제안은 리포트 agent가 아래에 추가합니다._")
    return "\n".join(L)


# ---------------------------------------------------------------- send ---
def post_feishu(markdown: str, title: str = "AutoClip 피드백 주간 리포트") -> None:
    url = os.environ.get("FEISHU_WEBHOOK_URL")
    if not url:
        raise SystemExit("FEISHU_WEBHOOK_URL이 설정되지 않아 전송할 수 없습니다.")
    body: dict[str, Any] = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {"title": {"tag": "plain_text", "content": title}, "template": "grey"},
            "elements": [{"tag": "markdown", "content": markdown}],
        },
    }
    secret = os.environ.get("FEISHU_WEBHOOK_SECRET")
    if secret:
        ts = str(int(dt.datetime.now(dt.timezone.utc).timestamp()))
        string_to_sign = f"{ts}\n{secret}"
        sign = base64.b64encode(hmac.new(string_to_sign.encode("utf-8"), b"", digestmod=hashlib.sha256).digest()).decode()
        body["timestamp"], body["sign"] = ts, sign
    r = _http_json(url, method="POST", body=body)
    if r.get("code") not in (0, None) or (r.get("StatusCode") not in (0, None)):
        raise SystemExit(f"Feishu webhook이 오류를 반환했습니다: {r}")
    print("Feishu로 전송했습니다.", file=sys.stderr)


# ---------------------------------------------------------------- main ---
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=7, help="기간(일), 기본값 7")
    ap.add_argument("--json", action="store_true", help="markdown 대신 원시 데이터 JSON을 출력")
    ap.add_argument("--post", action="store_true", help="Feishu로 전송(FEISHU_WEBHOOK_URL 필요)")
    ap.add_argument("--message-file", help="자동 생성본 대신 이 파일의 markdown을 전송(보통 agent가 정리한 버전)")
    ap.add_argument("--title", default="AutoClip 피드백 주간 리포트")
    args = ap.parse_args()

    if args.post and args.message_file:
        with open(args.message_file, encoding="utf-8") as f:
            post_feishu(f.read(), args.title)
        return 0

    until = dt.datetime.now(dt.timezone.utc)
    since = until - dt.timedelta(days=args.days)
    data = {
        "window": {"since": since.isoformat(), "until": until.isoformat(), "days": args.days},
        "github": fetch_github(since),
        "discussions": fetch_discussions(since),
        "posthog": fetch_posthog(since, args.days),
    }
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    md = render_markdown(data)
    print(md)
    if args.post:
        post_feishu(md, args.title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
