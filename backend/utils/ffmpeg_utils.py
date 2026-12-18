"""
FFmpeg 실행 파일 경로 해석 도구

우선순위:
1) 환경 변수 AUTOCLIP_FFMPEG_PATH / AUTOCLIP_FFPROBE_PATH / FFMPEG_PATH / FFPROBE_PATH
2) 설치 패키지 또는 저장소의 resources/ffmpeg (데스크톱 앱이 환경 변수를 넘겨주지 않았을 때)
3) 시스템 PATH의 ffmpeg/ffprobe

용도: 백엔드의 모든 호출 지점에 ffmpeg/ffprobe 경로를 일관되게 제공하여, 데스크톱 설치 패키지에 바이너리를 내장하고 의존성 없이 동작하게 합니다.
앱 밖에서 스크립트를 직접 실행하면 데스크톱 셸이 AUTOCLIP_FFMPEG_PATH를 설정하지 않으므로, 설치 디렉터리의 바이너리를 직접 찾아야 합니다.
"""

import importlib.util
import logging
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)
_reported_missing: set[str] = set()


def _resolve_from_env(var_names: list[str]) -> Optional[str]:
    for var in var_names:
        value = os.getenv(var)
        if value and os.path.exists(value):
            return value
    return None


def tool_filename(base: str, platform_name: str | None = None) -> str:
    system = os.name if platform_name is None else platform_name
    return f"{base}.exe" if system == "nt" else base


def bundled_candidates(base: str, executable: str | None = None, platform_name: str | None = None) -> list[Path]:
    """설치 패키지의 resources/ffmpeg, 그리고 소스 저장소의 같은 위치.

    휴대용 Python은 resources/python/(Windows) 또는 resources/python/bin/(macOS / Linux)에 있고,
    ffmpeg는 그 옆의 resources/ffmpeg/에 있습니다. 데스크톱 셸은 시작할 때 이 경로를 환경 변수에 기록합니다.
    앱 밖에서 속도 측정 스크립트를 돌릴 때는 이 변수가 없습니다.
    """
    filename = tool_filename(base, platform_name)
    exe = Path(executable or sys.executable)
    try:
        exe = exe.resolve()
    except OSError:
        pass
    found: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        key = os.path.normcase(str(path))
        if key in seen:
            return
        seen.add(key)
        found.append(path)

    if base == "node" and executable is None:
        try:
            spec = importlib.util.find_spec("playwright")
        except (ImportError, ValueError, OSError):
            spec = None
        if spec and spec.submodule_search_locations:
            for loc in spec.submodule_search_locations:
                add(Path(loc) / "driver" / filename)

    for parent in exe.parents:
        if parent.name == "python":
            if base == "node":
                add(parent / "Lib" / "site-packages" / "playwright" / "driver" / filename)
                lib_dir = parent / "lib"
                if lib_dir.is_dir():
                    try:
                        for match in sorted(lib_dir.glob(f"python*/site-packages/playwright/driver/{filename}")):
                            add(match)
                    except OSError:
                        pass
            add(parent.parent / "ffmpeg" / filename)
        if parent.name.lower() == "resources":
            add(parent / "ffmpeg" / filename)
            break
    here = Path(__file__).resolve()
    if len(here.parents) >= 3:
        add(here.parents[2] / "resources" / "ffmpeg" / filename)
    return found


def missing_ffmpeg_message(name: str = "ffmpeg") -> str:
    env = f"AUTOCLIP_{name.upper()}_PATH / {name.upper()}_PATH"
    return (
        f"{name}을(를) 찾을 수 없습니다. 탐색 순서: 환경 변수 {env}, "
        "설치 디렉터리 또는 저장소의 resources/ffmpeg, 그다음 시스템 PATH입니다. "
        f"이 위치 어디에도 사용 가능한 {name}이(가) 없습니다. "
        "ffmpeg(ffprobe 포함)를 설치하거나 AUTOCLIP_FFMPEG_PATH와 AUTOCLIP_FFPROBE_PATH를 설정해 주세요."
    )


def _report_missing(name: str) -> None:
    if name in _reported_missing:
        return
    _reported_missing.add(name)
    message = missing_ffmpeg_message(name)
    logger.warning("%s", message)
    print(message, file=sys.stderr, flush=True)


def _locate(base: str, env_names: list[str]) -> Optional[str]:
    env_path = _resolve_from_env(env_names)
    if env_path:
        return env_path
    for candidate in bundled_candidates(base):
        if candidate.is_file():
            return str(candidate)
    which = shutil.which(base)
    if which:
        return which
    return None


def get_ffmpeg_path() -> str:
    """ffmpeg 실행 파일 경로(또는 명령 이름)를 반환합니다."""
    found = _locate("ffmpeg", ["AUTOCLIP_FFMPEG_PATH", "FFMPEG_PATH"])
    if found:
        return found
    _report_missing("ffmpeg")
    return "ffmpeg"


def get_ffprobe_path() -> str:
    """ffprobe 실행 파일 경로(또는 명령 이름)를 반환합니다."""
    found = _locate("ffprobe", ["AUTOCLIP_FFPROBE_PATH", "FFPROBE_PATH"])
    if found:
        return found
    _report_missing("ffprobe")
    return "ffprobe"




JS_RUNTIMES = ("deno", "node", "bun", "quickjs")
_JS_RUNTIME_BINARIES = {
    "deno": ("deno",),
    "node": ("node",),
    "bun": ("bun",),
    "quickjs": ("qjs", "quickjs"),
}


def ytdlp_js_runtimes() -> dict:
    """YouTube는 이제 영상 스트림을 얻으려면 먼저 JS 검증(yt-dlp-ejs)을 풀어야 합니다.

    yt-dlp는 기본적으로 deno만 활성화하는데 사용자 PC에는 대개 없고, node / bun / quickjs가 설치돼 있어도 사용 불가로 취급되어
    "The page needs to be reloaded"가 보고됩니다. 데스크톱 설치 패키지에는 playwright/driver/node[.exe]가 들어 있어 이를 우선
    yt-dlp에 넘기고(사용자 PC에 Node/Deno가 설치돼 있을 필요도 없고 오래된 PATH의 node 버전에 영향받지도 않음), 그다음 PATH에서 쓸 수 있는 런타임을 합칩니다.
    """
    found: dict[str, dict[str, str]] = {}
    for name in JS_RUNTIMES:
        path = None
        if name == "node":
            path = next((str(candidate) for candidate in bundled_candidates("node") if candidate.is_file()), None)
        if not path:
            for cmd in _JS_RUNTIME_BINARIES[name]:
                hit = shutil.which(cmd)
                if hit:
                    path = hit
                    break
        if path:
            found[name] = {"path": path}
    return {"js_runtimes": found} if found else {}


def ytdlp_ffmpeg_options() -> dict:
    """yt-dlp용 외부 도구 옵션: ffmpeg 위치와 사용 가능한 JS 런타임.

    yt-dlp는 PATH에서만 ffmpeg를 찾고 AUTOCLIP_FFMPEG_PATH는 읽지 않습니다. 데스크톱 설치 패키지의 ffmpeg는 PATH에 없어서
    Windows에서 bestvideo+bestaudio 병합과 자막 형식 변환이 모두 실패하고, 가져오기가 멈추거나 mp4를 찾지 못합니다.
    실제 파일로 해석된 경우에만 넘기고, 아니면 yt-dlp가 직접 찾도록 맡깁니다.
    """
    options = ytdlp_js_runtimes()
    path = get_ffmpeg_path()
    if os.path.isabs(path) and os.path.exists(path):
        options["ffmpeg_location"] = path
    return options
