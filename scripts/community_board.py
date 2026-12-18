#!/usr/bin/env python3
"""AutoClip 커뮤니티 보드의 공용 모델.

Discussions는 공개 창구이고, Issue는 추적하기로 이미 결정한 요구이며,
GitHub Project의 Status가 공개 로드맵이다. `status:*` 라벨은 Agent가 읽는 미러다.
Issue만 보는 자동화는 Project 권한을 신청할 필요가 없다. 양쪽이 다르면 Project를 기준으로 하고,
라벨을 다시 맞춘다.

이 파일은 표준 라이브러리에만 의존한다. 데이터를 가져오려면 로컬에 로그인된 `gh`가 필요하다.
"""
from __future__ import annotations

import json
import re
import subprocess
from typing import Any

REPO = "zhouxiaoka/autoclip"
PROJECT_TITLE = "AutoClip Roadmap"
DISCUSSIONS_URL = f"https://github.com/{REPO}/discussions"
ISSUES_URL = f"https://github.com/{REPO}/issues/new/choose"

# 공개 로드맵의 열. Agent는 카드를 임의로 planned / building / testing / shipped로 옮길 수 없다.
STATUSES: list[dict[str, str]] = [
    {
        "id": "exploring",
        "name": "💡 Exploring",
        "label": "status:exploring",
        "color": "6e7781",
        "project_color": "GRAY",
        "description": "커뮤니티에 나온 적은 있지만 할지 아직 정하지 않음",
    },
    {
        "id": "researching",
        "name": "🔬 Researching",
        "label": "status:researching",
        "color": "0969da",
        "project_color": "BLUE",
        "description": "살펴볼 가치가 있음. 사람이 확인한 뒤에만 이 열로 옮김",
    },
    {
        "id": "planned",
        "name": "📅 Planned",
        "label": "status:planned",
        "color": "1f6feb",
        "project_color": "BLUE",
        "description": "하기로 했지만 아직 코드를 쓰지 않음",
    },
    {
        "id": "building",
        "name": "🚧 Building",
        "label": "status:building",
        "color": "bf8700",
        "project_color": "YELLOW",
        "description": "작업 중이거나, 코드는 main에 있지만 아직 릴리스하지 않음",
    },
    {
        "id": "testing",
        "name": "🧪 Testing",
        "label": "status:testing",
        "color": "bc4c00",
        "project_color": "ORANGE",
        "description": "설치하거나 실행할 수 있는 버전이 있어 사람의 검수를 기다림",
    },
    {
        "id": "shipped",
        "name": "🚀 Shipped",
        "label": "status:shipped",
        "color": "1a7f37",
        "project_color": "GREEN",
        "description": "이미 Release에 포함됨",
    },
]

STATUS_BY_ID = {s["id"]: s for s in STATUSES}
STATUS_BY_LABEL = {s["label"]: s for s in STATUSES}
AGENT_LOCKED_STATUSES = {"planned", "building", "testing", "shipped"}

# 대외 창구 다섯 개. slug는 GitHub의 기존 카테고리와 「공백은 하이픈으로」 규칙에 맞춰 고정해 문서 링크가 쉽도록 한다.
CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "Ideas",
        "emoji": ":bulb:",
        "slug": "ideas",
        "is_answerable": False,
        "create": True,
        "description": "AutoClip에 바라는 기능. 사용 상황을 먼저 적고 Issue는 열지 마세요.",
    },
    {
        "name": "Use Cases",
        "emoji": ":clapper:",
        "slug": "use-cases",
        "is_answerable": False,
        "create": True,
        "description": "AutoClip으로 무엇을 만드나요: 게임 클립, 팟캐스트, 강의, 숏폼 드라마.",
    },
    {
        "name": "AI Models",
        "emoji": ":robot:",
        "slug": "ai-models",
        "is_answerable": False,
        "create": True,
        "description": "지원했으면 하는 모델이나 제공자, 그리고 지금 막힌 부분.",
    },
    {
        "name": "Q&A",
        "emoji": ":raising_hand:",
        "slug": "q-a",
        "is_answerable": True,
        "create": True,
        "description": "사용법, 모델 선택, 결과 조정. 재현되는 고장은 Issue로 열어 주세요.",
    },
    {
        "name": "Announcements",
        "emoji": ":mega:",
        "slug": "announcements",
        "is_answerable": False,
        "create": True,
        "description": "관리자가 올리는 버전, 알려진 문제, 방향 변경 소식.",
    },
]

# 저장소에 이미 있는 기본 카테고리. 삭제하지 않고 설명만 바꿔, 존재하지 않는 곳으로 사람을 보내지 않도록 한다.
SIDE_CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "General",
        "emoji": ":speech_balloon:",
        "slug": "general",
        "is_answerable": False,
        "create": False,
        "description": "맞는 분류가 없을 때만 쓰세요. 기능 아이디어는 Ideas, 활용 사례는 Use Cases, 모델은 AI Models로.",
    },
    {
        "name": "Polls",
        "emoji": ":ballot_box:",
        "slug": "polls",
        "is_answerable": False,
        "create": False,
        "description": "커뮤니티 투표가 필요할 때 관리자가 엽니다. 평소 아이디어는 Ideas에 올려 주세요.",
    },
    {
        "name": "Show and tell",
        "emoji": ":raised_hands:",
        "slug": "show-and-tell",
        "is_answerable": False,
        "create": False,
        "description": "AutoClip으로 만든 완성본을 보여 주세요. 활용 방법 설명은 Use Cases에 올려 주세요.",
    },
]

FEATURE_LABEL = {
    "name": "feature",
    "color": "1f6feb",
    "description": "backlog에 들어간 요구 사항. 아직 구상 중인 아이디어는 Issue가 아니라 Discussions에 올려 주세요.",
}

STOP_CHARS = set("的了是在我你他她它这那个和与或及也都很就还把被让给对从到为而而且并吗呢吧啊呀嘛着过地得")
STOP_BIGRAMS = {
    "希望", "支持", "可以", "一个", "什么", "怎么", "如何", "如果", "我们", "你们",
    "功能", "觉得", "应该", "想要", "需要", "就是", "还是", "这个", "那个", "一下",
}
EN_STOP = {
    "the", "and", "for", "with", "this", "that", "auto", "clip", "autoclip",
    "please", "would", "like", "want", "need", "from", "have", "just", "into",
    "feature", "support",
}


def category_url(slug: str) -> str:
    return f"https://github.com/{REPO}/discussions/categories/{slug}"


def tokens(text: str) -> set[str]:
    """중국어 두 글자 조각 + 영어 단어. 중복 가능성을 알리는 용도이며 사람이 읽는 것을 대신하지 않는다."""
    out: set[str] = set()
    for seg in re.findall(r"[\u4e00-\u9fff]+", text or ""):
        chars = [c for c in seg if c not in STOP_CHARS]
        s = "".join(chars)
        if len(s) >= 2:
            out.update(s[i : i + 2] for i in range(len(s) - 1))
        elif len(s) == 1:
            out.add(s)
    out -= STOP_BIGRAMS
    for word in re.findall(r"[a-z][a-z0-9+.-]{2,}", (text or "").lower()):
        if word not in EN_STOP:
            out.add(word)
    return out


def find_overlaps(items: list[dict[str, Any]], *, min_shared: int = 2) -> list[dict[str, Any]]:
    """items에는 id / title / text가 필요하다. 공유 단어 수가 임계값에 이른 쌍을 반환한다."""
    prepared = [(item, tokens(f"{item.get('title', '')}\n{item.get('text', '')}")) for item in items]
    found: list[dict[str, Any]] = []
    for i, (left, lt) in enumerate(prepared):
        if len(lt) < min_shared:
            continue
        for right, rt in prepared[i + 1 :]:
            shared = sorted(lt & rt)
            if len(shared) < min_shared:
                continue
            union = lt | rt
            score = len(shared) / len(union) if union else 0
            found.append({
                "a": left["id"],
                "b": right["id"],
                "shared": shared[:8],
                "jaccard": round(score, 2),
            })
    found.sort(key=lambda row: (-len(row["shared"]), -row["jaccard"], row["a"], row["b"]))
    return found


def discussion_heat(item: dict[str, Any]) -> int:
    return int(item.get("upvotes") or 0) * 2 + int(item.get("comments") or 0) + int(item.get("reactions") or 0)


def plan_categories(existing: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    by_name = {c.get("name"): c for c in existing}
    creates: list[dict[str, Any]] = []
    updates: list[dict[str, Any]] = []
    for spec in [*CATEGORIES, *SIDE_CATEGORIES]:
        current = by_name.get(spec["name"])
        if current is None:
            if spec.get("create"):
                creates.append(spec)
            continue
        changed = {}
        for key, field in (("emoji", "emoji"), ("description", "description"), ("is_answerable", "isAnswerable")):
            if current.get(field) != spec[key]:
                changed[key] = spec[key]
        if changed:
            updates.append({"id": current.get("id"), "name": spec["name"], **changed})
    return {"create": creates, "update": updates}


def plan_labels(existing_names: set[str]) -> list[dict[str, str]]:
    wanted = [
        FEATURE_LABEL,
        *[
            {"name": spec["label"], "color": spec["color"], "description": spec["description"]}
            for spec in STATUSES
        ],
    ]
    return [label for label in wanted if label["name"] not in existing_names]


def plan_status_options(existing: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """Project Status에 쓸 옵션을 반환하며, 이미 일치하면 None을 반환한다."""
    desired_names = [s["name"] for s in STATUSES]
    by_name = {o.get("name"): o for o in existing}
    same_names = [o.get("name") for o in existing] == desired_names
    same_desc = all(
        (by_name.get(s["name"]) or {}).get("description") == s["description"]
        and (by_name.get(s["name"]) or {}).get("color") == s["project_color"]
        for s in STATUSES
    )
    if same_names and same_desc:
        return None
    payload = []
    for spec in STATUSES:
        item: dict[str, Any] = {
            "name": spec["name"],
            "color": spec["project_color"],
            "description": spec["description"],
        }
        current = by_name.get(spec["name"])
        if current and current.get("id"):
            item["id"] = current["id"]
        payload.append(item)
    return payload


def status_of_labels(names: list[str]) -> str | None:
    found = [STATUS_BY_LABEL[name]["id"] for name in names if name in STATUS_BY_LABEL]
    return found[0] if len(found) == 1 else (found[-1] if found else None)


def gh_graphql(query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = json.dumps({"query": query, "variables": variables or {}})
    proc = subprocess.run(
        ["gh", "api", "graphql", "--input", "-"],
        input=payload,
        text=True,
        capture_output=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "gh graphql 실패").strip())
    data = json.loads(proc.stdout or "{}")
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"], ensure_ascii=False)[:500])
    return data.get("data") or {}


def fetch_discussions(*, limit: int = 50) -> dict[str, Any]:
    query = """
    query($owner: String!, $name: String!, $cursor: String) {
      repository(owner: $owner, name: $name) {
        discussions(first: 50, after: $cursor, orderBy: {field: UPDATED_AT, direction: DESC}) {
          pageInfo { hasNextPage endCursor }
          nodes {
            number title url createdAt updatedAt body upvoteCount
            category { name }
            comments { totalCount }
            reactions { totalCount }
            author { login }
          }
        }
      }
    }
    """
    owner, name = REPO.split("/", 1)
    items: list[dict[str, Any]] = []
    cursor = None
    try:
        while len(items) < limit:
            data = gh_graphql(query, {"owner": owner, "name": name, "cursor": cursor})
            conn = data["repository"]["discussions"]
            for node in conn["nodes"]:
                items.append({
                    "id": f"discussion:{node['number']}",
                    "number": node["number"],
                    "title": node.get("title") or "",
                    "url": node.get("url") or "",
                    "category": (node.get("category") or {}).get("name") or "",
                    "created_at": node.get("createdAt") or "",
                    "updated_at": node.get("updatedAt") or "",
                    "author": (node.get("author") or {}).get("login") or "",
                    "upvotes": node.get("upvoteCount") or 0,
                    "comments": (node.get("comments") or {}).get("totalCount") or 0,
                    "reactions": (node.get("reactions") or {}).get("totalCount") or 0,
                    "text": node.get("body") or "",
                })
                if len(items) >= limit:
                    break
            if not conn["pageInfo"]["hasNextPage"]:
                break
            cursor = conn["pageInfo"]["endCursor"]
    except Exception as exc:  # noqa: BLE001 — gh 또는 권한이 없어도 주간 리포트는 계속 진행되어야 한다
        return {"ok": False, "items": [], "note": str(exc)}
    return {"ok": True, "items": items, "note": ""}


def fetch_open_issues() -> dict[str, Any]:
    proc = subprocess.run(
        ["gh", "issue", "list", "--repo", REPO, "--state", "open", "--limit", "100",
         "--json", "number,title,labels,url,createdAt,body"],
        text=True, capture_output=True, timeout=60,
    )
    if proc.returncode != 0:
        return {"ok": False, "items": [], "note": (proc.stderr or proc.stdout or "gh issue list 실패").strip()}
    items = []
    for raw in json.loads(proc.stdout or "[]"):
        labels = [label.get("name", "") for label in raw.get("labels") or []]
        items.append({
            "id": f"issue:{raw['number']}",
            "number": raw["number"],
            "title": raw.get("title") or "",
            "url": raw.get("url") or "",
            "labels": labels,
            "status": status_of_labels(labels),
            "created_at": raw.get("createdAt") or "",
            "text": raw.get("body") or "",
        })
    return {"ok": True, "items": items, "note": ""}
