"""Argument parser construction for the `autoclip` CLI."""
from __future__ import annotations

import argparse

from backend import __version__
from backend.services.local_runner import PROVIDER_CHOICES


def _cli():
    from backend import cli

    return cli


def _add_llm_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("모델(생략하면 데스크톱 앱 설정 페이지의 설정 사용)")
    g.add_argument(
        "--provider",
        choices=PROVIDER_CHOICES,
        help="dashscope / openai / gemini / deepseek / seed / kimi / glm / grok / infistar / api88 / apimart, 또는 로컬 프리셋 ollama / lmstudio",
    )
    g.add_argument("--model", help="모델 이름, 예: qwen-plus, gpt-4o-mini, qwen2.5:7b")
    g.add_argument("--base-url", help="OpenAI 호환 인터페이스 주소(provider=openai일 때 사용, ollama/lmstudio는 기본값 있음)")
    g.add_argument("--api-key", help="더 이상 사용되지 않습니다. 환경 변수 AUTOCLIP_API_KEY를 사용하세요. 그래도 전달하면 stderr에 경고를 출력합니다")


def build_parser() -> argparse.ArgumentParser:
    c = _cli()
    p = argparse.ArgumentParser(
        prog="autoclip",
        description="AutoClip 명령줄: 명령 한 줄로 긴 영상을 하이라이트 클립으로 자릅니다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=c.__doc__.split("\n\n", 1)[1] if c.__doc__ else None,
    )
    p.add_argument("--data-dir", help="데이터 디렉터리(기본값은 데스크톱 앱과 공유, AUTOCLIP_DATA_DIR로도 지정 가능)")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("-v", "--verbose", action="store_true", help="터미널에 백엔드 로그 출력")
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("produce", help="1.5 원클릭 제작: 플랫폼 영상, 표지, 게시 문구, 게시 패키지(데스크톱 설정 공유)")
    q.add_argument("source", help="로컬 영상 경로 또는 HTTPS YouTube / Bilibili 링크")
    q.add_argument(
        "--platform",
        action="append",
        help="플랫폼, 반복 지정 가능: douyin / xiaohongshu / wechat_channels / kuaishou / bilibili / tiktok / instagram_reels / youtube_shorts / youtube_long / x / linkedin / threads / bluesky",
    )
    q.add_argument("--name")
    q.add_argument("--srt", help="로컬 SRT 자막 파일")
    q.add_argument("--instruction", default="")
    q.add_argument(
        "--portrait-style",
        choices=["auto", "interview", "podcast"],
        default="auto",
        help="세로형 레이아웃. 화면 비율과 텍스트 언어는 여전히 플랫폼 기준",
    )
    q.add_argument(
        "--template",
        help="편집 스타일(내장 및 설치된 템플릿과 classic 클래식을 동적으로 지원, list_styles 또는 /api/v1/studio/templates로 조회 가능)",
    )
    q.add_argument("--browser", choices=["chrome", "edge", "firefox", "safari"])
    q.add_argument("--timeout", type=float, default=7200, help="대기 시간(초). 시간이 초과되어도 프로젝트는 취소되지 않음")
    q.add_argument("--json", action="store_true", help="stdout에 JSON 결과만 출력")
    q.set_defaults(func=c.cmd_produce)

    outputs = sub.add_parser("outputs", help="원클릭 제작 진행률과 파일 경로 조회(생성은 실행하지 않음)")
    outputs.add_argument("project_id")
    outputs.add_argument("--export-kits", action="store_true", help="완료된 버전에 게시 패키지 ZIP 기록")
    outputs.set_defaults(func=c.cmd_outputs)

    ing = sub.add_parser("ingest", help="API Key 없이 영상을 가져와 로컬에서 전사하고, project_id와 자막을 출력해 외부 Agent가 분석하게 함")
    ing.add_argument("source", help="로컬 영상 경로 또는 HTTPS YouTube / Bilibili 링크")
    ing.add_argument("--name", help="프로젝트 이름")
    ing.add_argument("--srt", help="기존 자막 파일(로컬 전사 건너뜀)")
    ing.add_argument("--browser", choices=["chrome", "edge", "firefox", "safari"], help="링크를 다운로드할 때 Cookie를 읽어 올 브라우저")
    ing.add_argument("--no-transcribe", action="store_true", help="로컬 음성 전사 건너뜀")
    ing.add_argument("--keyframes", action="store_true", help="시각 분석용 저해상도 키프레임도 함께 추출")
    ing.set_defaults(func=c.cmd_ingest)

    rnd = sub.add_parser("render", help="API Key 없이 외부 JSON 클립 방안에 따라 결과물, 표지, 게시 패키지를 렌더링")
    rnd.add_argument("project_id", help="ingest가 반환한 project_id")
    rnd.add_argument("--plan", required=True, help="JSON 클립 방안 파일 경로(clips 배열 포함)")
    rnd.add_argument("--platform", action="append", help="방안에 지정된 대상 플랫폼을 덮어씀, 반복 지정 가능")
    rnd.add_argument("--template", help="편집 템플릿 ID 덮어쓰기(예: editorial, solo_magenta, depth_billboard)")
    rnd.add_argument("--no-subtitles", action="store_true", help="자막을 입히지 않음")
    rnd.add_argument("--brand-outro", action="store_true", help="브랜드 엔딩 추가")
    rnd.add_argument(
        "--portrait-layout",
        choices=["auto", "crop", "blur"],
        help="세로 화면 결과물 레이아웃: crop은 가득 채워 자름(auto 기본값), blur는 전체 화면을 유지하고 흐린 배경으로 채움(화면 녹화, PPT, 차트에 적합)",
    )
    rnd.add_argument("--no-kits", action="store_true", help="ZIP 게시 패키지를 만들지 않음")
    rnd.set_defaults(func=c.cmd_render)

    r = sub.add_parser("run", help="영상 하나를 처리해 클립과 모음을 출력")
    r.add_argument("video", help="영상 파일 경로")
    r.add_argument("--srt", help="기존 자막 파일(없으면 로컬 Whisper로 전사)")
    r.add_argument("--name", help="프로젝트 이름(기본값은 파일명)")
    r.add_argument(
        "--category",
        default="default",
        choices=["default", "knowledge", "business", "opinion", "experience", "speech", "content_review", "entertainment"],
        help="콘텐츠 유형, 프롬프트에 영향",
    )
    r.add_argument("--min-score", type=float, help="최소 점수 임계값 0–1(기본값 0.7, 클립이 0개이면 낮출 것)")
    r.add_argument("--copy", action="store_true", help="영상을 프로젝트 디렉터리로 복사(기본값은 하드 링크라 공간을 두 배로 쓰지 않음)")
    r.add_argument("--json", action="store_true", help="결과를 JSON으로 출력(스크립트 / agent용)")
    c._add_llm_args(r)
    r.set_defaults(func=c.cmd_run)

    l = sub.add_parser("list", help="프로젝트 목록 표시")
    l.add_argument("--limit", type=int, default=30)
    l.add_argument("--json", action="store_true")
    l.set_defaults(func=c.cmd_list)

    s = sub.add_parser("show", help="프로젝트 하나의 클립과 파일 경로 보기")
    s.add_argument("project_id")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=c.cmd_show)

    pr = sub.add_parser("providers", help="사용 가능한 모델 제공자와 로컬 프리셋 표시")
    pr.add_argument("--json", action="store_true")
    pr.set_defaults(func=c.cmd_providers)

    d = sub.add_parser("doctor", help="ffmpeg / Whisper / 모델 연결 점검")
    d.add_argument("--json", action="store_true")
    c._add_llm_args(d)
    d.set_defaults(func=c.cmd_doctor)

    m = sub.add_parser(
        "mcp", help="MCP server(stdio) 방식으로 실행해 Cursor / Claude / opencode가 호출할 수 있게 함. install 하위 명령은 클라이언트 설정을 자동으로 기록"
    )
    m.set_defaults(func=c.cmd_mcp)
    mi_sub = m.add_subparsers(dest="mcp_cmd")
    mi = mi_sub.add_parser("install", help="AutoClip을 MCP 클라이언트 설정에 기록(현재 opencode 지원)")
    mi.add_argument("client", nargs="?", default="opencode", choices=["opencode"], help="MCP 클라이언트(기본값 opencode)")
    mi.add_argument(
        "--scope",
        choices=["global", "project"],
        default="global",
        help="global=~/.config/opencode/opencode.json；project=<--dir 디렉터리>/opencode.json",
    )
    mi.add_argument("--dir", help="project 모드의 프로젝트 디렉터리(기본값은 현재 디렉터리)")
    mi.add_argument("--name", default="autoclip", help="설정에 쓸 MCP 서비스 이름(기본값 autoclip)")
    mi.add_argument("--print", dest="print_only", action="store_true", help="설정 조각만 출력하고 파일은 수정하지 않음")
    mi.add_argument("--force", action="store_true", help="기존 설정에 주석 / 후행 쉼표가 있으면 먼저 백업한 뒤 순수 JSON으로 다시 기록")
    mi.add_argument("--json", action="store_true")

    e = sub.add_parser("export", help="클립을 게시 가능한 결과물로 렌더링(9:16 / 자막 입히기 / 제목 카드)")
    e.add_argument("project_id")
    e.add_argument("--preset", default="douyin", choices=["douyin", "xiaohongshu", "shorts", "bilibili", "original"])
    e.add_argument("--clip", action="append", help="클립 id, 반복 지정 가능. 생략하면 전체 내보내기")
    e.add_argument("--no-subtitles", action="store_true")
    e.add_argument("--no-title", action="store_true")
    e.add_argument("--list-presets", action="store_true")
    e.add_argument("--json", action="store_true")
    e.set_defaults(func=c.cmd_export)

    pu = sub.add_parser(
        "publish", help="클립을 Bilibili(직접 게시) 또는 TikTok / Instagram / YouTube Shorts / X 등 해외 플랫폼(Upload-Post)에 게시"
    )
    pu.add_argument("project_id", nargs="?")
    pu.add_argument("--clip", action="append", help="클립 id, 반복 지정 가능. 생략하면 전체(--yes 필요)")
    pu.add_argument(
        "--platform",
        action="append",
        help="플랫폼, 반복 지정 또는 쉼표로 구분: bilibili, tiktok, instagram, youtube, facebook, linkedin, x, threads, pinterest, bluesky …",
    )
    pu.add_argument("--user", help="Upload-Post profile(기본값은 저장된 것 사용)")
    pu.add_argument(
        "--preset",
        choices=["douyin", "xiaohongshu", "shorts", "bilibili", "original"],
        help="게시 내보내기 프리셋. 생략하면 플랫폼에 따라 자동 선택(세로형 플랫폼은 shorts, 그 외는 original)",
    )
    pu.add_argument("--title", help="제목(기본값은 클립 제목)")
    pu.add_argument("--description", help="설명(YouTube / LinkedIn / Facebook / Pinterest / Bilibili)")
    pu.add_argument("--tid", type=int, default=21, help="Bilibili 투고 분류 ID(기본값 21 생활·일상, 자주 쓰는 값: 188 과학기술, 201 지식·교양, 17 게임)")
    pu.add_argument("--visibility", choices=["private", "public"], default="private", help="Bilibili 공개 범위(기본값 private 나만 보기)")
    pu.add_argument("--no-subtitles", action="store_true")
    pu.add_argument("--no-title", action="store_true", help="제목 카드를 넣지 않음")
    pu.add_argument("--schedule", help="예약 게시, ISO-8601, 예: 2026-10-01T09:00:00(Bilibili는 현재 시각보다 2시간 이후여야 함)")
    pu.add_argument("--timezone", help="IANA 시간대, --schedule과 함께 사용, 예: Asia/Shanghai")
    pu.add_argument(
        "--extra",
        action="append",
        metavar="KEY=VALUE",
        help="플랫폼 전용 필드를 그대로 전달, 예: privacy_level=SELF_ONLY、privacyStatus=unlisted、facebook_page_id=…",
    )
    pu.add_argument("--wait", action="store_true", help="제출 후 각 플랫폼의 결과가 나올 때까지 대기")
    pu.add_argument("--timeout", type=float, default=600, help="--wait 최대 대기 시간(초)")
    pu.add_argument("--yes", action="store_true", help="--clip을 지정하지 않을 때 전체 클립 게시를 확인")
    pu.add_argument("--api-key", help="Upload-Post API Key를 임시로 지정(--save와 함께 쓰면 저장)")
    pu.add_argument("--bilibili-cookie", help="Bilibili Cookie(SESSDATA, bili_jct, DedeUserID 포함, --save와 함께 쓰면 저장)")
    pu.add_argument("--bilibili-login", action="store_true", help="터미널에서 QR 스캔으로 Bilibili에 로그인하고 Cookie를 이 컴퓨터에 저장")
    pu.add_argument("--save", action="store_true", help="--api-key / --user / --bilibili-cookie를 데이터 디렉터리에 저장")
    pu.add_argument("--list-profiles", action="store_true", help="Upload-Post profile과 Bilibili 계정 상태 표시")
    pu.add_argument("--status", metavar="REQUEST_ID", help="한 번의 게시에 대한 플랫폼별 결과 조회")
    pu.add_argument("--json", action="store_true")
    pu.set_defaults(func=c.cmd_publish)
    return p
