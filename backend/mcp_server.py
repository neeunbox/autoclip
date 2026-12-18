"""
AutoClip MCP server(stdio; Facade, 핵심 도구와 프롬프트는 역할별로 mcp_server_parts/에 분리).
"""
from __future__ import annotations

import inspect
import logging
import sys
import threading
import time
from typing import Any, Dict

from backend import __version__

if __name__ == "__main__" and "backend.mcp_server" not in sys.modules:
    sys.modules["backend.mcp_server"] = sys.modules[__name__]
    if "backend" in sys.modules:
        setattr(sys.modules["backend"], "mcp_server", sys.modules[__name__])

from backend.services import mcp_telemetry
from backend.services.local_runner import (
    LLMOverride,
    RunRequest,
    configure_environment,
    setup_logging,
)

logger = logging.getLogger(__name__)

try:  # mcp 2.x
    from mcp.server.mcpserver import Context, MCPServer as _Server  # type: ignore
except ImportError:  # mcp 1.x
    try:
        from mcp.server.fastmcp import Context, FastMCP as _Server  # type: ignore
    except ImportError as e:  # pragma: no cover
        raise SystemExit("mcp SDK가 없습니다: pip install mcp") from e

from backend.mcp_server_parts.prompts import (  # noqa: E402
    prompt_batch_repurpose_folder,
    prompt_clip_obs_gaming_highlights,
    prompt_clip_podcast_to_shorts,
    prompt_clip_zero_api_key,
    prompt_clone_viral_style,
    register_prompts,
)
from backend.mcp_server_parts.publish_and_v2 import (  # noqa: E402
    _disabled,
    _present_tool,
    _sync_v2_tools,
    _v2_enabled,
    cancel_job,
    check_environment,
    export_clip,
    get_publish_status,
    list_publish_profiles,
    list_styles,
    publish_bilibili,
    publish_clip,
    register_publish_tools,
)
from backend.mcp_server_parts.quick_and_jobs import (  # noqa: E402
    _env_api_key,
    _job_update,
    _make_override,
    _make_request,
    _run_job,
    clip_video,
    get_job_status,
    get_project,
    get_quick_output_status,
    get_version,
    list_projects,
    list_providers,
    list_recordings,
    prepare_media_tool,
    register_core_tools,
    render_from_plan_tool,
    start_clip_job,
    start_quick_output,
)

INSTRUCTIONS = """AutoClip은 긴 영상을 지정한 플랫폼에 맞는 영상, 커버, 게시 문구, ZIP 게시 패키지로 자동 제작합니다.
start_quick_output + get_quick_output_status를 우선 사용하세요. platforms는 douyin, xiaohongshu, bilibili, tiktok, reels, shorts, youtube_long을 지원합니다.
데스크톱 앱의 모델 및 엔딩 설정을 공유하며, 자막이 없으면 자동으로 전사합니다. 완료 후 export_kits=true로 게시 패키지를 받으세요.
【API Key 불필요 모드(현재 Claude Code / Codex / Cursor / Gemini 구독 한도를 재사용)】:
AUTOCLIP_API_KEY가 설정되어 있지 않고 데스크톱 앱에도 모델이 설정되어 있지 않다면, 모델 호출이 없는 두 단계 경로를 바로 사용하세요.
1) prepare_media(source=...)를 호출해 project_id와 로컬 전사 자막 transcript_preview / srt_path를 받습니다(LLM 호출 0회).
2) 현재 호스트 Agent인 당신이 직접 자막을 읽고 하이라이트 구간, 제목, 게시 문구를 고릅니다.
3) render_from_plan(project_id=..., clips=[...], platforms=[...], template=...)을 호출해 영상, 커버, 게시 패키지를 로컬에서 렌더링합니다(LLM 호출 0회).
기존 방식의 원본 클립 / 모음집이 필요하면, 사용자가 준 로컬 영상 경로로 clip_video(또는 start_clip_job + get_job_status 폴링)를 호출하고
반환된 클립 목록(제목 / 구간 / 점수 / 파일 경로)을 정리해 사용자에게 전달하세요.
자막이 없으면 로컬 Whisper로 전사하며, 처음에는 느립니다. 비용을 아끼거나 오프라인으로 쓰려면 provider="ollama"를 사용하세요(로컬에 Ollama 설치 필요).
클립이 0개라면 대개 점수 임계값이 너무 높은 것이므로 min_score=0.5로 다시 시도하세요."""

server = _Server(
    name="autoclip",
    instructions=INSTRUCTIONS,
    **({"version": __version__} if "version" in inspect.signature(_Server).parameters else {}),
)

_jobs: Dict[str, Dict[str, Any]] = {}
_jobs_lock = threading.Lock()
_pipeline_lock = threading.Lock()

LEGACY_TOOLS = frozenset({
    "clip_video",
    "start_clip_job",
    "get_job_status",
    "export_clip",
    "publish_clip",
    "get_publish_status",
    "list_publish_profiles",
})
_V2_SPECS = (
    (cancel_job, "cancel_job", "진행 중인 영상 제작 또는 클립 작업을 취소하고 해당 ffmpeg를 중지합니다. 이미 만들어진 영상은 삭제하지 않습니다. 찾을 수 없으면 unknown을 반환합니다."),
    (
        list_styles,
        "list_styles",
        "편집 스타일 id를 나열합니다: editorial(매거진풍), street(스트리트 빠른 컷), news(뉴스), cinema(영화), classic(클래식). start_quick_output의 template 또는 CLI의 --template에 전달합니다.",
    ),
)

register_core_tools(server)
register_publish_tools(server)
register_prompts(server)

_original_list_tools = server.list_tools


async def _list_tools():
    _sync_v2_tools()
    return [_present_tool(tool) for tool in await _original_list_tools()]


server.list_tools = _list_tools  # type: ignore[method-assign]

_original_call_tool = server.call_tool


async def _call_tool(name, arguments, context=None):
    started = time.perf_counter()
    client = mcp_telemetry.client_from_context(context)
    try:
        result = await _original_call_tool(name, arguments, context)
    except Exception:
        mcp_telemetry.record(name, client, started, ok=False, error_code="failed")
        raise
    ok, error_code, job_id, terminal = mcp_telemetry.outcome_from_result(result)
    mcp_telemetry.record(name, client, started, ok=ok, error_code=error_code, job_id=job_id, terminal=terminal)
    return result


server.call_tool = _call_tool  # type: ignore[method-assign]


async def _serve_stdio() -> None:
    """stdout은 MCP 프로토콜 채널이다. 실제 stdout은 MCP 전송 계층에 넘기고, sys.stdout은 stderr로 리다이렉트한다."""
    import io
    import anyio
    from mcp.server.stdio import stdio_server

    real_stdout = anyio.wrap_file(io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", write_through=True))
    real_stdin = anyio.wrap_file(io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8"))
    sys.stdout = sys.stderr

    lowlevel = getattr(server, "_lowlevel_server", None) or getattr(server, "_mcp_server")
    async with stdio_server(stdin=real_stdin, stdout=real_stdout) as (read_stream, write_stream):
        await lowlevel.run(read_stream, write_stream, lowlevel.create_initialization_options())


def main() -> int:
    configure_environment()
    setup_logging(verbose=False)
    import anyio

    anyio.run(_serve_stdio)
    return 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = [
    "Context",
    "INSTRUCTIONS",
    "LEGACY_TOOLS",
    "LLMOverride",
    "RunRequest",
    "_V2_SPECS",
    "_call_tool",
    "_disabled",
    "_env_api_key",
    "_job_update",
    "_jobs",
    "_jobs_lock",
    "_list_tools",
    "_make_override",
    "_make_request",
    "_pipeline_lock",
    "_present_tool",
    "_run_job",
    "_serve_stdio",
    "_sync_v2_tools",
    "_v2_enabled",
    "cancel_job",
    "check_environment",
    "clip_video",
    "export_clip",
    "get_job_status",
    "get_project",
    "get_publish_status",
    "get_quick_output_status",
    "get_version",
    "list_projects",
    "list_providers",
    "list_publish_profiles",
    "list_recordings",
    "list_styles",
    "main",
    "prepare_media_tool",
    "prompt_batch_repurpose_folder",
    "prompt_clip_obs_gaming_highlights",
    "prompt_clip_podcast_to_shorts",
    "prompt_clip_zero_api_key",
    "prompt_clone_viral_style",
    "publish_bilibili",
    "publish_clip",
    "render_from_plan_tool",
    "server",
    "start_clip_job",
    "start_quick_output",
]
