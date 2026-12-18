#!/usr/bin/env python3
"""
autoclip — 명령줄 영상 제작(Facade, 핵심 하위 명령은 역할별로 cli_parts/에 분리).

    autoclip run video.mp4                         # 데스크톱 앱에 설정된 모델 사용
    autoclip run video.mp4 --provider ollama       # 로컬 Ollama(기본값 qwen2.5:7b, key 불필요)
    autoclip run video.mp4 --provider lmstudio --model qwen2.5-7b-instruct
    AUTOCLIP_API_KEY=sk-... autoclip run video.mp4 --provider openai --base-url https://api.deepseek.com/v1 --model deepseek-chat
    autoclip run video.mp4 --srt video.srt --min-score 0.6 --json
    autoclip list / show <project_id> / providers / doctor
    autoclip publish <project_id> --clip 2 --platform tiktok --platform youtube   # Upload-Post를 통해 해외 플랫폼에 게시
    autoclip mcp install opencode                  # AutoClip을 opencode의 MCP 설정에 기록(기본값은 전역)

결과물은 데스크톱 앱과 같은 데이터 디렉터리를 공유한다(mac: ~/Library/Application Support/AutoClip).
실행이 끝나면 데스크톱 앱 홈 화면에서 바로 볼 수 있다. --data-dir 또는 AUTOCLIP_DATA_DIR로 디렉터리를 바꿀 수 있다.

패키지를 설치하지 않아도 사용할 수 있다: `python -m backend.cli ...`. `pip install -e .` 이후에는 `autoclip` 명령을 쓸 수 있다.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

from backend import __version__

if __name__ == "__main__" and "backend.cli" not in sys.modules:
    sys.modules["backend.cli"] = sys.modules[__name__]
    if "backend" in sys.modules:
        setattr(sys.modules["backend"], "cli", sys.modules[__name__])

from backend.cli_parts.parser import _add_llm_args, build_parser
from backend.cli_parts.publish_commands import (
    _cli_bilibili_qr_login,
    _print_opencode_next_steps,
    _print_publish_status,
    _split_cli_platforms,
    cmd_export,
    cmd_mcp,
    cmd_mcp_install,
    cmd_publish,
)
from backend.cli_parts.run_commands import (
    _cmd_run_body,
    cmd_doctor,
    cmd_ingest,
    cmd_list,
    cmd_outputs,
    cmd_produce,
    cmd_providers,
    cmd_render,
    cmd_run,
    cmd_show,
)
from backend.services.local_runner import (
    PROVIDER_CHOICES,
    LLMOverride,
    RunRequest,
    configure_environment,
    setup_logging,
)

STAGE_NAMES = {
    "INGEST": "준비",
    "SUBTITLE": "자막",
    "ANALYZE": "분석",
    "HIGHLIGHT": "구간 선택",
    "EXPORT": "내보내기",
    "DONE": "완료",
}
_TTY = sys.stderr.isatty()


def _c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if _TTY else s


def _dim(s: str) -> str:
    return _c("2", s)


def _bold(s: str) -> str:
    return _c("1", s)


def _err(msg: str) -> None:
    print(_c("31", "error: ") + msg, file=sys.stderr)


def _llm_override(args: argparse.Namespace) -> LLMOverride:
    supplied = getattr(args, "api_key", None)
    if supplied:
        print("경고: --api-key는 더 이상 사용되지 않습니다. 환경 변수 AUTOCLIP_API_KEY를 사용하세요.", file=sys.stderr)
    return LLMOverride(
        provider=getattr(args, "provider", None),
        model=getattr(args, "model", None),
        base_url=getattr(args, "base_url", None),
        api_key=supplied or os.getenv("AUTOCLIP_API_KEY"),
    )


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_environment(Path(args.data_dir) if args.data_dir else None)
    setup_logging(verbose=args.verbose)
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        print(file=sys.stderr)
        _err("중단됨")
        return 130


if __name__ == "__main__":
    sys.exit(main())


__all__ = [
    "LLMOverride",
    "PROVIDER_CHOICES",
    "RunRequest",
    "STAGE_NAMES",
    "_TTY",
    "__version__",
    "_add_llm_args",
    "_bold",
    "_c",
    "_cli_bilibili_qr_login",
    "_cmd_run_body",
    "_dim",
    "_err",
    "_llm_override",
    "_print_opencode_next_steps",
    "_print_publish_status",
    "_split_cli_platforms",
    "build_parser",
    "cmd_doctor",
    "cmd_export",
    "cmd_ingest",
    "cmd_list",
    "cmd_mcp",
    "cmd_mcp_install",
    "cmd_outputs",
    "cmd_produce",
    "cmd_providers",
    "cmd_publish",
    "cmd_render",
    "cmd_run",
    "cmd_show",
    "configure_environment",
    "main",
    "setup_logging",
]
