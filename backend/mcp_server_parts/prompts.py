"""MCP prompt recipes exposed by the AutoClip MCP server."""
from __future__ import annotations

from typing import Any


def prompt_clip_obs_gaming_highlights(
    focus: str = "팀 와이프, 비명, 피 한 칸 역전승, 폭소 실수",
    max_clips: int = 5,
    platform: str = "youtube_shorts",
    since_hours: int = 24,
) -> str:
    return (
        f"다음 단계에 따라 최근 OBS 녹화를 게임 하이라이트 세로형 숏폼 영상으로 만들어 주세요:\n"
        f"1. 먼저 `check_environment`를 호출해 로컬 ffmpeg와 모델 환경이 준비되었는지 확인합니다.\n"
        f"2. `list_recordings(since_hours={since_hours}, limit=10)`을 호출해 어젯밤 또는 최근 OBS 녹화의 절대 경로를 찾습니다. 여러 개가 발견되면 가장 최신이면서 용량이 가장 큰 녹화를 우선 고르고 저에게 확인을 받으세요.\n"
        f"3. `list_styles`를 호출해 설치된 스타일을 확인하고, 대비가 강한 감정 자막 템플릿(예: `street`, `streamer_pip`, `streamer_split`)을 우선 고릅니다.\n"
        f"4. `start_quick_output`을 호출하며 다음을 전달합니다:\n"
        f"   - `source`: 선택한 녹화의 절대 경로\n"
        f'   - `platforms`: ["{platform}"]\n'
        f'   - `goal`: "highlight"\n'
        f'   - `replay_source`: "obs"\n'
        f"   - `max_clips`: {max_clips}\n"
        f'   - `portrait_layout`: "crop"\n'
        f"   - `template`: 선택한 감정 자막 템플릿\n"
        f'   - `instruction`: "{focus} 구간을 중점적으로 찾고, 반응의 앞뒤 맥락을 온전히 살리며, 자막에서 감정 키워드를 강조"\n'
        f"5. `poll_after_sec`에 따라 `get_quick_output_status`를 폴링하고, 완료되면 `export_kits=true`로 각 영상의 영상 파일, 커버, 문구, ZIP 경로를 반환합니다."
    )


def prompt_clip_podcast_to_shorts(
    source: str,
    platforms: str = "youtube_shorts,douyin",
    template: str = "editorial",
    max_clips: int = 5,
) -> str:
    return (
        f"AutoClip으로 `{source}`를 처리해 주세요:\n"
        f"1. `get_version`과 `list_styles`를 호출해 버전과 `{template}` 스타일을 사용할 수 있는지 확인합니다.\n"
        f'2. `start_quick_output(source="{source}", platforms={[p.strip() for p in platforms.split(",") if p.strip()]}, goal="content", template="{template}", max_clips={max_clips}, portrait_layout="crop")`를 호출합니다.\n'
        f"3. `poll_after_sec`에 따라 `get_quick_output_status`를 폴링하고 진행 상황을 보고합니다.\n"
        f"4. 최종 상태가 되면 `get_quick_output_status(project_id=..., export_kits=true)`를 호출해 영상, 커버, 게시 문구, ZIP 경로를 전달합니다."
    )


def prompt_clip_zero_api_key(
    source: str,
    platform: str = "youtube_shorts",
    template: str = "editorial",
) -> str:
    return (
        f"API Key 불필요 모드로 `{source}`를 처리해 주세요(추가 모델 API Key를 쓰지 않고 현재 Agent의 능력을 그대로 재사용합니다):\n"
        f'1. `prepare_media(source="{source}")`를 호출해 로컬에서 다운로드와 자막 전사를 마치고 `project_id`와 `srt_path`를 받습니다.\n'
        f"2. 자막 내용을 읽고 직접 3–5개의 하이라이트 구간을 고릅니다. 관점이 완결되고 도입부에 훅이 있는 구간이어야 하며, 각 구간의 `start`, `end`, `title`, `hook`, `cover_title`, `caption`, `tags`를 계획합니다.\n"
        f'3. `render_from_plan(project_id=..., clips=[...], platforms=["{platform}"], template="{template}", export_kits=true)`를 호출해 로컬 렌더링을 완료하고 영상, 커버, 게시 패키지를 전달합니다.'
    )


def prompt_clone_viral_style(reference_video: str, target_video: str) -> str:
    return (
        f"`skills/template-cloner/SKILL.md`에 따라 참고 영상 `{reference_video}`의 시각 레이아웃, 글꼴, 색 구성을 분석하고, 새 AutoClip 템플릿으로 생성해 핫 설치해 주세요. "
        f"그다음 `list_styles`를 호출해 새 템플릿이 준비되었는지 확인하고, `start_quick_output`으로 `{target_video}`를 새 템플릿으로 렌더링한 뒤 게시 패키지를 내보내세요."
    )


def prompt_batch_repurpose_folder(
    directory: str,
    platform: str = "douyin",
    template: str = "editorial",
) -> str:
    return (
        f"디렉터리 `{directory}`의 영상을 순차적으로 일괄 처리해 주세요(한 번에 하나만 제출하고 병렬 처리는 금지):\n"
        f'1. `list_recordings(directory="{directory}", limit=20)`을 호출해 처리할 영상을 모두 나열하고 목록을 저에게 확인받습니다.\n'
        f'2. 영상마다 `start_quick_output(source=..., platforms=["{platform}"], template="{template}")`를 호출하고, 최종 상태가 될 때까지 폴링한 뒤 `export_kits=true`를 사용합니다.\n'
        f"3. 모두 끝나면 표로 정리합니다(소스, project_id, 상태, 게시 패키지 ZIP 경로). 실패한 항목은 따로 나열하고, 이미 성공한 항목은 다시 실행하지 않습니다."
    )


def register_prompts(server: Any) -> None:
    server.prompt(
        name="clip_obs_gaming_highlights",
        description="어젯밤 OBS 게임 녹화를 스캔해 팀 와이프/비명/역전승 같은 하이라이트 구간을 찾고, 강조된 감정 자막을 입혀 세로형 Shorts/TikTok/더우인 영상 여러 개로 내보냅니다.",
    )(prompt_clip_obs_gaming_highlights)
    server.prompt(
        name="clip_podcast_to_shorts",
        description="YouTube/Bilibili 팟캐스트 또는 로컬 인터뷰 긴 영상을 여러 플랫폼용 세로형 영상, 커버, 게시 패키지로 잘라 냅니다.",
    )(prompt_clip_podcast_to_shorts)
    server.prompt(
        name="clip_zero_api_key",
        description="API Key 불필요 모드: 로컬에서 다운로드·전사한 뒤, 현재 Claude Code / Cursor / Codex 호스트 Agent가 자막을 읽고 구간을 골라 로컬 렌더링 엔진을 호출해 영상을 만듭니다.",
    )(prompt_clip_zero_api_key)
    server.prompt(
        name="clone_viral_style",
        description="히트한 숏폼 영상을 참고해 자막 레이아웃/색 구성 스타일을 추출·복제하여 새 AutoClip 템플릿으로 만들고 적용해 영상을 제작합니다.",
    )(prompt_clone_viral_style)
    server.prompt(
        name="batch_repurpose_folder",
        description="로컬 디렉터리의 긴 영상 여러 개를 순차적으로 스캔해 차례로 게시 패키지를 만들고 결과 표로 정리합니다.",
    )(prompt_batch_repurpose_folder)
