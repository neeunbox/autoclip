#!/usr/bin/env python3
"""AutoClip 커뮤니티 보드를 GitHub에 설치한다.

기본값은 바꿀 내용만 출력한다. --apply를 붙여야 실제로 기록한다:

  - status:* 및 feature 라벨
  - 사용자 계정 아래의 공개 Project 「AutoClip Roadmap」, Status를 여섯 열로 변경

Discussion 카테고리에는 공개된 쓰기 API가 없다. 스크립트는 현재 상태와 비교해 웹에서 새로 만들거나 고쳐야 할 카테고리만 출력한다.

--seed-issues는 docs/community/roadmap-seed.json에서 「새 issue」 항목을
Issue로 만들어 Project에 넣는다. 이미 배포된 이력은 Project 소개에만 적고 별도 Issue를 열지 않는다.

사용법
  python3 scripts/setup_community_board.py
  python3 scripts/setup_community_board.py --apply
  python3 scripts/setup_community_board.py --apply --seed-issues
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from community_board import (  # noqa: E402
    CATEGORIES,
    FEATURE_LABEL,
    PROJECT_TITLE,
    REPO,
    STATUS_BY_ID,
    plan_categories,
    plan_labels,
    plan_status_options,
    gh_graphql,
)

ROOT = Path(__file__).resolve().parents[1]
SEED_PATH = ROOT / "docs" / "community" / "roadmap-seed.json"

REPO_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    id
    owner {
      __typename
      id
      login
      ... on User { projectsV2(first: 20) { nodes { id title number public } } }
      ... on Organization { projectsV2(first: 20) { nodes { id title number public } } }
    }
    discussionCategories(first: 25) { nodes { id name emoji description isAnswerable } }
  }
}
"""

STATUS_FIELD_QUERY = """
query($id: ID!) {
  node(id: $id) {
    ... on ProjectV2 {
      items(first: 1) { totalCount }
      field(name: "Status") {
        ... on ProjectV2SingleSelectField { id options { id name description color } }
      }
    }
  }
}
"""


def _gh_api(method: str, path: str, payload: dict | None = None) -> dict | list:
    cmd = ["gh", "api", "--method", method, path]
    proc = subprocess.run(
        cmd,
        input=json.dumps(payload) if payload is not None else None,
        text=True,
        capture_output=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or f"{method} {path} 실패").strip())
    if not proc.stdout.strip():
        return {}
    return json.loads(proc.stdout)


def load_context() -> dict:
    owner, name = REPO.split("/", 1)
    data = gh_graphql(REPO_QUERY, {"owner": owner, "name": name})
    return data["repository"]


def project_readme(seed: dict) -> str:
    lines = [
        "AutoClip 공개 로드맵입니다. 아이디어는 Discussions에 있고, 여기에는 진행하기로 정한 일만 둡니다.",
        "",
        "Exploring → Researching → Planned → Building → Testing → Shipped",
        "",
        "main에 병합했다고 릴리스된 것은 아닙니다. 코드가 main에 들어갔지만 아직 Release가 없는 카드는 Building에 머뭅니다. 여러 건을 모아 tag를 하나 달며, PR 하나만으로 릴리스하지 않습니다.",
        "",
        "규칙은 저장소의 `docs/COMMUNITY_BOARD.md`를 보세요.",
        "",
        "## 이미 릴리스됨",
        "",
    ]
    for item in seed.get("columns", {}).get("shipped", []):
        lines.append(f"- {item['title']}")
    return "\n".join(lines)


def apply_categories(repo: dict) -> None:
    """GitHub의 공개 GraphQL에는 Discussion 카테고리를 만들거나 수정하는 mutation이 없다. 여기서는 비교해서 목록만 출력한다."""
    plan = plan_categories(repo["discussionCategories"]["nodes"])
    if not plan["create"] and not plan["update"]:
        print("카테고리가 설계와 일치합니다.")
        return
    print("Discussion 카테고리는 저장소 웹에서 고쳐야 합니다(Settings → Discussions 또는 토론 페이지의 카테고리 편집):")
    for spec in plan["create"]:
        answerable = ", 답변 표시 가능으로 설정" if spec["is_answerable"] else ""
        print(f"  새로 만들기 {spec['emoji']} {spec['name']}{answerable}")
        print(f"    {spec['description']}")
    for spec in plan["update"]:
        print(f"  업데이트 {spec['name']}")
        if "emoji" in spec:
            print(f"    emoji {spec['emoji']}")
        if "description" in spec:
            print(f"    {spec['description']}")
        if "is_answerable" in spec:
            print(f"    답변 표시 가능: {spec['is_answerable']}")


def apply_labels(*, write: bool) -> None:
    raw = _gh_api("GET", f"repos/{REPO}/labels?per_page=100")
    existing = {item["name"]: item for item in raw} if isinstance(raw, list) else {}
    missing = plan_labels(set(existing))
    wanted = [
        FEATURE_LABEL,
        *[
            {"name": spec["label"], "color": spec["color"], "description": spec["description"]}
            for spec in STATUS_BY_ID.values()
        ],
    ]
    if not missing and all(_label_matches(existing.get(label["name"]), label) for label in wanted):
        print("라벨이 모두 있습니다.")
        return
    for label in missing:
        print(f"라벨 생성 {label['name']}")
        if write:
            _gh_api("POST", f"repos/{REPO}/labels", label)
    for label in wanted:
        current = existing.get(label["name"])
        if current and not _label_matches(current, label):
            print(f"라벨 업데이트 {label['name']}")
            if write:
                quoted = urllib.parse.quote(label["name"], safe="")
                _gh_api("PATCH", f"repos/{REPO}/labels/{quoted}", label)


def _label_matches(current: dict | None, wanted: dict) -> bool:
    if not current:
        return False
    return (
        (current.get("description") or "") == wanted["description"]
        and (current.get("color") or "").lower() == wanted["color"].lower()
    )


def ensure_project(repo: dict, seed: dict, *, write: bool) -> dict | None:
    projects = (repo["owner"].get("projectsV2") or {}).get("nodes") or []
    current = next((item for item in projects if item["title"] == PROJECT_TITLE), None)
    if current is None:
        print(f"공개 Project 「{PROJECT_TITLE}」 생성")
        if not write:
            return None
        created = gh_graphql(
            """
            mutation($input: CreateProjectV2Input!) {
              createProjectV2(input: $input) { projectV2 { id number public } }
            }
            """,
            {"input": {
                "ownerId": repo["owner"]["id"],
                "title": PROJECT_TITLE,
                "repositoryId": repo["id"],
            }},
        )["createProjectV2"]["projectV2"]
        current = created
    else:
        print(f"이미 있는 Project 「{PROJECT_TITLE}」#{current['number']}")
    if not write:
        return current
    gh_graphql(
        """
        mutation($input: UpdateProjectV2Input!) {
          updateProjectV2(input: $input) { projectV2 { id public } }
        }
        """,
        {"input": {
            "projectId": current["id"],
            "public": True,
            "shortDescription": "아이디어는 Discussions에서 받고, 여기에는 진행하기로 정한 일만 둡니다.",
            "readme": project_readme(seed),
        }},
    )
    field = gh_graphql(STATUS_FIELD_QUERY, {"id": current["id"]})["node"]
    status = field["field"]
    options = plan_status_options(status["options"])
    if options is None:
        print("Status 여섯 열이 이미 맞춰져 있습니다.")
    else:
        extra = [opt["name"] for opt in status["options"] if opt["name"] not in {s["name"] for s in options}]
        if extra and field["items"]["totalCount"]:
            print("Status에 보드 설계에 없는 열이 있고 Project에 이미 카드가 있습니다. 카드 상태가 지워지지 않도록 이번에는 Status를 바꾸지 않습니다.")
        else:
            if extra:
                print("기본 Status 열을 교체합니다: " + ", ".join(extra))
            gh_graphql(
                """
                mutation($input: UpdateProjectV2FieldInput!) {
                  updateProjectV2Field(input: $input) { projectV2Field { ... on ProjectV2SingleSelectField { id } } }
                }
                """,
                {"input": {"fieldId": status["id"], "singleSelectOptions": options}},
            )
            print("Status를 여섯 열로 기록했습니다.")
    return current


def seed_issues(project: dict | None, seed: dict, *, write: bool) -> None:
    if project is None:
        print("Project가 아직 없어 시드 Issue를 건너뜁니다. 먼저 --apply로 보드를 만드세요.")
        return
    field = gh_graphql(STATUS_FIELD_QUERY, {"id": project["id"]})["node"]["field"]
    option_ids = {opt["name"]: opt["id"] for opt in field["options"]}
    for status_id, items in seed.get("columns", {}).items():
        if status_id == "shipped":
            continue
        spec = STATUS_BY_ID[status_id]
        for item in items:
            if item.get("track") != "new-issue":
                action = "기존 Issue에 추가" if item.get("issue") else "문서에만 기록"
                print(f"{spec['name']} · {action} · {item['title']}")
                if write and item.get("issue"):
                    _place_existing(project["id"], field["id"], option_ids[spec["name"]], int(item["issue"]), spec["label"])
                continue
            print(f"{spec['name']} · 새 Issue · {item['title']}")
            if not write:
                continue
            created = _gh_api("POST", f"repos/{REPO}/issues", {
                "title": item["title"],
                "body": _issue_body(item),
                "labels": ["feature", spec["label"]],
            })
            _add_to_project(project["id"], field["id"], option_ids[spec["name"]], created["node_id"])


def _issue_body(item: dict) -> str:
    lines = [item.get("body") or "`docs/COMMUNITY_BOARD.md`의 초기 보드를 보세요.", ""]
    if item.get("acceptance"):
        lines.extend(["## 검수 기준", "", *[f"- [ ] {line}" for line in item["acceptance"]], ""])
    lines.append("출처: `docs/community/roadmap-seed.json`. 논의는 계속 Discussions를 기준으로 하며, 여기는 진행하기로 정한 항목입니다.")
    return "\n".join(lines)


def _place_existing(project_id: str, field_id: str, option_id: str, number: int, label: str) -> None:
    issue = _gh_api("GET", f"repos/{REPO}/issues/{number}")
    names = {item["name"] for item in issue.get("labels") or []}
    if label not in names:
        _gh_api("POST", f"repos/{REPO}/issues/{number}/labels", {"labels": [label]})
    _add_to_project(project_id, field_id, option_id, issue["node_id"])


def _add_to_project(project_id: str, field_id: str, option_id: str, content_id: str) -> None:
    added = gh_graphql(
        """
        mutation($input: AddProjectV2ItemByIdInput!) {
          addProjectV2ItemById(input: $input) { item { id } }
        }
        """,
        {"input": {"projectId": project_id, "contentId": content_id}},
    )
    gh_graphql(
        """
        mutation($input: UpdateProjectV2ItemFieldValueInput!) {
          updateProjectV2ItemFieldValue(input: $input) { projectV2Item { id } }
        }
        """,
        {"input": {
            "projectId": project_id,
            "itemId": added["addProjectV2ItemById"]["item"]["id"],
            "fieldId": field_id,
            "value": {"singleSelectOptionId": option_id},
        }},
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="GitHub에 기록합니다. 기본값은 계획만 출력")
    parser.add_argument("--seed-issues", action="store_true", help="시드 파일에 따라 카드를 넣습니다. Project가 이미 있어야 함")
    args = parser.parse_args()
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    repo = load_context()
    print(f"저장소 {REPO} · 소유자 {repo['owner']['login']}({repo['owner']['__typename']})")
    apply_categories(repo)
    try:
        apply_labels(write=args.apply)
    except RuntimeError as exc:
        print(f"라벨은 바뀌지 않았습니다: {exc}")
    project = None
    try:
        project = ensure_project(repo, seed, write=args.apply)
    except RuntimeError as exc:
        print(f"Project는 바뀌지 않았습니다: {exc}")
        print("오류가 project 권한과 관련 있다면 로컬에서 `gh auth refresh -s project,read:project`를 실행한 뒤 --apply를 다시 실행하세요.")
    if args.seed_issues:
        seed_issues(project, seed, write=args.apply)
    print("")
    print("카테고리 양식은 API로 연결되지 않습니다. 카테고리를 만든 뒤 저장소 Settings → Discussions에서 각 카테고리에 양식을 선택하세요:")
    for spec in CATEGORIES:
        print(f"  {spec['name']:16} ← .github/DISCUSSION_TEMPLATE/{spec['slug']}.yml")
    if not args.apply:
        print("\n미리보기입니다. 확인 후 다음을 실행하세요:python3 scripts/setup_community_board.py --apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
