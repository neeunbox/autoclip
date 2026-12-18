"""
Whisper 런타임 관리(데스크톱 모드, 필요할 때 설치)

데스크톱 설치 패키지에는 기본적으로 Whisper가 포함되지 않습니다(런타임 + 모델은 용량이 커서 모든 사용자가 가질 필요가 없음). 사용자는 설정 화면에서
설치할지, 어떤 모델을 내려받을지 직접 정할 수 있습니다. 백엔드는 faster-whisper(CTranslate2, PyTorch에
의존하지 않음, 런타임 약 200-400MB, 공식 whisper보다 몇 배 빠르고 크로스 플랫폼)를 씁니다.

설계 요점:
- 「사용자가 쓸 수 있는 폴더」`<data_dir>/whisper-runtime`에 설치하며, .app 패키지 안에는 설치하지 않습니다
  (/Applications는 보통 읽기 전용이고, 쓰면 코드 서명이 깨집니다).
- 「현재 백엔드를 실행 중인 포터블 Python」(sys.executable)의 pip로 설치해 인터프리터를 일치시킵니다.
- 모델 캐시는 `<data_dir>/whisper-models`에 둡니다(HF_HOME으로 통일).
- faster_whisper / huggingface_hub의 모든 import는 함수 안으로 미뤄, 빌드 시점의
  의존성 스캔이 이들을 누락된 의존성으로 보고 패키징에 실패하는 일을 막습니다.
"""

import os
import sys
import shutil
import logging
import threading
import subprocess
import queue
import time
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# 설치할 런타임 패키지(faster-whisper는 ctranslate2, onnxruntime, av, huggingface_hub 등을 함께 설치하며
# PyTorch는 포함하지 않음)
# PyAV 19 removed av.open(metadata_errors=...), still used by faster-whisper.
#
# 사전 빌드된 wheel만 설치합니다(--only-binary=:all:). 버전을 제한하지 않으면 미러나 공식 소스에서 어떤 패키지의 페이지를 못 가져오거나
# 다운로드가 끊길 때 pip가 아주 오래된 버전으로 거슬러 올라가는데, 그 버전들은 cp313에 소스 패키지뿐이라 그 자리에서 컴파일을 시작합니다.
# av(FFmpeg 개발 라이브러리 필요)와 tokenizers(Rust 필요)를 빌드하다가 Windows에서 한 시간 넘게 헛돈 뒤 종료 코드 1로 끝납니다
# (1.5.7 Windows 검수). Windows에서는 네이티브 코드가 있는 패키지를 cp313 win_amd64 wheel이 확인된
# 버전에 고정하고, 다른 플랫폼은 상한만 두어 --only-binary가 이 PC에서 쓸 수 있는 최신 wheel을 고르게 합니다(오래된 macOS는
# 더 오래됐지만 wheel이 있는 av / onnxruntime을 고르게 됨).
WHISPER_PACKAGES = [
    "faster-whisper==1.2.1",
    "av>=11,<19",
    'av==18.1.0; sys_platform == "win32"',
    'ctranslate2==4.8.2; sys_platform == "win32"',
    'onnxruntime==1.31.0; sys_platform == "win32"',
    'tokenizers==0.23.3; sys_platform == "win32"',
]
# pip 인자, 소스 순서, 소요 시간, 무응답 타임아웃은 모두 pip_install에 있으며 인물 인식 구성 요소와 함께 씁니다.
from backend.services import pip_install  # noqa: E402
from backend.services.pip_install import (  # noqa: E402,F401
    PIP_FLAGS as WHISPER_PIP_FLAGS, PIP_MIRROR_TIMEOUT_SECONDS, PIP_OFFICIAL_TIMEOUT_SECONDS,
    PIP_STALL_SECONDS, NO_WHEEL_EXIT, SOURCE_BUILD_EXIT, TIMEOUT_EXIT,
)
# 런타임 핵심 모듈(설치 여부 탐지용)
WHISPER_IMPORT_NAME = "faster_whisper"
_runtime_import_error = ""
_probe_cache_lock = threading.Lock()
_probe_cache: tuple[str, tuple[bool, float], bool, str] | None = None
_PROBE_TIMEOUT_SECONDS = 15.0


def _data_dir() -> Path:
    try:
        from backend.core.desktop_config import get_desktop_data_dir
        return Path(get_desktop_data_dir())
    except Exception:
        return Path(os.getenv("AUTOCLIP_DATA_DIR", str(Path.home() / "Library/Application Support/AutoClip")))


def get_install_dir() -> Path:
    d = _data_dir() / "whisper-runtime"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_models_dir() -> Path:
    d = _data_dir() / "whisper-models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _install_error_path() -> Path:
    return _data_dir() / "whisper-install-error.txt"


def _read_install_error() -> str:
    """지난 설치 실패에 대한 한 줄 설명입니다. 프로세스를 재시작하면 메모리 상태가 사라지므로, 설정 화면에서 「설치 재시도」를 계속 표시할 수 있어야 합니다."""
    try:
        return _install_error_path().read_text(encoding="utf-8").strip()[:500]
    except Exception:
        return ""


def _write_install_error(message: str) -> None:
    try:
        path = _install_error_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text((message or "설치 실패")[:500], encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Whisper 설치 실패 원인을 기록하지 못했습니다: {e}")


def _clear_install_error() -> None:
    try:
        _install_error_path().unlink(missing_ok=True)
    except Exception:
        pass


def ensure_on_path() -> None:
    """런타임 폴더를 sys.path에 추가하고 모델 캐시 폴더를 HF_HOME으로 통일합니다."""
    install_dir = str(get_install_dir())
    if install_dir not in sys.path:
        # 인물 인식 폴더(framing-runtime)를 앞에 둬야 합니다. 양쪽에 numpy가 하나씩 있어 섞어 쓰면 cv2 import가 실패합니다(PYTHON-FASTAPI-40).
        framing_dir = str(_data_dir() / "framing-runtime")
        index = sys.path.index(framing_dir) + 1 if framing_dir in sys.path else 0
        sys.path.insert(index, install_dir)
    # 모델은 데이터 폴더에 모아 캐시하여 관리/제거를 쉽게 함
    os.environ.setdefault("HF_HOME", str(get_models_dir()))
    # 데스크톱에서는 stdout이 콘솔이 아닌 경우가 많음. tqdm이 \r 진행 표시줄을 쓰면 OSError / BrokenPipe가 발생함
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    os.environ.setdefault("TQDM_DISABLE", "1")
    # faster-whisper는 오디오 디코딩에 ffmpeg가 필요함: 내장 ffmpeg가 있는 폴더를 PATH에 추가
    ffmpeg_path = os.getenv("AUTOCLIP_FFMPEG_PATH")
    if ffmpeg_path:
        ffmpeg_dir = str(Path(ffmpeg_path).parent)
        if ffmpeg_dir not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")


def invalidate_probe_cache() -> None:
    global _probe_cache
    with _probe_cache_lock:
        _probe_cache = None


def _install_dir_signature(install_dir: Path) -> tuple[bool, float]:
    pkg_dir = install_dir / WHISPER_IMPORT_NAME
    try:
        st = pkg_dir.stat()
        return True, float(st.st_mtime)
    except OSError:
        return False, 0.0


def _probe_runtime_import() -> None:
    """Verify faster_whisper imports without loading native DLLs into the parent backend process."""
    global _probe_cache
    import importlib
    import importlib.util

    if os.getenv("AUTOCLIP_WHISPER_IN_PROCESS") == "1" or WHISPER_IMPORT_NAME in sys.modules:
        importlib.import_module(WHISPER_IMPORT_NAME)
        return

    spec = importlib.util.find_spec(WHISPER_IMPORT_NAME)
    if spec is None:
        raise ModuleNotFoundError(f"No module named '{WHISPER_IMPORT_NAME}'", name=WHISPER_IMPORT_NAME)

    install_dir = get_install_dir()
    key_dir = str(install_dir)
    sig = _install_dir_signature(install_dir)
    with _probe_cache_lock:
        cached = _probe_cache
    if cached is not None and cached[0] == key_dir and cached[1] == sig:
        if cached[2]:
            return
        raise ImportError(cached[3] or "Whisper runtime isolated probe failed")

    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "timeout": _PROBE_TIMEOUT_SECONDS,
        "check": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = [
        sys.executable,
        "-c",
        "import importlib, sys; p = sys.argv[1]; "
        "sys.path.insert(0, p) if p and p not in sys.path else None; "
        "importlib.import_module(sys.argv[2])",
        key_dir,
        WHISPER_IMPORT_NAME,
    ]
    try:
        proc = subprocess.run(cmd, **kwargs)
    except subprocess.TimeoutExpired as exc:
        raise ImportError("Whisper runtime probe timed out") from exc
    if proc.returncode == 0:
        with _probe_cache_lock:
            _probe_cache = (key_dir, sig, True, "")
        return
    err_detail = (proc.stderr or proc.stdout or f"exit={proc.returncode}").strip()[:300]
    with _probe_cache_lock:
        _probe_cache = (key_dir, sig, False, err_detail)
    if f"No module named '{WHISPER_IMPORT_NAME}'" in err_detail:
        raise ModuleNotFoundError(f"No module named '{WHISPER_IMPORT_NAME}'", name=WHISPER_IMPORT_NAME)
    raise ImportError(f"Whisper runtime probe failed (exit={proc.returncode}): {err_detail}")


def is_installed() -> bool:
    """런타임이 준비되었는지 확인합니다(faster_whisper를 import할 수 있어야 하며, 부모 프로세스는 하위 프로세스로 격리해 탐지하여 네이티브 DLL 로드를 피합니다)."""
    global _runtime_import_error
    ensure_on_path()
    try:
        _probe_runtime_import()
        _runtime_import_error = ""
        return True
    except Exception as exc:
        missing_package = isinstance(exc, ModuleNotFoundError) and exc.name == WHISPER_IMPORT_NAME
        if not missing_package and not _runtime_import_error:
            logger.warning("Whisper 런타임 import 실패: %s", type(exc).__name__)  # 상태 폴링이 반복 호출하므로 첫 번째만 기록
        # 예외 이름은 로그에만 남기고 설정 화면 문구에는 넣지 않음(RC156 #11).
        _runtime_import_error = "" if missing_package else (
            "Whisper 런타임 의존성을 불러오지 못했습니다. Whisper를 다시 설치한 뒤 AutoClip을 재시작해 주세요."
        )
        return False


# ---- 설치 상태(프런트엔드 폴링용) ----
_state_lock = threading.Lock()
_state: Dict[str, Any] = {
    "status": "unknown",   # not_installed | installing | installed | error
    "progress": 0,         # 대략적인 퍼센트
    "message": "",
    "log_tail": "",
}


def _set_state(**kw) -> None:
    with _state_lock:
        _state.update(kw)


def get_status() -> Dict[str, Any]:
    with _state_lock:
        st = dict(_state)
    # 설치 중에는 방해하지 않음. 설치가 끝나면 import 가능 여부를 기준으로 삼음.
    # 실패하면 반드시 error를 남겨야 함: 그러지 않으면 폴링할 때마다 not_installed로 덮여 설정 화면의 「설치 재시도」가 나타나지 않음.
    if st["status"] != "installing":
        if is_installed():
            st["status"] = "installed"
            st["progress"] = 100
        elif st["status"] == "error":
            pass
        else:
            remembered = _runtime_import_error or _read_install_error()
            if remembered:
                st["status"] = "error"
                st["message"] = remembered
            else:
                st["status"] = "not_installed"
    st["platform_supported"] = True  # faster-whisper는 크로스 플랫폼
    st["packages"] = WHISPER_PACKAGES
    return st


def pip_command(index_url: Optional[str]) -> list[str]:
    return pip_install.command(WHISPER_PACKAGES, str(get_install_dir()), index_url)


def index_plan(index_url: Optional[str]) -> list[tuple[str, Optional[str]]]:
    return pip_install.index_plan(index_url)


def _stream(cmd: list[str], timeout: float, stall_timeout: float, label: str = "") -> tuple[int, list[str]]:
    progress = pip_install.PipProgress(label)
    if label:
        _set_state(message=f"{pip_install.SOURCE_NAMES.get(label, label)}에 연결하는 중…")

    def on_line(line: str, lines: list[str]) -> None:
        step = progress.feed(line)
        if step:
            _set_state(progress=step[0], message=step[1])
        _set_state(log_tail="\n".join(lines[-12:]))

    return pip_install.stream(cmd, timeout, stall_timeout, on_line, owner="whisper")


def _failure_message(code: int, failures: list[str]) -> str:
    message = pip_install.failure_message(code, failures, " Whisper ")
    if code == NO_WHEEL_EXIT:
        message = message.removesuffix("。").removesuffix(".") + ", 또는 자막이 있는 영상을 사용해 주세요."
    return message


def _do_install(index_url: Optional[str]) -> None:
    _set_state(status="installing", progress=5, message="설치를 준비하는 중…", log_tail="", error_code="")
    try:
        code, failures = pip_install.run_plan(
            index_plan(index_url), pip_command,
            lambda cmd, timeout, stall, label: _stream(cmd, timeout, stall, label=label)[0],
            on_switch=lambda _old, new, _why: _set_state(message=f"공식 소스 설치에 실패하여 {pip_install.SOURCE_NAMES.get(new, new)}(으)로 전환합니다…"),
            what="Whisper 런타임",
        )
        invalidate_probe_cache()
        if code == 0 and is_installed():
            _clear_install_error()
            _set_state(status="installed", progress=100, message="설치 완료")
            logger.info("Whisper 런타임 설치 완료")
            return
        if code == pip_install.CANCEL_EXIT:
            _set_state(status="not_installed", progress=0, message="설치를 취소했습니다")
            logger.info("Whisper 런타임 설치가 취소되었습니다")
            return
        message = _failure_message(code, failures) if code != 0 else "설치가 끝났지만 Whisper 런타임을 아직 사용할 수 없습니다"
        _set_state(error_code=pip_install.error_code(code, failures) if code != 0 else "not_usable")
        _write_install_error(message)
        _set_state(status="error", message=message)
        logger.error("Whisper 런타임 설치 실패: %s", "; ".join(failures) or message)
    except Exception as e:  # noqa: BLE001
        logger.error(f"Whisper 런타임 설치 중 오류: {e}", exc_info=True)
        message = f"설치 오류: {e}"
        _write_install_error(message)
        _set_state(status="error", message=message)




def start_install(index_url: Optional[str] = None) -> Dict[str, Any]:
    with _state_lock:
        if _state["status"] == "installing":
            return {"started": False, "message": "설치 중입니다"}
        _state.update(status="installing", progress=0, message="런타임을 확인하는 중…", log_tail="")
    if is_installed():
        _set_state(status="installed", progress=100, message="설치됨")
        return {"started": False, "message": "설치됨"}
    # None은 index_plan에 맡김: auto는 공식 소스 먼저, 그다음 미러. PIP_INDEX_URL을 설정했으면 그것만 씀.
    threading.Thread(target=_do_install, args=(index_url,), name="whisper-install", daemon=True).start()
    return {"started": True, "message": "설치 시작됨"}


def uninstall() -> Dict[str, Any]:
    with _state_lock:
        if _state["status"] == "installing":
            return {"success": False, "message": "설치 중이라 제거할 수 없습니다"}
    install_dir = get_install_dir()
    try:
        shutil.rmtree(install_dir, ignore_errors=True)
        # sys.modules에서 제거하여 이 프로세스에서 계속 import되지 않게 함
        for mod in [m for m in list(sys.modules) if m.startswith("faster_whisper") or m.startswith("ctranslate2")]:
            sys.modules.pop(mod, None)
        p = str(install_dir)
        if p in sys.path:
            sys.path.remove(p)
        invalidate_probe_cache()
        _clear_install_error()
        _set_state(status="not_installed", progress=0, message="제거 완료")
        return {"success": True, "message": "Whisper 런타임을 제거했습니다"}
    except Exception as e:  # noqa: BLE001
        logger.error(f"Whisper 런타임 제거 실패: {e}")
        return {"success": False, "message": str(e)}


def cancel_install() -> bool:
    """Stop a running install (kills pip). The install thread then records "설치를 취소했습니다"."""
    from backend.services import pip_install
    return pip_install.cancel("whisper") > 0
