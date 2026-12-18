#!/usr/bin/env python3
"""PostHog의 앱 내 피드백을 GitHub에 기록한다.

장애는 Issue로, 아이디어는 Ideas 토론으로, 그 밖의 것은 Q&A 토론으로 연다.
같은 피드백 번호는 한 번만 기록한다. 이메일은 공개 글에 넣지 않으며 스크립트도 읽지 않는다.

사용법
  python3 scripts/ingest_app_feedback.py --dry-run
  python3 scripts/ingest_app_feedback.py --days 14

POSTHOG_PERSONAL_API_KEY가 필요하다. POSTHOG_PROJECT_ID의 기본값은 문서에 적힌 450605다.
기록할 때는 로그인된 gh를 사용한다(Actions에서는 GITHUB_TOKEN).
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from typing import Any

REPO = os.environ.get("AUTOCLIP_REPO", "neeunbox/autoclip-ko")
POSTHOG_HOST = os.environ.get("POSTHOG_HOST", "https://us.posthog.com").rstrip("/")
DEFAULT_PROJECT_ID = "450605"
MAX_PER_RUN = 20
MAX_PATCH_LAG = 2
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from backend.core.failure_codes import error_code_pattern
ERROR_CODE_RE = error_code_pattern()
SEMVER_RE = re.compile(r"^\s*v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_NOISE_PLACEHOLDERS = frozenset({
    "test", "testing", "testtest", "test123", "test1234",
    "asdf", "asdfg", "asdfgh", "asdfghj", "asdfghjk", "asdfghjkl",
    "qwerty", "qwertyu", "qwertyui", "qwertyuiop",
    "zxcvbn", "zxcvbnm", "qazwsx", "qazwsxedc",
    "abcdef", "abcdefg", "abcdefgh",
    "nothing", "nobody", "nullnull", "none",
})
UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.I,
)
ID_RE = re.compile(
    r"(?:의견 번호:\s*|<!--\s*feedback-id:\s*)([0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})",
    re.I,
)
SECRET_RE = re.compile(
    r"sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}|github_pat_[A-Za-z0-9_]{8,}"
    r"|xox[baprs]-[A-Za-z0-9-]+|(?:api[_-]?key|token|secret|password|bearer)\s*[:=]\s*\S+",
    re.I,
)


def scrub(value: Any, limit: int) -> str:
    text = "" if value is None else str(value)
    text = SECRET_RE.sub("[redacted]", text).replace("\r\n", "\n").strip()
    return text[:limit]


def parse_semver(value: str | None) -> tuple[int, int, int] | None:
    if not value:
        return None
    match = SEMVER_RE.match(str(value).strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def current_app_version() -> tuple[int, int, int] | None:
    pyproject = os.path.join(_ROOT, "pyproject.toml")
    try:
        with open(pyproject, "rb") as handle:
            data = tomllib.load(handle)
        return parse_semver((data.get("project") or {}).get("version"))
    except Exception:  # noqa: BLE001
        return None


def is_stale_version(
    version: str | None,
    current: tuple[int, int, int] | None = None,
    *,
    max_patch_lag: int = MAX_PATCH_LAG,
) -> bool:
    """Return True when feedback version is older than current minor or > max_patch_lag patches behind."""
    cur = current if current is not None else current_app_version()
    if cur is None:
        return False
    parsed = parse_semver(version)
    if parsed is None:
        return False
    cur_major, cur_minor, cur_patch = cur
    major, minor, patch = parsed
    if (major, minor) < (cur_major, cur_minor):
        return True
    return (major, minor) == (cur_major, cur_minor) and patch < cur_patch - max_patch_lag


def is_meaningful_feedback_text(text: str) -> bool:
    """Filter out obvious gibberish, short placeholders, and single-char spam across all supported scripts."""
    cleaned = (text or "").strip()
    if len(cleaned) < 4:
        return False
    cjk_chars = CJK_RE.findall(cleaned)
    alnum_chars = [ch for ch in cleaned if ch.isalnum()]
    non_cjk_alnum = [ch for ch in alnum_chars if not CJK_RE.match(ch)]
    if len(cjk_chars) >= 4:
        return not (len(set(cjk_chars)) == 1 and not non_cjk_alnum)
    if len(cjk_chars) >= 2 and len(cjk_chars) + len(non_cjk_alnum) >= 5:
        return not (len(set(cjk_chars)) == 1 and len({c.lower() for c in non_cjk_alnum}) <= 1)
    if len(alnum_chars) < 6:
        return False
    alnum_only = "".join(alnum_chars)
    if alnum_only.isdigit():
        return False
    lowered = alnum_only.lower()
    if len(set(lowered)) <= 2:
        return False
    return lowered not in _NOISE_PLACEHOLDERS


def normalize_event(raw: dict[str, Any]) -> dict[str, str] | None:
    feedback_id = scrub(raw.get("feedback_id"), 80).lower()
    if not UUID_RE.match(feedback_id):
        return None
    category = scrub(raw.get("category"), 20).lower()
    if category not in {"bug", "idea", "other"}:
        return None
    text = scrub(raw.get("text"), 2000)
    if not is_meaningful_feedback_text(text):
        return None
    error_code = scrub(raw.get("error_code"), 80)
    transcription_provider = scrub(raw.get("transcription_provider"), 40)
    return {
        "feedback_id": feedback_id,
        "category": category,
        "text": text,
        "source": scrub(raw.get("source"), 40),
        "stage": scrub(raw.get("stage"), 80),
        "error_message": scrub(raw.get("error_message"), 500),
        "error_code": error_code if ERROR_CODE_RE.fullmatch(error_code) else "",
        "transcription_provider": transcription_provider if transcription_provider in {"whisper_local", "sensevoice_local", "cloud"} else "",
        "transcription_model": scrub(raw.get("transcription_model"), 80),
        "version": scrub(raw.get("app_version") or raw.get("version"), 40),
        "os": scrub(raw.get("os"), 40),
        "arch": scrub(raw.get("arch"), 40),
        "llm_provider": scrub(raw.get("llm_provider"), 80),
        "llm_model": scrub(raw.get("llm_model"), 80),
        "timestamp": scrub(raw.get("timestamp") or raw.get("time"), 40),
    }


def title_for(item: dict[str, str]) -> str:
    prefix = "[아이디어] " if item["category"] == "idea" else "[의견] "
    line = " ".join(item["text"].split())[:60] or "앱 내 의견"
    return (prefix + line)[:120]


def public_body(item: dict[str, str]) -> str:
    lines = [
        "앱 내 의견이며 자동 수집으로 작성되었습니다.",
        "",
        f"의견 번호: {item['feedback_id']}",
        f"<!-- feedback-id:{item['feedback_id']} -->",
        "",
        item["text"],
        "",
        "환경",
        f"- 버전: {item['version'] or '알 수 없음'}",
        f"- 시스템: {item['os'] or '알 수 없음'} / {item['arch'] or '알 수 없음'}",
        f"- 출처: {item['source'] or '알 수 없음'}",
    ]
    if item["stage"]:
        lines.append(f"- 단계: {item['stage']}")
    if item.get("error_code"):
        lines.append(f"- 오류 코드: {item['error_code']}")
    if item.get("transcription_provider"):
        model = f" / {item['transcription_model']}" if item.get("transcription_model") else ""
        lines.append(f"- 전사 모델: {item['transcription_provider']}{model}")
    if item["llm_provider"]:
        model = f" / {item['llm_model']}" if item["llm_model"] else ""
        lines.append(f"- 모델: {item['llm_provider']}{model}")
    if item["error_message"]:
        lines.extend(["", "오류", item["error_message"]])
    lines.extend(["", "이메일은 관리자의 수집 기록에만 남으며 이 공개 글에는 적지 않습니다."])
    return "\n".join(lines)


def route(category: str, *, stage: str = "") -> dict[str, Any]:
    if stage.strip().lower() == "output_card":
        return {"kind": "discussion", "category": "Ideas" if category == "idea" else "Q&A"}
    if category == "bug":
        return {"kind": "issue", "labels": ["bug", "needs-triage", "from-app"]}
    if category == "idea":
        return {"kind": "discussion", "category": "Ideas"}
    return {"kind": "discussion", "category": "Q&A"}


def plan_posts(
    events: list[dict[str, Any]],
    known_ids: set[str],
    *,
    limit: int = MAX_PER_RUN,
    current_version: tuple[int, int, int] | None = None,
    stats: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    ordered = sorted(events, key=lambda row: str(row.get("timestamp") or row.get("time") or ""))
    seen = {item.lower() for item in known_ids}
    cur_ver = current_version if current_version is not None else current_app_version()
    counters = stats if stats is not None else {}
    counters.setdefault("skipped_invalid_or_noise", 0)
    counters.setdefault("skipped_duplicate", 0)
    counters.setdefault("skipped_stale_version", 0)
    posts: list[dict[str, Any]] = []
    for raw in ordered:
        item = normalize_event(raw)
        if item is None:
            counters["skipped_invalid_or_noise"] += 1
            continue
        if item["feedback_id"] in seen:
            counters["skipped_duplicate"] += 1
            continue
        if is_stale_version(item["version"], cur_ver):
            counters["skipped_stale_version"] += 1
            continue
        seen.add(item["feedback_id"])
        dest = route(item["category"], stage=item["stage"])
        posts.append({
            **dest,
            "feedback_id": item["feedback_id"],
            "title": title_for(item),
            "body": public_body(item),
        })
        if len(posts) >= limit:
            break
    return posts


def known_ids_in(texts: list[str]) -> set[str]:
    found: set[str] = set()
    for text in texts:
        found.update(match.group(1).lower() for match in ID_RE.finditer(text or ""))
    return found


_RETRY_STATUS = frozenset({429, 503})
_RETRY_DELAYS = (0.4, 0.8, 1.6)


def _retry_delay(exc: urllib.error.HTTPError, attempt: int) -> float:
    raw = exc.headers.get("Retry-After") if getattr(exc, "headers", None) else None
    try:
        value = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return _RETRY_DELAYS[attempt]
    if 0 < value <= 8:
        return value
    return _RETRY_DELAYS[attempt]


def _http_json(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: Any = None) -> Any:
    data = None
    hdrs = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    attempt = 0
    while True:
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            if exc.code not in _RETRY_STATUS or attempt >= len(_RETRY_DELAYS):
                raise urllib.error.HTTPError(
                    exc.url, exc.code, exc.reason, exc.headers, io.BytesIO(payload),
                ) from None
            time.sleep(_retry_delay(exc, attempt))
            attempt += 1


def fetch_events(days: int) -> dict[str, Any]:
    key = os.environ.get("POSTHOG_PERSONAL_API_KEY")
    project = os.environ.get("POSTHOG_PROJECT_ID") or DEFAULT_PROJECT_ID
    if not key:
        return {"ok": False, "items": [], "note": "POSTHOG_PERSONAL_API_KEY가 없습니다"}
    query = f"""
      SELECT timestamp, properties.feedback_id, properties.category, properties.source, properties.stage,
             properties.text, properties.app_version, properties.os, properties.arch,
             properties.llm_provider, properties.llm_model, properties.error_message,
             properties.error_code, properties.transcription_provider, properties.transcription_model
      FROM events
      WHERE event = 'feedback_submitted' AND timestamp > now() - INTERVAL {int(days)} DAY
      ORDER BY timestamp ASC
      LIMIT 300
    """
    try:
        payload = _http_json(
            f"{POSTHOG_HOST}/api/projects/{project}/query/",
            method="POST",
            headers={"Authorization": f"Bearer {key}"},
            body={"query": {"kind": "HogQLQuery", "query": query}},
        )
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:200]
        return {"ok": False, "items": [], "note": f"PostHog HTTP {exc.code}: {detail}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "items": [], "note": f"PostHog 실패:{exc}"}
    cols = [
        "timestamp", "feedback_id", "category", "source", "stage", "text",
        "app_version", "os", "arch", "llm_provider", "llm_model", "error_message",
        "error_code", "transcription_provider", "transcription_model",
    ]
    items = [dict(zip(cols, row)) for row in payload.get("results") or []]
    return {"ok": True, "items": items, "note": ""}


def _run(cmd: list[str], *, input_text: str | None = None) -> tuple[int, str, str]:
    import subprocess
    proc = subprocess.run(cmd, input=input_text, text=True, capture_output=True, timeout=60)
    return proc.returncode, proc.stdout, proc.stderr


def _gh_json(args: list[str]) -> Any:
    rc, out, err = _run(["gh", *args])
    if rc != 0:
        raise RuntimeError((err or out or "gh 실패").strip())
    return json.loads(out or "null")


def fetch_known_ids() -> set[str]:
    rc, out, err = _run([
        "gh", "issue", "list", "--repo", REPO, "--state", "all", "--limit", "100",
        "--label", "from-app", "--json", "body",
    ])
    if rc != 0:
        message = f"{err}\n{out}".lower()
        if "from-app" in message and ("not found" in message or "404" in message):
            issues: list[dict[str, Any]] = []
        else:
            raise RuntimeError((err or out or "기존 issue 읽기 실패").strip())
    else:
        issues = json.loads(out or "[]")
    texts = [item.get("body") or "" for item in issues or []]
    rc, out, err = _run([
        "gh", "issue", "list", "--repo", REPO, "--state", "all", "--limit", "30",
        "--search", "의견 번호 in:body", "--json", "body",
    ])
    if rc == 0:
        texts.extend((item.get("body") or "") for item in json.loads(out or "[]"))
    owner, name = REPO.split("/", 1)
    data = _gh_json([
        "api", "graphql", "-f", f"owner={owner}", "-f", f"name={name}", "-f",
        "query=query($owner:String!,$name:String!){repository(owner:$owner,name:$name){discussions(first:50,orderBy:{field:CREATED_AT,direction:DESC}){nodes{body}}}}",
    ])
    nodes = (((data.get("data") or {}).get("repository") or {}).get("discussions") or {}).get("nodes") or []
    texts.extend((node.get("body") or "") for node in nodes)
    return known_ids_in(texts)


def ensure_from_app_label() -> None:
    rc, _, _ = _run(["gh", "api", f"repos/{REPO}/labels/from-app"])
    if rc == 0:
        return
    rc, _, err = _run([
        "gh", "label", "create", "from-app", "--repo", REPO, "--color", "6e7781",
        "--description", "앱 내 피드백이 자동으로 기록됩니다. 로드맵 약속이 아닙니다.",
    ])
    if rc != 0 and "already exists" not in (err or "").lower():
        raise RuntimeError((err or "from-app 라벨을 만들 수 없습니다").strip())


def discussion_category_id(name: str) -> tuple[str, str]:
    owner, repo = REPO.split("/", 1)
    data = _gh_json([
        "api", "graphql", "-f", f"owner={owner}", "-f", f"name={repo}", "-f",
        "query=query($owner:String!,$name:String!){repository(owner:$owner,name:$name){id discussionCategories(first:25){nodes{id name}}}}",
    ])
    repository = (data.get("data") or {}).get("repository") or {}
    nodes = (repository.get("discussionCategories") or {}).get("nodes") or []
    by_name = {node.get("name"): node.get("id") for node in nodes}
    chosen = by_name.get(name) or by_name.get("General")
    if not chosen:
        raise RuntimeError(f"토론 카테고리 {name}을(를) 찾을 수 없습니다")
    return repository.get("id") or "", chosen


def create_issue(post: dict[str, Any]) -> str:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False) as handle:
        handle.write(post["body"])
        path = handle.name
    try:
        cmd = ["gh", "issue", "create", "--repo", REPO, "--title", post["title"], "--body-file", path]
        for label in post["labels"]:
            cmd.extend(["--label", label])
        rc, out, err = _run(cmd)
    finally:
        os.unlink(path)
    if rc != 0:
        raise RuntimeError((err or out or "issue 생성 실패").strip())
    return (out or "").strip()


def create_discussion(post: dict[str, Any]) -> str:
    repo_id, category_id = discussion_category_id(post["category"])
    payload = {
        "query": """
          mutation($input: CreateDiscussionInput!) {
            createDiscussion(input: $input) { discussion { url } }
          }
        """,
        "variables": {"input": {
            "repositoryId": repo_id,
            "categoryId": category_id,
            "title": post["title"],
            "body": post["body"],
        }},
    }
    rc, out, err = _run(["gh", "api", "graphql", "--input", "-"], input_text=json.dumps(payload))
    if rc != 0:
        raise RuntimeError((err or out or "discussion 생성 실패").strip())
    data = json.loads(out or "{}")
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"], ensure_ascii=False)[:500])
    return (((data.get("data") or {}).get("createDiscussion") or {}).get("discussion") or {}).get("url") or ""


def apply_posts(posts: list[dict[str, Any]]) -> list[str]:
    if not posts:
        return []
    if any(post["kind"] == "issue" for post in posts):
        ensure_from_app_label()
    urls: list[str] = []
    errors: list[str] = []
    for post in posts:
        try:
            url = create_issue(post) if post["kind"] == "issue" else create_discussion(post)
            urls.append(url or post["feedback_id"])
            print(url or post["feedback_id"])
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{post['feedback_id']}: {exc}")
            print(f"실패 {post['feedback_id']}: {exc}", file=sys.stderr)
    if errors:
        raise RuntimeError(f"{len(errors)}건이 기록되지 않았습니다")
    return urls


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--dry-run", action="store_true", help="기록될 제목만 출력하고 생성하지 않음")
    args = parser.parse_args(argv)
    loaded = fetch_events(args.days)
    if not loaded["ok"]:
        print(loaded["note"], file=sys.stderr)
        return 1
    try:
        known = fetch_known_ids()
    except Exception as exc:  # noqa: BLE001
        print(f"기존 피드백 번호 읽기 실패:{exc}", file=sys.stderr)
        return 1
    stats: dict[str, int] = {}
    posts = plan_posts(loaded["items"], known, stats=stats)
    if any(stats.values()):
        print(
            f"필터링 통계: 오래된 버전 {stats['skipped_stale_version']}건 건너뜀,"
            f"무효/깨진 글자 {stats['skipped_invalid_or_noise']}건 건너뜀,"
            f"중복 {stats['skipped_duplicate']}건 건너뜀.",
            file=sys.stderr,
        )
    if args.dry_run:
        preview = [{"kind": p["kind"], "title": p["title"], "feedback_id": p["feedback_id"]} for p in posts]
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0
    if not posts:
        print("새로운 앱 내 피드백이 없습니다.")
        return 0
    try:
        apply_posts(posts)
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
