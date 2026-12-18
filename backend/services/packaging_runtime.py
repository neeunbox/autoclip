"""고급 패키징 구성 요소(데스크톱 모드, 필요할 때 설치).

매거진 / 스트리트 템플릿은 Playwright로 HTML 오버레이를 캡처해야 합니다. 팟캐스트 템플릿은 이 버전에 없습니다. 데스크톱 설치 패키지에는 기본적으로 이 런타임이 들어 있지 않습니다
(Python 패키지 약 40 MB, 헤드리스 Chromium이 추가로 약 100 MB). 설치되지 않았을 때는 완성본이 classic(ASS)으로 처리되어
영상 출력이 막히지 않습니다.

설치 위치는 Whisper / 인물 인식과 같은 규칙을 따릅니다:

- 사용자가 쓸 수 있는 디렉터리 `<data_dir>/packaging-runtime`에 설치하며 .app에는 쓰지 않습니다(읽기 전용 문제와 서명 손상을 방지).
- 현재 백엔드의 Python(`sys.executable`)으로 `pip install --target`을 실행합니다.
- 브라우저 바이너리는 해당 디렉터리 아래 `browsers/`에 두고 `PLAYWRIGHT_BROWSERS_PATH`를 설정합니다.
- pip 소스는 `AUTOCLIP_PIP_INDEX`(기본값 `auto`)를 따릅니다: 먼저 공식 PyPI에 연결하고, 무응답 타임아웃이 나면 칭화 미러로 바꿉니다.
  `pypi`는 공식만, `mirror`는 미러만 사용합니다. `PIP_INDEX_URL`이 이미 설정되어 있으면 그 값을 존중하며 자동 전환하지 않습니다.
- 브라우저 다운로드는 `AUTOCLIP_PLAYWRIGHT_DOWNLOAD_SOURCE`(기본값 `auto`)를 따릅니다: 먼저 공식 CDN을 쓰고, 타임아웃이 나면
  npmmirror로 바꿉니다. `PLAYWRIGHT_DOWNLOAD_HOST` 또는 `AUTOCLIP_PLAYWRIGHT_DOWNLOAD_HOST`로 주소를 고정하면
  더 이상 전환하지 않습니다. 시스템에 Chrome 또는 Edge가 이미 있으면 `channel='chrome'/'msedge'`를 사용하며 다운로드하지 않습니다.
  chromium-headless-shell도 받지 않고 다운로드 미러에도 접속하지 않습니다. Windows는 Edge를, 그 외 시스템은 Chrome을 우선합니다.
"""
from __future__ import annotations

import importlib
import logging
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from backend.services.studio.templates.spec import HTML_TEMPLATE_IDS as _HTML_TEMPLATE_IDS

logger = logging.getLogger(__name__)

PACKAGES = ["playwright>=1.49,<2"]
IMPORT_NAME = "playwright"
BROWSER_PACKAGE = "chromium-headless-shell"
# Playwright 문서의 다운로드 루트. npmmirror는 `<host>/<revision>/<browser>` 경로로 같은 빌드를 제공합니다.
CN_DOWNLOAD_HOST = "https://npmmirror.com/mirrors/playwright"
OFFICIAL_PIP_INDEX = "https://pypi.org/simple"
# 데스크톱 빌드 스크립트의 기본 pip 소스. 중국 본토 머신이 pypi.org에 연결하지 못할 때 대체로 사용합니다.
CN_PIP_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"
PIP_INDEX_MODES = ("auto", "pypi", "mirror")
PLAYWRIGHT_DOWNLOAD_MODES = ("auto", "official", "mirror")
# 중국 본토에서 공식 소스로 가는 경로는 블랙홀이 됩니다. pip 자체 재시도는 출력 없이 십수 분을 헛돌 수 있습니다.
# 공식 소스가 무응답이면 곧바로 미러로 바꾸고, 미러 쪽에는 실제 다운로드 시간을 충분히 줍니다.
PIP_OFFICIAL_STALL_SECONDS = 40
PIP_OFFICIAL_TIMEOUT_SECONDS = 90
PIP_MIRROR_STALL_SECONDS = 120
PIP_MIRROR_TIMEOUT_SECONDS = 600
BROWSER_OFFICIAL_STALL_SECONDS = 45
BROWSER_OFFICIAL_TIMEOUT_SECONDS = 180
BROWSER_MIRROR_STALL_SECONDS = 180
BROWSER_MIRROR_TIMEOUT_SECONDS = 600
PIP_SOCKET_TIMEOUT = "15"
PIP_RETRIES = "1"
TIMEOUT_EXIT = 124
HTML_TEMPLATES = frozenset(_HTML_TEMPLATE_IDS)
CLASSIC = "classic"
# 구 레이아웃은 여전히 ASS이므로, 읽을 때 HTML 템플릿으로 오인하지 마세요.
_CLASSIC_ALIASES = frozenset({"", CLASSIC, "interview_zh", "podcast_en", "landscape", "none", "auto"})
_SHELL_PREFIXES = ("chromium_headless_shell-", "chromium-")
_SHELL_BINARIES = {
    "chrome", "chrome.exe", "chromium", "chromium.exe",
    "headless_shell", "headless_shell.exe",
}

_state_lock = threading.Lock()
_state: dict[str, Any] = {
    "status": "unknown",  # not_installed | installing | installed | error
    "progress": 0,
    "message": "",
    "log_tail": "",
}
_runtime_import_error = ""


def _data_dir() -> Path:
    try:
        from backend.core.desktop_config import get_desktop_data_dir
        return Path(get_desktop_data_dir())
    except Exception:
        return Path(os.getenv("AUTOCLIP_DATA_DIR", str(Path.home() / "Library/Application Support/AutoClip")))


def install_root() -> Path:
    """설치 디렉터리. 탐지할 때는 만들지 않아, 읽기 전용 데이터 디렉터리에서 상태 폴링이 쓰기가 되는 일을 방지합니다."""
    return _data_dir() / "packaging-runtime"


def get_install_dir() -> Path:
    path = install_root()
    path.mkdir(parents=True, exist_ok=True)
    return path


def browsers_dir() -> Path:
    return install_root() / "browsers"


def get_browsers_dir() -> Path:
    path = browsers_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _error_path() -> Path:
    return _data_dir() / "packaging-install-error.txt"


def _read_install_error() -> str:
    try:
        return _error_path().read_text(encoding="utf-8").strip()[:500]
    except Exception:
        return ""


def _write_install_error(message: str) -> None:
    try:
        path = _error_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text((message or "설치 실패")[:500], encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.warning("패키징 구성 요소 설치 실패 원인 기록 실패: %s", type(exc).__name__)


def _clear_install_error() -> None:
    try:
        _error_path().unlink(missing_ok=True)
    except Exception:
        pass


def _named_mode(value: str, allowed: tuple[str, ...], aliases: dict[str, str]) -> str | None:
    text = aliases.get(value, value)
    return text if text in allowed else None


def pip_index_mode() -> str:
    raw = (os.getenv("AUTOCLIP_PIP_INDEX") or "auto").strip().lower()
    return _named_mode(raw, PIP_INDEX_MODES, {
        "official": "pypi", "pypi.org": "pypi",
        "cn": "mirror", "china": "mirror", "tuna": "mirror", "tsinghua": "mirror",
    }) or "auto"


def pip_index_plan(explicit: str | None = None) -> list[tuple[str, str]]:
    """[(label, index url)], 시도 순서대로.

    Whisper의 다운로드 계획과 같은 형태: 명시한 모드가 우선; 사용자가 PIP_INDEX_URL을 설정했으면 그것만 사용;
    auto는 공식 인덱스를 먼저, 그다음 칭화 미러.
    """
    if explicit and explicit.strip():
        return [("custom", explicit.strip())]
    mode = pip_index_mode()
    if mode == "pypi":
        return [("pypi", OFFICIAL_PIP_INDEX)]
    if mode == "mirror":
        return [("mirror", CN_PIP_INDEX)]
    custom = (os.getenv("PIP_INDEX_URL") or "").strip()
    if custom:
        return [("custom", custom)]
    return [("pypi", OFFICIAL_PIP_INDEX), ("mirror", CN_PIP_INDEX)]


def playwright_download_mode() -> str:
    raw = (os.getenv("AUTOCLIP_PLAYWRIGHT_DOWNLOAD_SOURCE") or "").strip().lower()
    chosen = _named_mode(raw, PLAYWRIGHT_DOWNLOAD_MODES, {
        "cdn": "official", "playwright": "official",
        "npmmirror": "mirror", "cn": "mirror", "china": "mirror",
    })
    if chosen:
        return chosen
    switch = (os.getenv("AUTOCLIP_PLAYWRIGHT_MIRROR") or "").strip().lower()
    if switch in {"0", "off", "false", "no"}:
        return "official"
    if switch in {"1", "on", "true", "yes", "cn"}:
        return "mirror"
    return "auto"


def browser_download_plan() -> list[tuple[str, str | None]]:
    """[(label, PLAYWRIGHT_DOWNLOAD_HOST)]. 공식 CDN의 host는 None입니다."""
    explicit = (os.getenv("PLAYWRIGHT_DOWNLOAD_HOST") or "").strip()
    override = (os.getenv("AUTOCLIP_PLAYWRIGHT_DOWNLOAD_HOST") or "").strip()
    pinned = explicit or override
    if pinned:
        return [("custom", pinned)]
    mode = playwright_download_mode()
    if mode == "official":
        return [("official", None)]
    if mode == "mirror":
        return [("mirror", CN_DOWNLOAD_HOST)]
    return [("official", None), ("mirror", CN_DOWNLOAD_HOST)]


def download_host() -> str | None:
    """고정된 브라우저 다운로드 루트. auto는 하나씩 시도하므로 여기서는 None을 반환해, 공식 소스를 시도하기도 전에 미러가 설정되는 것을 막습니다."""
    plan = browser_download_plan()
    if len(plan) == 1:
        return plan[0][1]
    return None


def ensure_environment() -> dict[str, Any]:
    """브라우저 캐시와 국내 미러 설정을 데이터 디렉터리로 모읍니다. 프레임 캡처 전에 한 번만 호출하면 됩니다."""
    browsers = get_browsers_dir()
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)
    host = download_host()
    if host:
        os.environ["PLAYWRIGHT_DOWNLOAD_HOST"] = host
    ensure_on_path()
    return {"browsers_path": str(browsers), "download_host": host}


def ensure_on_path() -> None:
    install_dir = str(install_root())
    if install_dir not in sys.path:
        sys.path.insert(0, install_dir)


def bundled_package_present() -> bool:
    """1.5.7부터 데스크톱 설치 패키지에 playwright Python 패키지가 포함됩니다(브라우저는 미포함, W157-F7)."""
    try:
        import importlib.util
        spec = importlib.util.find_spec(IMPORT_NAME)
    except Exception:
        return False
    if spec is None or not spec.origin:
        return False
    try:
        return Path(install_root()) not in Path(spec.origin).resolve().parents
    except Exception:
        return True


def package_present() -> bool:
    return bundled_package_present() or (install_root() / IMPORT_NAME / "__init__.py").is_file()


def _playwright_importable() -> bool:
    global _runtime_import_error
    ensure_on_path()
    try:
        importlib.import_module(IMPORT_NAME)
    except Exception as exc:
        missing = isinstance(exc, ModuleNotFoundError) and exc.name == IMPORT_NAME
        if not missing and not _runtime_import_error:
            logger.warning("패키징 런타임 import 실패: %s", type(exc).__name__)
        _runtime_import_error = "" if missing else (
            "패키징 런타임 의존성을 불러오지 못했습니다. 고급 패키징 구성 요소를 다시 설치한 뒤 AutoClip을 재시작하세요."
        )
        return False
    _runtime_import_error = ""
    return True


def _running_as_root() -> bool:
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid and geteuid() == 0)


def chromium_args() -> list[str]:
    args = ["--disable-dev-shm-usage", "--disable-extensions"]
    # 컨테이너에서 반드시 root로 실행해야 하면 Chromium 샌드박스가 시작을 거부합니다. 일반 데스크톱 사용자는 샌드박스를 유지합니다.
    if _running_as_root():
        args.append("--no-sandbox")
    return args


def _channel_order(platform: str) -> list[str]:
    # Windows 데스크톱에는 Edge가 반드시 있고, macOS / Linux에서는 Chrome이 더 흔합니다.
    if platform == "win32":
        return ["msedge", "chrome"]
    return ["chrome", "msedge"]


def _channel_locations(platform: str, channel: str) -> list[str]:
    if platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        program = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        program_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        if channel == "msedge":
            relative = os.path.join("Microsoft", "Edge", "Application", "msedge.exe")
            return [os.path.join(program_x86, relative), os.path.join(program, relative), os.path.join(local, relative)]
        relative = os.path.join("Google", "Chrome", "Application", "chrome.exe")
        return [os.path.join(local, relative), os.path.join(program, relative), os.path.join(program_x86, relative)]
    if platform == "darwin":
        home = str(Path.home())
        if channel == "chrome":
            name = "Google Chrome.app/Contents/MacOS/Google Chrome"
        else:
            name = "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
        return [str(Path("/Applications") / name), str(Path(home) / "Applications" / name)]
    if channel == "chrome":
        return ["google-chrome-stable", "google-chrome"]
    return ["microsoft-edge-stable", "microsoft-edge"]


def find_system_browser(
    platform: str | None = None,
    exists: Callable[[Path], bool] | None = None,
    which: Callable[[str], str | None] | None = None,
) -> dict[str, str] | None:
    """시스템 Chrome / Edge. 찾으면 chromium-headless-shell을 다운로드할 필요가 없습니다."""
    system = platform or sys.platform
    exists = exists or (lambda path: path.is_file())
    which = which or shutil.which
    for channel in _channel_order(system):
        for location in _channel_locations(system, channel):
            path = Path(location)
            absolute = path.is_absolute() or (system == "win32" and len(location) > 2 and location[1] == ":")
            if absolute:
                if exists(path):
                    return {"channel": channel, "executable": str(path)}
                continue
            found = which(location)
            if found:
                return {"channel": channel, "executable": found}
    return None


def _shell_payload_present(root: Path) -> bool:
    if not root.is_dir():
        return False
    try:
        children = list(root.iterdir())
    except OSError:
        return False
    for child in children:
        if not child.is_dir() or not child.name.startswith(_SHELL_PREFIXES):
            continue
        try:
            for file in child.rglob("*"):
                if file.is_file() and file.name.lower() in _SHELL_BINARIES:
                    return True
        except OSError:
            continue
    return False


def headless_shell_installed() -> bool:
    return _shell_payload_present(browsers_dir())


def browser_plan() -> dict[str, Any]:
    found = find_system_browser()
    if found:
        return {
            "ready": True,
            "mode": "channel",
            "channel": found["channel"],
            "executable": found["executable"],
            "needs_download": False,
        }
    if headless_shell_installed():
        return {
            "ready": True,
            "mode": BROWSER_PACKAGE,
            "channel": None,
            "executable": None,
            "needs_download": False,
        }
    return {
        "ready": False,
        "mode": BROWSER_PACKAGE,
        "channel": None,
        "executable": None,
        "needs_download": True,
    }


def launch_kwargs() -> dict[str, Any]:
    """`playwright.chromium.launch`에 넘기는 인자. 시스템 브라우저가 우선입니다."""
    plan = browser_plan()
    kwargs: dict[str, Any] = {"headless": True, "args": chromium_args()}
    if plan["mode"] == "channel" and plan.get("channel"):
        kwargs["channel"] = plan["channel"]
        # Mac에서는 Chrome이 ~/Applications에 설치되어 있을 수 있음; channel은 기본 위치만 인식하므로 탐지한 경로를 함께 전달.
        if plan.get("executable"):
            kwargs["executable_path"] = plan["executable"]
    return kwargs


def missing_browser() -> bool:
    """playwright는 사용할 수 있지만 이 컴퓨터에 Chrome / Edge가 없음(다운로드한 headless shell도 없음)."""
    try:
        if not package_present() or not _playwright_importable():
            return False
        return not bool(browser_plan()["ready"])
    except Exception:
        return False


NO_BROWSER_WARNING = "Chrome 또는 Edge를 찾지 못해 매거진/스트리트 스타일을 클래식으로 바꿨습니다. Google Chrome을 설치한 뒤 다시 내보내세요."
NO_RUNTIME_WARNING = "고급 꾸밈 구성 요소를 사용할 수 없어 매거진/스트리트 스타일을 클래식으로 바꿨습니다."


def downgrade_warning(reason: str | None) -> str | None:
    """missing_runtime으로 강등될 때 사용자에게 보여 주는 안내(프런트엔드가 중국어 키를 8개 언어로 번역)."""
    if reason != "missing_runtime":
        return None
    return NO_BROWSER_WARNING if missing_browser() else NO_RUNTIME_WARNING


def is_installed() -> bool:
    if not package_present() or not _playwright_importable():
        return False
    return bool(browser_plan()["ready"])


def effective_template(requested: str | None) -> str:
    """구성 요소가 준비되지 않았을 때 classic으로 전환합니다. 탐지가 어떤 이유로든 실패하면 classic으로 되돌리며 예외를 영상 출력으로 전달하지 않습니다."""
    name = (requested or "").strip().lower()
    if name in _CLASSIC_ALIASES or name not in HTML_TEMPLATES:
        return CLASSIC
    try:
        ready = is_installed()
    except Exception:
        logger.exception("패키징 런타임 상태 탐지 실패, classic 사용")
        return CLASSIC
    return name if ready else CLASSIC


def blocks_output() -> bool:
    """고급 패키징은 선택 사항입니다. 구성 요소가 없으면 템플릿만 강등하고 영상 출력은 막지 않습니다."""
    return False


def _set_state(**kwargs: Any) -> None:
    with _state_lock:
        _state.update(kwargs)


def _public_failure(message: str) -> str:
    # 설정 페이지 폴링이 message를 받아 감. 예외 원문에는 로컬 경로가 있는 경우가 많으므로 로그에만 기록.
    return message


def get_status() -> dict[str, Any]:
    with _state_lock:
        status = dict(_state)
    if status["status"] != "installing":
        try:
            ready = is_installed()
        except Exception:
            logger.exception("패키징 런타임 상태 탐지 실패")
            ready = False
            status["status"] = "error"
            status["message"] = _public_failure("패키징 구성 요소 상태를 읽지 못했습니다. 고급 패키징 구성 요소를 다시 설치하세요.")
        if ready:
            status["status"] = "installed"
            status["progress"] = 100
        elif status["status"] == "error":
            pass
        else:
            remembered = _runtime_import_error or _read_install_error()
            if remembered:
                status["status"] = "error"
                status["message"] = remembered
            else:
                status["status"] = "not_installed"
    try:
        plan = browser_plan()
    except Exception:
        logger.exception("패키징 브라우저 탐지 실패")
        plan = {"ready": False, "mode": BROWSER_PACKAGE, "channel": None, "executable": None, "needs_download": True}
    host = None
    try:
        host = download_host()
    except Exception:
        logger.exception("패키징 다운로드 미러 탐지 실패")
    status["platform_supported"] = True
    status["packages"] = list(PACKAGES)
    status["browser_package"] = BROWSER_PACKAGE
    status["install_dir"] = str(install_root())
    status["browsers_path"] = str(browsers_dir())
    status["download_host"] = host
    status["browser"] = {key: plan.get(key) for key in ("mode", "channel", "needs_download", "ready")}
    status["fallback_template"] = CLASSIC
    status["blocks_output"] = blocks_output()
    return status


def _child_env() -> dict[str, str]:
    ensured = ensure_environment()
    env = os.environ.copy()
    root = str(get_install_dir())
    env["PYTHONPATH"] = root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PIP_PROGRESS_BAR"] = "off"
    env["PLAYWRIGHT_BROWSERS_PATH"] = ensured["browsers_path"]
    if ensured["download_host"]:
        env["PLAYWRIGHT_DOWNLOAD_HOST"] = ensured["download_host"]
    return env


def pip_command(index_url: str | None) -> list[str]:
    command = [
        sys.executable, "-m", "pip", "install", "--upgrade", "--disable-pip-version-check",
        # 소켓 타임아웃으로는 블랙홀에 빠진 DNS / TCP를 막을 수 없음. 프로세스 수준의 무응답 타임아웃을 _stream에서 최종적으로 처리.
        "--timeout", PIP_SOCKET_TIMEOUT, "--retries", PIP_RETRIES,
        "--target", str(get_install_dir()), *PACKAGES,
    ]
    if index_url:
        command += ["--index-url", index_url]
    return command


def browser_install_command() -> list[str]:
    return [sys.executable, "-m", "playwright", "install", BROWSER_PACKAGE]


def _bump(min_value: int, max_value: int, message: str) -> None:
    with _state_lock:
        current = int(_state.get("progress") or 0)
        _state["progress"] = max(min_value, min(max_value, current + 2))
        _state["message"] = message


def _attempt_limits(kind: str, label: str) -> tuple[float, float]:
    short = label in {"pypi", "official"}
    if kind == "browser":
        if short:
            return (BROWSER_OFFICIAL_TIMEOUT_SECONDS, BROWSER_OFFICIAL_STALL_SECONDS)
        return (BROWSER_MIRROR_TIMEOUT_SECONDS, BROWSER_MIRROR_STALL_SECONDS)
    if short:
        return (PIP_OFFICIAL_TIMEOUT_SECONDS, PIP_OFFICIAL_STALL_SECONDS)
    return (PIP_MIRROR_TIMEOUT_SECONDS, PIP_MIRROR_STALL_SECONDS)


def _with_download_host(env: dict[str, str], host: str | None) -> dict[str, str]:
    copied = dict(env)
    if host:
        copied["PLAYWRIGHT_DOWNLOAD_HOST"] = host
    else:
        copied.pop("PLAYWRIGHT_DOWNLOAD_HOST", None)
    return copied


def _stop_process(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.kill()
    stdout = getattr(proc, "stdout", None)
    if stdout is not None:
        try:
            stdout.close()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def _stream(
    command: list[str],
    env: dict[str, str],
    progress: tuple[int, int],
    timeout: float | None = None,
    stall_timeout: float | None = None,
) -> int:
    # 타임아웃을 넘기지 않아도 멈춰야 함. 중국 본토 네트워크에서는 출력 없는 pip이 십수 분까지 헛돌 수 있음.
    if timeout is None:
        timeout = PIP_MIRROR_TIMEOUT_SECONDS
    if stall_timeout is None:
        stall_timeout = PIP_MIRROR_STALL_SECONDS
    logger.info("패키징 구성 요소: %s", " ".join(command))
    proc = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1, env=env,
    )
    assert proc.stdout is not None
    lines_out: queue.Queue[str | None] = queue.Queue()

    def _read() -> None:
        try:
            for line in iter(proc.stdout.readline, ""):
                lines_out.put(line)
        except Exception:
            logger.debug("패키징 구성 요소 출력 읽기 중단", exc_info=True)
        finally:
            lines_out.put(None)

    threading.Thread(target=_read, name="packaging-install-output", daemon=True).start()
    started = time.monotonic()
    last_output = started
    lines: list[str] = []
    while True:
        now = time.monotonic()
        waits: list[float] = []
        if timeout is not None:
            waits.append(started + timeout - now)
        if stall_timeout is not None:
            waits.append(last_output + stall_timeout - now)
        wait = min(waits) if waits else None
        if wait is not None and wait <= 0:
            logger.warning("패키징 구성 요소 명령이 무응답 타임아웃으로 종료됨")
            _stop_process(proc)
            return TIMEOUT_EXIT
        try:
            item = lines_out.get(timeout=wait)
        except queue.Empty:
            logger.warning("패키징 구성 요소 명령이 무응답 타임아웃으로 종료됨")
            _stop_process(proc)
            return TIMEOUT_EXIT
        if item is None:
            break
        last_output = time.monotonic()
        line = item.rstrip()
        if not line:
            continue
        lines.append(line)
        lines[:] = lines[-40:]
        low = line.lower()
        if "collecting" in low or "downloading" in low or "download" in low:
            _bump(progress[0], progress[1], line[:180])
        _set_state(log_tail="\n".join(lines[-12:]))
    return proc.wait()


def _run_plan(
    kind: str,
    plan: list[tuple[str, str | None]],
    env: dict[str, str],
    progress: tuple[int, int],
) -> tuple[int, list[str]]:
    code = 1
    failures: list[str] = []
    for index, (label, value) in enumerate(plan):
        hard, stall = _attempt_limits(kind, label)
        if kind == "browser":
            command = browser_install_command()
            attempt_env = _with_download_host(env, value)
        else:
            command = pip_command(value if isinstance(value, str) else None)
            attempt_env = env
        if index and failures:
            logger.warning("패키징 구성 요소 %s가 %s에서 실패(%s), %s로 전환", kind, plan[index - 1][0], failures[-1], label)
            _set_state(message="공식 소스가 응답하지 않아 국내 미러로 전환합니다…")
        code = _stream(command, attempt_env, progress, timeout=hard, stall_timeout=stall)
        if code == 0:
            return 0, failures
        reason = "시간 초과" if code == TIMEOUT_EXIT else f"종료 코드 {code}"
        failures.append(f"{label}: {reason}")
    return code, failures


def _failure_message(kind: str, code: int, failures: list[str]) -> str:
    timed_out = code == TIMEOUT_EXIT
    if len(failures) > 1:
        if kind == "browser":
            return "브라우저 다운로드 실패(공식 소스가 응답하지 않고 국내 미러도 실패)"
        return "설치 실패(공식 PyPI가 응답하지 않고 국내 미러도 실패)"
    if kind == "browser":
        return "브라우저 다운로드 실패(시간 초과)" if timed_out else f"브라우저 다운로드 실패(종료 코드 {code})"
    return "설치 실패(pip 시간 초과)" if timed_out else f"설치 실패(pip 종료 코드 {code})"


def _do_install(index_url: str | None) -> None:
    _set_state(status="installing", progress=5, message="고급 패키징 구성 요소를 준비하는 중…", log_tail="")
    try:
        env = _child_env()
        if not package_present() or not _playwright_importable():
            code, failures = _run_plan("pip", pip_index_plan(index_url), env, (10, 60))
            if code != 0:
                message = _public_failure(_failure_message("pip", code, failures))
                _write_install_error(message)
                _set_state(status="error", message=message)
                logger.error("패키징 구성 요소 pip 설치 실패: %s", "; ".join(failures) or code)
                return
        plan = browser_plan()
        if plan["needs_download"]:
            _set_state(progress=65, message="헤드리스 브라우저를 내려받는 중…")
            code, failures = _run_plan("browser", browser_download_plan(), env, (65, 95))
            if code != 0:
                message = _public_failure(_failure_message("browser", code, failures))
                _write_install_error(message)
                _set_state(status="error", message=message)
                logger.error("chromium-headless-shell 설치 실패: %s", "; ".join(failures) or code)
                return
        if is_installed():
            _clear_install_error()
            _set_state(status="installed", progress=100, message="설치 완료")
            logger.info("고급 패키징 구성 요소 설치 완료, 브라우저 모드 %s", browser_plan()["mode"])
        else:
            message = _public_failure("설치가 끝났지만 패키징 구성 요소를 아직 사용할 수 없습니다")
            _write_install_error(message)
            _set_state(status="error", message=message)
    except Exception as exc:  # noqa: BLE001
        logger.error("고급 패키징 구성 요소 설치 중 예외: %s", exc, exc_info=True)
        message = _public_failure("설치 중 오류가 발생했습니다. 잠시 후 다시 시도하거나 클래식 템플릿으로 계속 영상을 만드세요.")
        _write_install_error(message)
        _set_state(status="error", message=message)


def start_install(index_url: str | None = None) -> dict[str, Any]:
    with _state_lock:
        if _state["status"] == "installing":
            return {"started": False, "message": "설치 중입니다"}
        _state.update(status="installing", progress=0, message="런타임을 확인하는 중…", log_tail="")
    if is_installed():
        _set_state(status="installed", progress=100, message="설치됨")
        return {"started": False, "message": "설치됨"}
    # None은 pip_index_plan에 맡김: auto는 공식 소스를 먼저, 그다음 미러; PIP_INDEX_URL이 있으면 사용자가 지정한 소스만 사용.
    threading.Thread(target=_do_install, args=(index_url,), name="packaging-install", daemon=True).start()
    return {"started": True, "message": "설치 시작됨"}


def install_blocking(index_url: str | None = None) -> dict[str, Any]:
    """속도 측정과 복구 스크립트용 동기 설치. 설정 페이지는 `start_install`을 사용합니다."""
    if is_installed():
        _set_state(status="installed", progress=100, message="설치됨")
        return get_status()
    _do_install(index_url)
    return get_status()


def uninstall() -> dict[str, Any]:
    with _state_lock:
        if _state["status"] == "installing":
            return {"success": False, "message": "설치 중이라 제거할 수 없습니다"}
    root = install_root()
    try:
        shutil.rmtree(root, ignore_errors=True)
        if root.exists():
            return {"success": False, "message": "제거 실패"}
        removed = str(root)
        while removed in sys.path:
            sys.path.remove(removed)
        for name in [module for module in list(sys.modules) if module == IMPORT_NAME or module.startswith(IMPORT_NAME + ".")]:
            sys.modules.pop(name, None)
        _clear_install_error()
        global _runtime_import_error
        _runtime_import_error = ""
        _set_state(status="not_installed", progress=0, message="제거 완료", log_tail="")
        return {"success": True, "message": "고급 패키징 구성 요소를 제거했습니다"}
    except Exception as exc:  # noqa: BLE001
        logger.error("고급 패키징 구성 요소 제거 실패: %s", type(exc).__name__)
        return {"success": False, "message": "제거 실패"}
