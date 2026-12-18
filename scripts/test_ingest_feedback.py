#!/usr/bin/env python3
"""앱 내 의견 수집의 순수 함수 테스트. PostHog나 GitHub에 접속하지 않는다."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ingest_app_feedback import (  # noqa: E402
    current_app_version,
    fetch_events,
    is_meaningful_feedback_text,
    is_stale_version,
    known_ids_in,
    plan_posts,
    public_body,
)


def _current_version_str() -> str:
    ver = current_app_version()
    return ".".join(str(part) for part in ver) if ver else "1.7.6"


def event(**overrides):
    base = {
        "timestamp": "2026-09-21T00:00:00Z",
        "feedback_id": "11111111-1111-4111-8111-111111111111",
        "category": "bug",
        "text": "진행률이 분석 중에서 멈췄어요",
        "source": "failure",
        "stage": "ANALYZE",
        "app_version": _current_version_str(),
        "os": "windows",
        "arch": "x64",
        "llm_provider": "ollama",
        "llm_model": "qwen2.5",
        "error_message": "timeout sk-test-abc1234567890",
        "contact": "person@example.com",
    }
    base.update(overrides)
    return base


def test_bug_becomes_issue_without_email_or_secret() -> None:
    posts = plan_posts([event()], set())
    assert len(posts) == 1
    post = posts[0]
    assert post["kind"] == "issue"
    assert post["labels"] == ["bug", "needs-triage", "from-app"]
    assert "person@example.com" not in post["body"]
    assert "sk-test-abc1234567890" not in post["body"]
    assert "[redacted]" in post["body"]
    assert "11111111-1111-4111-8111-111111111111" in post["body"]


def test_ideas_and_questions_go_to_discussions() -> None:
    posts = plan_posts([
        event(timestamp="2026-09-21T00:00:02Z", feedback_id="33333333-3333-4333-8333-333333333333", category="other", text="설치 파일은 어디서 받나요"),
        event(timestamp="2026-09-21T00:00:01Z", feedback_id="22222222-2222-4222-8222-222222222222", category="idea", text="내보낼 때 화면비를 기억해 주세요"),
    ], set())
    assert [post["kind"] for post in posts] == ["discussion", "discussion"]
    assert [post["category"] for post in posts] == ["Ideas", "Q&A"]
    assert posts[0]["title"].startswith("[아이디어] ")


def test_known_ids_and_invalid_rows_are_skipped() -> None:
    known = known_ids_in([
        "의견 번호: 11111111-1111-4111-8111-111111111111",
        "<!-- feedback-id:44444444-4444-4444-8444-444444444444 -->",
    ])
    posts = plan_posts([
        event(),
        event(feedback_id="not-a-uuid", text="이 글에는 번호가 없음"),
        event(feedback_id="55555555-5555-4555-8555-555555555555", category="nope", text="분류가 맞지 않음"),
        event(feedback_id="66666666-6666-4666-8666-666666666666", text="짧"),
        event(feedback_id="77777777-7777-4777-8777-777777777777", text="이 글은 새로운 고장"),
    ], known)
    assert [post["feedback_id"] for post in posts] == ["77777777-7777-4777-8777-777777777777"]


def test_same_batch_and_cap() -> None:
    rows = [
        event(timestamp=f"2026-09-21T00:00:{index:02d}Z", feedback_id=f"88888888-8888-4888-8888-{index:012d}", text=f"{index}번째 의견 내용")
        for index in range(25)
    ]
    rows.append(event(
        timestamp="2026-09-21T00:00:03Z",
        feedback_id="88888888-8888-4888-8888-000000000000",
        text="중복된 첫 글도 버려야 함",
    ))
    posts = plan_posts(rows, set(), limit=20)
    assert len(posts) == 20
    assert len({post["feedback_id"] for post in posts}) == 20


def test_public_body_has_no_contact_field() -> None:
    item = {
        "feedback_id": "11111111-1111-4111-8111-111111111111",
        "category": "bug",
        "text": "설정 화면이 열리지 않아요",
        "source": "settings",
        "stage": "",
        "error_message": "",
        "version": "1.3.1",
        "os": "macos",
        "arch": "arm64",
        "llm_provider": "",
        "llm_model": "",
    }
    body = public_body(item)
    assert "contact" not in body
    assert "이메일은 관리자의 수집 기록에만 남으며" in body


def test_error_code_and_transcription_context_survive_ingest() -> None:
    post = plan_posts([event(error_code="subtitle_setup", transcription_provider="whisper_local", transcription_model="tiny")], set())[0]
    assert "오류 코드: subtitle_setup" in post["body"]
    assert "전사 모델: whisper_local / tiny" in post["body"]
    assert "모델: ollama / qwen2.5" in post["body"]
    post = plan_posts([event(error_code="private-path", transcription_provider="private-url")], set())[0]
    assert "private-path" not in post["body"] and "private-url" not in post["body"]


def test_posthog_query_retries_503_and_429_but_not_other_client_errors() -> None:
    import io
    import os
    import urllib.error
    import urllib.request

    import ingest_app_feedback as ingest

    calls = {"n": 0}
    sleeps: list[float] = []
    original = urllib.request.urlopen
    ingest.time.sleep = lambda delay: sleeps.append(delay)

    class Body:
        def __init__(self, payload: bytes):
            self.payload = payload

        def read(self) -> bytes:
            return self.payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def flaky(req, timeout=30):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(req.full_url, 503, "busy", {}, io.BytesIO(b"busy"))
        if calls["n"] == 2:
            raise urllib.error.HTTPError(req.full_url, 429, "slow", {}, io.BytesIO(b"slow"))
        return Body(b'{"results":[]}')

    os.environ["POSTHOG_PERSONAL_API_KEY"] = "phx_test"
    urllib.request.urlopen = flaky
    try:
        result = fetch_events(1)
    finally:
        urllib.request.urlopen = original
    assert result["ok"] is True
    assert calls["n"] == 3
    assert sleeps == [0.4, 0.8]

    calls["n"] = 0

    def rejected(req, timeout=30):
        calls["n"] += 1
        raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(b"nope"))

    urllib.request.urlopen = rejected
    try:
        failed = fetch_events(1)
    finally:
        urllib.request.urlopen = original
        os.environ.pop("POSTHOG_PERSONAL_API_KEY", None)
    assert failed["ok"] is False
    assert calls["n"] == 1
    assert "400" in failed["note"]
    assert "nope" in failed["note"]


def test_stale_versions_are_skipped_and_counted() -> None:
    cur = (1, 7, 6)
    assert is_stale_version("1.6.9", cur) is True
    assert is_stale_version("1.6.0", cur) is True
    assert is_stale_version("1.7.3", cur) is True
    assert is_stale_version("1.7.4", cur) is False
    assert is_stale_version("1.7.6", cur) is False
    assert is_stale_version("v1.7.7", cur) is False
    assert is_stale_version("1.8.0", cur) is False
    assert is_stale_version("", cur) is False

    stats: dict[str, int] = {}
    posts = plan_posts(
        [
            event(feedback_id="11111111-1111-4111-8111-000000000001", app_version="1.6.8", text="이전 버전 오류 기록"),
            event(feedback_id="11111111-1111-4111-8111-000000000002", app_version="1.7.3", text="패치 버전 세 개 뒤처짐"),
            event(feedback_id="11111111-1111-4111-8111-000000000003", app_version="1.7.4", text="패치 버전 두 개 뒤처짐은 유지"),
            event(feedback_id="11111111-1111-4111-8111-000000000004", app_version="1.7.6", text="현재 버전의 실제 고장"),
            event(feedback_id="11111111-1111-4111-8111-000000000005", app_version="", text="버전 번호가 없는 고장"),
        ],
        set(),
        current_version=cur,
        stats=stats,
    )
    assert [p["feedback_id"] for p in posts] == [
        "11111111-1111-4111-8111-000000000003",
        "11111111-1111-4111-8111-000000000004",
        "11111111-1111-4111-8111-000000000005",
    ]
    assert stats["skipped_stale_version"] == 2


def test_output_card_feedback_routes_to_discussions_not_bug_issues() -> None:
    posts = plan_posts(
        [
            event(
                timestamp="2026-09-21T00:00:01Z",
                feedback_id="22222222-2222-4222-8222-000000000001",
                category="bug",
                source="output_card",
                stage="output_card",
                text="[template=clean] tags=bad_selection 구간을 잘못 골랐어요",
            ),
            event(
                timestamp="2026-09-21T00:00:02Z",
                feedback_id="22222222-2222-4222-8222-000000000002",
                category="idea",
                source="output_card",
                stage="output_card",
                text="[template=clean] 자막 색을 직접 고르고 싶어요",
            ),
            event(
                timestamp="2026-09-21T00:00:03Z",
                feedback_id="22222222-2222-4222-8222-000000000003",
                category="bug",
                source="failure",
                stage="RENDER",
                text="렌더링해서 내보낼 때 오류로 종료돼요",
            ),
            event(
                timestamp="2026-09-21T00:00:04Z",
                feedback_id="22222222-2222-4222-8222-000000000004",
                category="bug",
                source="settings",
                stage="",
                text="설정 화면에서 키를 저장해도 반응이 없어요",
            ),
        ],
        set(),
    )
    assert [(p["kind"], p.get("category")) for p in posts] == [
        ("discussion", "Q&A"),
        ("discussion", "Ideas"),
        ("issue", None),
        ("issue", None),
    ]


def test_meaningless_or_gibberish_short_text_is_filtered() -> None:
    for noisy in [
        "test",
        "hello",
        "12345",
        "12345678",
        "aaaaaa",
        "ababab",
        "asdfghjkl",
        "qwerty",
        "test123",
        "!!!!????",
        "啊啊啊啊",
    ]:
        assert is_meaningful_feedback_text(noisy) is False, f"expected noise to be filtered: {noisy!r}"

    for valid in [
        "生成不出",
        "字幕修改",
        "Mac 闪退",
        "[template=clean] tags=bad_selection",
        "export failed with error 500",
        "Не работает экспорт",
        "자막 수정",
        "لا يعمل التصدير",
        "ส่งออกวิดีโอไม่ได้",
    ]:
        assert is_meaningful_feedback_text(valid) is True, f"expected valid feedback to pass: {valid!r}"

    stats: dict[str, int] = {}
    posts = plan_posts(
        [
            event(feedback_id="33333333-3333-4333-8333-000000000001", text="asdfghjkl"),
            event(feedback_id="33333333-3333-4333-8333-000000000002", text="12345"),
            event(feedback_id="33333333-3333-4333-8333-000000000003", text="생성이 안 돼요"),
            event(feedback_id="33333333-3333-4333-8333-000000000004", text="자막 고치기"),
        ],
        set(),
        stats=stats,
    )
    assert [p["feedback_id"] for p in posts] == [
        "33333333-3333-4333-8333-000000000003",
        "33333333-3333-4333-8333-000000000004",
    ]
    assert stats["skipped_invalid_or_noise"] == 2


if __name__ == "__main__":
    test_bug_becomes_issue_without_email_or_secret()
    test_ideas_and_questions_go_to_discussions()
    test_known_ids_and_invalid_rows_are_skipped()
    test_same_batch_and_cap()
    test_public_body_has_no_contact_field()
    test_error_code_and_transcription_context_survive_ingest()
    test_posthog_query_retries_503_and_429_but_not_other_client_errors()
    test_stale_versions_are_skipped_and_counted()
    test_output_card_feedback_routes_to_discussions_not_bug_issues()
    test_meaningless_or_gibberish_short_text_is_filtered()
    print("ok")
