"""온디맨드 구성 요소의 pip 설치: Whisper 런타임과 인물 인식 구성 요소가 함께 사용합니다.

- 소스: packaging_runtime.pip_index_plan을 따릅니다. 명시한 인자 > AUTOCLIP_PIP_INDEX > PIP_INDEX_URL >
  auto(공식 PyPI를 먼저, 그다음 칭화 미러).
- 빠른 미러 전환: 예비 미러가 남아 있으면 공식 소스에 먼저 4초짜리 가벼운 접속 확인을 하고, 안 되면 즉시 칭화 미러로 전환합니다. 연결된 뒤에
  다운로드가 멈추더라도 공식 소스의 무응답 한도를 40초로 줄이며, pip의 `WARNING: Retrying`은 무응답 타이머를 갱신하지 않습니다.
- 시간: 공식 소스는 최대 15분(뒤에 미러가 있을 때), 미러 / 유일한 소스는 최대 30분(무응답 180초면 중지).
- wheel만 설치합니다. 출력에 컴파일이 필요하다는 징후가 나오면 즉시 중지하고, 사용 가능한 wheel이 없으면 따로 보고합니다.
- 진행률: pip의 Collecting / Downloading (크기) / Installing 줄을 해석해 백분율과 한 줄짜리 단계 설명을 제공합니다.
"""
from __future__ import annotations

import logging
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Callable, Optional

logger = logging.getLogger(__name__)

PIP_FLAGS = [
    "--only-binary=:all:",
    "--disable-pip-version-check",
    # 단일 소켓의 타임아웃과 재시도; 명령 전체의 총 시간과 무응답 타임아웃은 stream()에서 최종적으로 처리.
    "--timeout", "30",
    "--retries", "3",
]
PIP_OFFICIAL_TIMEOUT_SECONDS = 15 * 60
PIP_MIRROR_TIMEOUT_SECONDS = 30 * 60
PIP_OFFICIAL_STALL_SECONDS = 40
PIP_STALL_SECONDS = 180
PIP_PROBE_TIMEOUT_SECONDS = 4.0
TIMEOUT_EXIT = 124
SOURCE_BUILD_EXIT = 125
NO_WHEEL_EXIT = 126
NETWORK_EXIT = 127
SOURCE_BUILD_MARKERS = (
    "building wheel for",
    "getting requirements to build wheel",
    "preparing metadata (pyproject.toml)",
    "installing build dependencies",
    "running setup.py",
)
# pip could not reach the index (W157-F2). A later "No matching distribution" after one of these
# means "nothing could be fetched", not "no wheel exists".
NETWORK_MARKERS = (
    "could not fetch url",
    "failed to establish a new connection",
    "newconnectionerror",
    "connecttimeouterror",
    "readtimeouterror",
    "connection refused",
    "connectionrefusederror",
    "connection reset",
    "connectionreseterror",
    "connection aborted",
    "connection broken",
    "remotedisconnected",
    "max retries exceeded",
    "timed out",
    "proxyerror",
    "cannot connect to proxy",
    "sslerror",
    "ssl: certificate_verify_failed",
    "temporary failure in name resolution",
    "name or service not known",
    "nodename nor servname provided",
    "getaddrinfo failed",
    "network is unreachable",
    "no route to host",
)
# --only-binary rejected every candidate: genuinely no wheel for this platform.
ONLY_BINARY_MARKERS = (
    "only-binary",
    "no matching distribution found",
    "could not find a version that satisfies",
)
NO_WHEEL_MARKERS = ONLY_BINARY_MARKERS
NETWORK_MESSAGE = "설치 실패: pip 인덱스에 연결할 수 없습니다. 네트워크나 프록시를 확인한 뒤 다시 시도하거나, 환경 변수 PIP_INDEX_URL에 사용 가능한 인덱스를 지정하세요."
SOURCE_NAMES = {"pypi": "공식 PyPI", "mirror": "칭화 미러", "custom": "지정한 pip 소스"}

Plan = list[tuple[str, Optional[str]]]
Progress = Callable[[int, str], None]


def index_plan(index_url: Optional[str] = None) -> Plan:
    from backend.services.packaging_runtime import pip_index_plan
    return list(pip_index_plan(index_url))


def command(packages: list[str], target: str, index_url: Optional[str]) -> list[str]:
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", *PIP_FLAGS, "--target", target, *packages]
    if index_url:
        cmd += ["--index-url", index_url]
    return cmd


def budget(label: str, plan_size: int) -> float:
    return PIP_OFFICIAL_TIMEOUT_SECONDS if label == "pypi" and plan_size > 1 else PIP_MIRROR_TIMEOUT_SECONDS


def stall_budget(label: str, plan_size: int) -> float:
    return PIP_OFFICIAL_STALL_SECONDS if label == "pypi" and plan_size > 1 else PIP_STALL_SECONDS


def _index_url_from_cmd(cmd: list[str]) -> Optional[str]:
    for idx, arg in enumerate(cmd):
        if arg == "--index-url" and idx + 1 < len(cmd):
            return cmd[idx + 1]
        if arg.startswith("--index-url="):
            return arg.split("=", 1)[1]
    return None


def probe_index(url: str, timeout: float = PIP_PROBE_TIMEOUT_SECONDS) -> bool:
    """Fast reachability check for a fallback-eligible pip index (respects proxy env vars)."""
    text = (url or "").strip()
    if not text.startswith(("http://", "https://")):
        return True
    req = urllib.request.Request(text, method="HEAD", headers={"User-Agent": "AutoClip-pip-probe"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            return 200 <= status < 500
    except urllib.error.HTTPError as err:
        # 401/403/405 mean the host is reachable; let pip itself handle auth or GET.
        return 400 <= err.code < 500
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


_COLLECT = re.compile(r"^collecting\s+(\S+)", re.I)
_DOWNLOAD = re.compile(r"^downloading\s+(\S+)(?:\s+\(([\d.]+)\s*([kMG]?B)\))?", re.I)
_UNITS = {"b": 1 / 1024 / 1024, "kb": 1 / 1024, "mb": 1.0, "gb": 1024.0}


class PipProgress:
    """pip 출력 → (백분율, 단계 설명).

    5–10 준비; 10–30 의존성 해석(Collecting마다 조금씩 진행); 30–85 다운로드(다운로드한 패키지 수 /
    발견한 패키지 수 기준, 크기는 설명에 기재); 85–95 설치; 98 완료. 증가만 하고 감소하지 않음.
    """

    def __init__(self, source: str = "", start: int = 5) -> None:
        self.source = SOURCE_NAMES.get(source, source)
        self.percent = start
        self.collected = 0
        self.downloaded = 0
        self.megabytes = 0.0

    def _where(self) -> str:
        return f"{self.source}에서 " if self.source else ""

    def _paren(self) -> str:
        return f"({self.source})" if self.source else ""

    def feed(self, line: str) -> Optional[tuple[int, str]]:
        text = line.strip()
        low = text.lower()
        message = None
        percent = self.percent
        match = _DOWNLOAD.match(text)
        if _COLLECT.match(text):
            self.collected += 1
            percent = max(percent, min(30, 10 + 2 * self.collected))
            message = f"{self._where()}의존성을 분석하는 중({self.collected}개 패키지)…"
        elif match:
            self.downloaded += 1
            size = ""
            if match.group(2):
                mb = float(match.group(2)) * _UNITS.get(match.group(3).lower(), 1.0)
                self.megabytes += mb
                size = f"（{mb:.1f} MB）" if mb >= 0.1 else ""
            total = max(self.collected, self.downloaded, 1)
            percent = max(percent, 30 + int(55 * min(1.0, self.downloaded / total)))
            name = match.group(1).rsplit("/", 1)[-1].split("-", 1)[0]
            message = f"{self._where()}{name}{size} 내려받는 중… 패키지 {self.downloaded}/{total}개 다운로드 완료, 총 {self.megabytes:.1f} MB"
        elif low.startswith("installing collected packages"):
            percent = max(percent, 88)
            message = f"의존성을 설치하는 중{self._paren()}…"
        elif low.startswith("successfully installed"):
            percent = max(percent, 98)
            message = f"설치를 마무리하는 중{self._paren()}…"
        if message is None:
            return None
        self.percent = min(98, percent)
        return self.percent, message


_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_PROCESS_GROUP = 0x00000200


def spawn_kwargs(env: Optional[dict] = None) -> dict:
    """How pip is started. Same isolation as ffmpeg / the QA worker on Windows.

    - stdin=DEVNULL: pip never reads the backend's stdin (the desktop shell's handle).
    - one merged stdout pipe, drained by a single reader thread: no two-pipe deadlock.
    - Windows: CREATE_NO_WINDOW (no console window in the desktop session) and
      CREATE_NEW_PROCESS_GROUP (console Ctrl events aimed at pip never reach the backend,
      and the backend's never reach pip). POSIX: its own session for the same reason.
    """
    import os
    kwargs: dict = dict(
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1, close_fds=True,
        env=env or {**os.environ, "PYTHONIOENCODING": "utf-8", "PIP_PROGRESS_BAR": "off"},
    )
    if os.name == "nt":
        kwargs["creationflags"] = (int(getattr(subprocess, "CREATE_NO_WINDOW", _CREATE_NO_WINDOW))
                                   | int(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", _CREATE_NEW_PROCESS_GROUP)))
    from backend.services import child_guard
    kwargs.update(child_guard.popen_kwargs())  # POSIX: own session (+ Linux pdeathsig)
    return kwargs


CANCEL_EXIT = 130
_cancelled: set[str] = set()
_cancel_lock = threading.Lock()


def cancel(owner: str) -> int:
    """Stop `owner`'s running pip (install cancelled). Returns how many processes were killed."""
    from backend.services import child_guard
    with _cancel_lock:
        _cancelled.add(owner)
    return child_guard.kill(owner)


def _take_cancel(owner: str) -> bool:
    with _cancel_lock:
        if owner in _cancelled:
            _cancelled.discard(owner)
            return True
        return False


def _stop(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=5)
    except Exception:
        pass
    # Do not close proc.stdout here: the reader thread may hold its lock; killing pip closes
    # the write end, so the reader sees EOF and exits on its own.


def stream(cmd: list[str], timeout: float, stall_timeout: float,
           on_line: Optional[Callable[[str, list[str]], None]] = None, env: Optional[dict] = None,
           owner: str = "pip") -> tuple[int, list[str]]:
    """pip을 한 번 실행합니다. (종료 코드, 마지막 몇 줄)을 반환합니다. 타임아웃 124, 컴파일 시작 125, 사용 가능한 wheel 없음 126, 취소 130."""
    from backend.services import child_guard
    logger.info("pip: %s", " ".join(cmd))
    _take_cancel(owner)  # a cancel only applies to the run that was live at the time
    if stall_timeout <= PIP_OFFICIAL_STALL_SECONDS:
        index_url = _index_url_from_cmd(cmd)
        if index_url and not probe_index(index_url):
            if _take_cancel(owner):
                return CANCEL_EXIT, []
            logger.warning("pip 소스 빠른 탐지 불통, 이번 시도 건너뜀: %s", index_url)
            return NETWORK_EXIT, [f"Could not fetch URL {index_url}: preflight probe failed"]
    proc = child_guard.track(subprocess.Popen(cmd, **spawn_kwargs(env)), owner)
    try:
        code, lines = _pump(proc, timeout, stall_timeout, on_line)
    finally:
        if proc.poll() is None:
            _stop(proc)
        child_guard.untrack(proc)
    if _take_cancel(owner):
        return CANCEL_EXIT, lines
    return code, lines


def _pump(proc: subprocess.Popen, timeout: float, stall_timeout: float,
          on_line: Optional[Callable[[str, list[str]], None]]) -> tuple[int, list[str]]:
    assert proc.stdout is not None
    out: "queue.Queue[Optional[str]]" = queue.Queue()

    def _read() -> None:
        try:
            for line in iter(proc.stdout.readline, ""):
                out.put(line)
        except Exception:
            pass
        finally:
            out.put(None)

    threading.Thread(target=_read, name="pip-output", daemon=True).start()
    started = last = time.monotonic()
    lines: list[str] = []
    no_wheel = False
    network = False
    while True:
        now = time.monotonic()
        wait = min(started + timeout - now, last + stall_timeout - now)
        if wait <= 0:
            _stop(proc)
            return TIMEOUT_EXIT, lines
        try:
            item = out.get(timeout=wait)
        except queue.Empty:
            _stop(proc)
            return TIMEOUT_EXIT, lines
        if item is None:
            break
        line = item.rstrip()
        if not line:
            continue
        lines.append(line)
        lines[:] = lines[-40:]
        low = line.lower()
        # pip's retry warnings are not forward progress; resetting `last` on them lets a
        # blackholed official index burn several minutes before stall_timeout triggers fallback.
        if not low.startswith("warning: retrying"):
            last = time.monotonic()
        if any(marker in low for marker in SOURCE_BUILD_MARKERS):
            logger.warning("pip이 소스에서 컴파일하려 하여 중지함: %s", line[:200])
            _stop(proc)
            return SOURCE_BUILD_EXIT, lines
        if any(marker in low for marker in NETWORK_MARKERS):
            network = True
        elif any(marker in low for marker in NO_WHEEL_MARKERS):
            no_wheel = True
        if on_line:
            on_line(line, lines)
    code = proc.wait()
    if code != 0:
        return classify(code, lines, network=network, no_wheel=no_wheel), lines
    return code, lines


def classify(code: int, lines: list[str], *, network: Optional[bool] = None,
             no_wheel: Optional[bool] = None) -> int:
    """Exit code -> NETWORK_EXIT / NO_WHEEL_EXIT / code. Network errors win over "no matching
    distribution": when nothing could be fetched pip reports that too."""
    if code == 0:
        return 0
    lows = [line.lower() for line in lines]
    if network is None:
        network = any(m in low for low in lows for m in NETWORK_MARKERS)
    if no_wheel is None:
        no_wheel = any(m in low for low in lows for m in NO_WHEEL_MARKERS)
    if network:
        return NETWORK_EXIT
    if no_wheel:
        return NO_WHEEL_EXIT
    return code


def reason(code: int) -> str:
    return {TIMEOUT_EXIT: "시간 초과", SOURCE_BUILD_EXIT: "소스 빌드 필요", NO_WHEEL_EXIT: "사용 가능한 wheel 없음",
            CANCEL_EXIT: "취소됨", NETWORK_EXIT: "네트워크 연결 불가"}.get(code, f"종료 코드 {code}")


def run_plan(plan: Plan, command_for: Callable[[Optional[str]], list[str]],
             run: Callable[[list[str], float, float, str], int],
             on_switch: Optional[Callable[[str, str, str], None]] = None, what: str = "구성 요소") -> tuple[int, list[str]]:
    """plan에 따라 소스를 하나씩 시도하고 (마지막 종료 코드, ["pypi: 시간 초과", ...])를 반환합니다.

    `run(cmd, timeout, stall, label)`은 한 번 실행하고 종료 코드를 반환합니다. 공식 소스가 「사용 가능한 wheel 없음」을 보고해도 미러를 시도하며,
    미러에도 없으면 중지합니다.
    """
    failures: list[str] = []
    code = 1
    for i, (label, url) in enumerate(plan):
        if i:
            logger.warning("%s를 %s에서 설치 실패(%s), %s로 전환", what, plan[i - 1][0], failures[-1], label)
            if on_switch:
                on_switch(plan[i - 1][0], label, failures[-1])
        code = run(command_for(url), budget(label, len(plan)), stall_budget(label, len(plan)), label)
        if code == 0:
            return 0, failures
        failures.append(f"{label}: {reason(code)}")
        if code == CANCEL_EXIT or (code == NO_WHEEL_EXIT and label != "pypi"):
            break
    return code, failures


def error_code(code: int, failures: list[str]) -> str:
    """Stable code for the UI (translated there): pip_network | pip_no_wheel | pip_source_build |
    pip_timeout | pip_cancelled | pip_failed."""
    if code == CANCEL_EXIT:
        return "pip_cancelled"
    if code == NETWORK_EXIT or (code == TIMEOUT_EXIT and any(f.endswith("네트워크 연결 불가") for f in failures)):
        return "pip_network"
    if code == NO_WHEEL_EXIT:
        return "pip_no_wheel"
    if code == SOURCE_BUILD_EXIT:
        return "pip_source_build"
    if code == TIMEOUT_EXIT:
        return "pip_timeout"
    return "pip_failed"


def failure_message(code: int, failures: list[str], what: str) -> str:
    if code == CANCEL_EXIT:
        return "설치를 취소했습니다"
    if error_code(code, failures) == "pip_network":
        return NETWORK_MESSAGE
    if code == NO_WHEEL_EXIT:
        return f"설치 실패: 현재 시스템에서 사용할 수 있는 {what} 사전 빌드 패키지가 없습니다. AutoClip을 최신 버전으로 업데이트하세요."
    if code == SOURCE_BUILD_EXIT:
        return "설치 실패: 미리 빌드된 패키지를 받지 못해 소스 빌드를 중단했습니다. 네트워크를 확인한 뒤 다시 시도하세요."
    if len(failures) > 1:
        return "설치 실패: 공식 PyPI와 국내 미러 모두 설치하지 못했습니다. 네트워크를 확인한 뒤 다시 시도하세요."
    if code == TIMEOUT_EXIT:
        return "설치 실패: 다운로드 시간이 초과되었습니다. 네트워크를 확인한 뒤 다시 시도하세요."
    return f"설치 실패(pip 종료 코드 {code})"
