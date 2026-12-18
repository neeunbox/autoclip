"""
Whisper 모델 관리 서비스(faster-whisper)

Systran/faster-whisper 모델의 다운로드, 상태 확인, 삭제를 맡습니다. 모델은 HuggingFace에서 가져옵니다.
`<data_dir>/whisper-models`에 모아 캐시합니다(whisper_runtime이 HF_HOME을 설정).
의존성(huggingface_hub)은 런타임 설치 폴더에서 오며, 관련 import는 모두 함수 안으로 미룹니다.

다운로드 소스(AUTOCLIP_WHISPER_MODEL_SOURCE, RC156 Win QA #6):
- auto(기본값): 먼저 huggingface.co에 연결하고, 실패하면 hf-mirror.com을 씁니다(중국 내 네트워크에서는 공식 소스에 자주 연결되지 않음).
- huggingface: 공식 소스만 사용, hf-mirror: 미러만 사용.
사용자가 HF_ENDPOINT를 직접 설정했으면 그것을 따르고 자동 전환하지 않습니다. 미러를 쓸 때는 hf_xet을 꺼야 합니다.
xet 스토리지는 cas-server.xethub.hf.co에 직접 연결되며 HF_ENDPOINT를 거치지 않습니다(QA 실측 401).
"""
import errno
import logging
import os
import threading
import time
from typing import Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass
from enum import Enum

from . import whisper_runtime

logger = logging.getLogger(__name__)


def _silence_download_progress() -> None:
    """HuggingFace / tqdm 진행 표시줄을 끕니다.

    PYTHON-FASTAPI-H / A: 데스크톱에서 stdout이 콘솔이 아닐 때 tqdm.status_printer가
    ``\\r``을 쓰면 OSError / BrokenPipeError가 발생하여 다운로드가 중단됩니다.
    """
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
    os.environ.setdefault("TQDM_DISABLE", "1")
    try:
        from huggingface_hub.utils import disable_progress_bars
        disable_progress_bars()
    except Exception:  # noqa: BLE001
        pass


OFFICIAL_ENDPOINT = "https://huggingface.co"
MIRROR_ENDPOINT = "https://hf-mirror.com"
MODELSCOPE_ENDPOINT = "https://modelscope.cn"
MODEL_SOURCES = ("auto", "huggingface", "hf-mirror", "modelscope")
_MODELSCOPE_REQUIRED_FILES = (
    "model.bin",
    "config.json",
    "tokenizer.json",
    "vocabulary.txt",
    "vocabulary.json",
    "preprocessor_config.json",
)
_MODELSCOPE_CHUNK_BYTES = 256 * 1024
_MODELSCOPE_READ_TIMEOUT = 30.0
_HF_STALL_TIMEOUT_SEC = 45.0


PROBE_TIMEOUT = 3.0
_SOURCE_FILE = "model_source.json"


def _source_file() -> Path:
    return whisper_runtime.get_models_dir() / _SOURCE_FILE


def saved_model_source() -> str:
    """The choice from 설정 → 기본 모델 → 음성을 자막으로 → 모델 다운로드 소스 (E3). Default auto."""
    try:
        import json
        value = str(json.loads(_source_file().read_text(encoding="utf-8")).get("source", "auto")).lower()
    except (OSError, ValueError, AttributeError):
        return "auto"
    return value if value in MODEL_SOURCES else "auto"


def save_model_source(source: str) -> str:
    import json
    value = (source or "").strip().lower()
    if value not in MODEL_SOURCES:
        raise ValueError(f"unsupported model source: {source}")
    _source_file().write_text(json.dumps({"source": value}), encoding="utf-8")
    return value


def model_source() -> str:
    """Env override (QA/CI) wins, then the saved setting."""
    env = (os.environ.get("AUTOCLIP_WHISPER_MODEL_SOURCE") or "").strip().lower()
    if env in MODEL_SOURCES:
        return env
    return saved_model_source()


def _reachable(endpoint: str, timeout: float = PROBE_TIMEOUT) -> bool:
    """Cheap HEAD probe so a blocked huggingface.co costs seconds, not a full download timeout."""
    import urllib.request
    probe_url = (
        endpoint.rstrip("/") + "/models/Systran/faster-whisper-base/resolve/master/config.json"
        if endpoint.rstrip("/") == MODELSCOPE_ENDPOINT
        else endpoint.rstrip("/") + "/api/models?limit=1"
    )
    try:
        request = urllib.request.Request(probe_url, method="HEAD")
        with urllib.request.urlopen(request, timeout=timeout):
            return True
    except Exception as error:  # noqa: BLE001 - HTTPError still means the host answered
        import urllib.error
        return isinstance(error, urllib.error.HTTPError)


def download_plan() -> List[tuple]:
    """[(source label, endpoint)] in the order they are tried."""
    source = model_source()
    if source == "huggingface":
        return [("huggingface", OFFICIAL_ENDPOINT)]
    if source == "hf-mirror":
        return [("hf-mirror", MIRROR_ENDPOINT)]
    if source == "modelscope":
        return [("modelscope", MODELSCOPE_ENDPOINT)]
    custom = (os.environ.get("HF_ENDPOINT") or "").strip().rstrip("/")
    if custom:
        return [("custom", custom)]
    # auto: probe the official hub; when it is unreachable (typical in mainland China),
    # prefer ModelScope first (direct China CDN, avoids hf-mirror 302 -> xethub.hf.co stalls),
    # then fall back to hf-mirror and finally the official hub.
    if not _reachable(OFFICIAL_ENDPOINT):
        plan: List[tuple] = []
        if _reachable(MODELSCOPE_ENDPOINT):
            plan.append(("modelscope", MODELSCOPE_ENDPOINT))
        if _reachable(MIRROR_ENDPOINT):
            plan.append(("hf-mirror", MIRROR_ENDPOINT))
        if plan:
            plan.append(("huggingface", OFFICIAL_ENDPOINT))
            return plan
    return [("huggingface", OFFICIAL_ENDPOINT), ("hf-mirror", MIRROR_ENDPOINT)]


def _download_from_modelscope(
    repo_id: str,
    model_cache_dir: Path,
    *,
    progress_cb=None,
) -> str:
    """Fetch faster-whisper files directly from ModelScope into the standard HF snapshot layout.

    Avoids ``hf-mirror.com`` 302 redirects to ``cas-bridge.xethub.hf.co`` that stall at 0 bytes
    on mainland China networks, while producing a normal snapshot recognized by
    ``get_local_model_path()`` and ``faster_whisper`` offline.
    """
    import json
    import urllib.parse
    import urllib.request

    api_url = f"{MODELSCOPE_ENDPOINT}/api/v1/models/{repo_id}/repo/files"
    req = urllib.request.Request(api_url, headers={"User-Agent": "AutoClip/1.6.5"})
    with urllib.request.urlopen(req, timeout=_MODELSCOPE_READ_TIMEOUT) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    raw_files = (payload.get("Data") or {}).get("Files") or []
    wanted = [
        item for item in raw_files
        if isinstance(item, dict)
        and item.get("Name") in _MODELSCOPE_REQUIRED_FILES
        and int(item.get("Size") or 0) > 0
    ]
    names = {item["Name"] for item in wanted}
    if not ({"model.bin", "config.json", "tokenizer.json"} <= names) or not any(
        n.startswith("vocabulary.") for n in names
    ):
        raise ModelDownloadFailed("corrupt")

    snapshot = model_cache_dir / "snapshots" / "modelscope"
    snapshot.mkdir(parents=True, exist_ok=True)
    total_bytes = sum(int(item["Size"]) for item in wanted)
    downloaded_bytes = 0

    for item in sorted(wanted, key=lambda row: int(row["Size"])):
        name = item["Name"]
        expected = int(item["Size"])
        target = snapshot / name
        if target.is_file() and target.stat().st_size == expected:
            downloaded_bytes += expected
            if progress_cb and total_bytes > 0:
                progress_cb(min(99, max(1, int((downloaded_bytes * 100) / total_bytes))))
            continue
        part = snapshot / f"{name}.part"
        file_url = (
            f"{MODELSCOPE_ENDPOINT}/models/{repo_id}/resolve/master/"
            f"{urllib.parse.quote(name)}"
        )
        file_req = urllib.request.Request(file_url, headers={"User-Agent": "AutoClip/1.6.5"})
        written = 0
        try:
            with urllib.request.urlopen(file_req, timeout=_MODELSCOPE_READ_TIMEOUT) as resp, part.open("wb") as out:
                while True:
                    chunk = resp.read(_MODELSCOPE_CHUNK_BYTES)
                    if not chunk:
                        break
                    out.write(chunk)
                    written += len(chunk)
                    if progress_cb and total_bytes > 0:
                        pct = min(99, max(1, int(((downloaded_bytes + written) * 100) / total_bytes)))
                        progress_cb(pct)
            if written != expected:
                part.unlink(missing_ok=True)
                raise ModelDownloadFailed("corrupt")
            part.replace(target)
            downloaded_bytes += written
        except Exception:
            part.unlink(missing_ok=True)
            raise

    if not _snapshot_is_complete(snapshot):
        raise ModelDownloadFailed("corrupt")
    ref = model_cache_dir / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text("modelscope", encoding="utf-8")
    return str(snapshot)


def _disable_xet() -> None:
    """hf_xet downloads bypass HF_ENDPOINT; a mirror only works over plain HTTP.

    huggingface_hub reads the constant at call time, the env var only at import.
    Process-wide on purpose: plain HTTP also works against huggingface.co.
    """
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    try:
        from huggingface_hub import constants
        constants.HF_HUB_DISABLE_XET = True
    except Exception:  # noqa: BLE001
        pass


def canonical_model_name(model_name: str) -> str:
    # SpeechRecognitionConfig에서 이전 설정의 large / turbo 별칭을 호환하기 위한 것.
    if model_name == "large":
        return "large-v3"
    if model_name == "turbo":
        return "large-v3-turbo"
    return model_name


class ModelStatus(str, Enum):
    AVAILABLE = "available"      # 런타임 준비됨, 다운로드 가능
    DOWNLOADING = "downloading"  # 다운로드 중
    DOWNLOADED = "downloaded"    # 다운로드됨
    ERROR = "error"              # 오류(보통 런타임 미설치)
    NOT_FOUND = "not_found"


# stable reason code; the message below is also the zh i18n key (8 locales).
WHISPER_DOWNLOAD_ERROR_CODE = "whisper_download_failed"
# User-facing download failure status API must never echo raw exception text
# (URLs, query tokens, auth). Full detail stays in logs only.
WHISPER_DOWNLOAD_USER_ERROR = (
    "Whisper 모델 다운로드에 실패했습니다. 네트워크를 확인한 뒤 설정 → 기본 모델 → 음성을 자막으로에서 다시 다운로드하거나 다운로드 소스를 hf-mirror 미러로 바꾸세요."
)
# Sentry tag for a download that has reached the error state. The UI keeps
# WHISPER_DOWNLOAD_ERROR_CODE; these four never carry a message, URL or path.
DOWNLOAD_FAILURE_CODES = ("network", "disk", "corrupt", "unexpected")
_DISK_ERRNOS = {errno.ENOSPC, errno.EACCES, errno.EROFS}
_NETWORK_NAMES = {
    "ConnectionError", "ConnectTimeout", "ReadTimeout", "Timeout", "TimeoutException",
    "ConnectError", "ReadError", "WriteError", "WriteTimeout", "PoolTimeout",
    "NetworkError", "ProxyError", "SSLError", "ProtocolError", "RemoteProtocolError",
    "ChunkedEncodingError",
}
_NETWORK_MODULES = ("requests", "httpx", "httpcore", "urllib3")


class ModelDownloadFailed(RuntimeError):
    """Final Whisper download failure. Telemetry keeps `code` and nothing else."""

    def __init__(self, code: str):
        if code not in DOWNLOAD_FAILURE_CODES:
            code = "unexpected"
        super().__init__(code)
        self.code = code


def _is_network_error(error: BaseException) -> bool:
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True
    mod = type(error).__module__
    name = type(error).__name__
    if mod.startswith(_NETWORK_MODULES) and name in _NETWORK_NAMES:
        return True
    if mod.startswith("urllib.error"):
        if name == "HTTPError":
            code = getattr(error, "code", None)
            return code in (408, 429, 500, 502, 503, 504)
        return name == "URLError"
    if mod.startswith(("ssl", "http.client", "aiohttp")) and any(
        tok in name.lower() for tok in ("ssl", "timeout", "connect", "remote", "incomplete", "client", "http")
    ):
        return True
    if isinstance(error, OSError) and getattr(error, "errno", None) in {
        errno.ECONNRESET,
        errno.ECONNREFUSED,
        errno.ECONNABORTED,
        errno.ETIMEDOUT,
        errno.EHOSTUNREACH,
        errno.ENETUNREACH,
        errno.EPIPE,
    }:
        return True
    return False


def download_failure_code(error: BaseException) -> str:
    """network (a connection error or timeout, including an HF error caused by one), disk, corrupt, or unexpected.

    Walks ``__cause__`` only. A source that failed over to the next mirror is not a final failure.
    """
    seen: set[int] = set()
    current: Optional[BaseException] = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, ModelDownloadFailed):
            return current.code
        if isinstance(current, OSError) and current.errno in _DISK_ERRNOS:
            return "disk"
        if _is_network_error(current):
            return "network"
        current = current.__cause__
    return "unexpected"


@dataclass
class ModelInfo:
    name: str
    size: str
    size_bytes: int
    description: str
    accuracy: str
    speed: str
    status: ModelStatus
    repo_id: str = ""
    download_progress: Optional[int] = None
    local_path: Optional[str] = None
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    source: Optional[str] = None  # 실제 다운로드에 쓴 소스: huggingface / hf-mirror / custom
    engine: str = "faster-whisper"
    min_ram_gb: float = 2.0
    languages: tuple[str, ...] = ("multilingual",)
    supports_word_timestamps: bool = True
    tier: str = "balanced"
    recommended: bool = False


def _load_default_models() -> Dict[str, Dict]:
    from backend.core.asr_catalog import get_local_whisper_models

    return get_local_whisper_models()


# 모델 이름 -> 통합 동적 ASR 카탈로그의 faster-whisper / CTranslate2 모델 설정
_MODELS = _load_default_models()




def _snapshot_is_complete(snapshot: Path) -> bool:
    """HF는 가중치 다운로드가 끝나기 전에 snapshot을 만듭니다. 폴더가 있다고 오프라인 전사가 가능한 것은 아닙니다."""
    try:
        required = [snapshot / name for name in ("model.bin", "config.json", "tokenizer.json")]
        vocabulary = list(snapshot.glob("vocabulary.*"))
        return (
            all(path.is_file() and path.stat().st_size > 0 for path in required)
            and any(path.is_file() and path.stat().st_size > 0 for path in vocabulary)
        )
    except OSError:
        return False


@dataclass(frozen=True)
class _BrokenFile:
    name: str
    etag: Optional[str]
    size: Optional[int]


def _safe_cache_name(name: object) -> Optional[str]:
    if not isinstance(name, str) or name in {"", ".", ".."}:
        return None
    if any(char in name for char in ("/", "\\", "\x00")):
        return None
    return name


def _lfs_sha256(info: object) -> Optional[str]:
    lfs = info.get("lfs") if isinstance(info, dict) else getattr(info, "lfs", None)
    sha = lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)
    return _safe_cache_name(sha)


def _info_size(info: object) -> Optional[int]:
    size = info.get("size") if isinstance(info, dict) else getattr(info, "size", None)
    return size if isinstance(size, int) else None


def _info_path(info: object) -> Optional[str]:
    path = info.get("path") if isinstance(info, dict) else getattr(info, "path", None)
    return path if isinstance(path, str) else None


def _symlink_etag(path: Path) -> Optional[str]:
    if not path.is_symlink():
        return None
    return _safe_cache_name(Path(os.readlink(path)).name)


def _broken_files(snapshot: Path, repo_id: str, endpoint: str) -> Optional[List[_BrokenFile]]:
    """Snapshot files whose size — or, for a symlink, blob name — disagrees with the repo.

    None means the metadata could not be read. That still counts as consistent (a mirror
    without the API must not block a download) and is logged once per lookup. Called only
    after a download, never from the readiness poll.
    """
    try:
        if not snapshot.is_dir():
            return []
        names = sorted(path.name for path in snapshot.iterdir() if path.is_file() or path.is_symlink())
        if not names:
            return []
        from huggingface_hub import HfApi
        infos = HfApi(endpoint=endpoint).get_paths_info(repo_id, names, revision=snapshot.name)
    except Exception as error:  # noqa: BLE001 - no metadata must not block a download that used to work
        logger.warning(
            "Whisper 모델 %s의 저장소 파일 정보를 지금은 읽을 수 없어(%s) 로컬 파일이 비어 있는지로 판단합니다",
            repo_id, type(error).__name__,
        )
        return None
    by_name = {path: info for info in infos if (path := _info_path(info))}
    broken: List[_BrokenFile] = []
    for name in names:
        info = by_name.get(name)
        expected = _info_size(info) if info is not None else None
        if expected is None:
            continue
        path = snapshot / name
        etag = _lfs_sha256(info) or _symlink_etag(path)
        try:
            size = path.stat().st_size
        except OSError:
            broken.append(_BrokenFile(name, etag, expected))
            continue
        if size != expected:
            broken.append(_BrokenFile(name, etag, expected))
            continue
        linked = _symlink_etag(path)
        sha = _lfs_sha256(info)
        if linked and sha and linked != sha:
            broken.append(_BrokenFile(name, sha, expected))
    return broken


def _zero_byte_files(snapshot: Path) -> List[_BrokenFile]:
    """Empty required files, used when repo metadata is unavailable (the non-empty check still applies)."""
    found: List[_BrokenFile] = []
    if not snapshot.is_dir():
        return found
    paths = [snapshot / name for name in ("model.bin", "config.json", "tokenizer.json")]
    paths.extend(snapshot.glob("vocabulary.*"))
    for path in paths:
        try:
            empty = (path.is_file() or path.is_symlink()) and path.stat().st_size == 0
        except OSError:
            empty = True
        if empty and (path.is_file() or path.is_symlink()):
            found.append(_BrokenFile(path.name, _symlink_etag(path), None))
    return found


def _blobs_dir(snapshot: Path) -> Path:
    # hub/models--org--name/snapshots/<rev>  →  hub/models--org--name/blobs
    return snapshot.parent.parent / "blobs"


def _blob_inside(path: Path, blobs: Path) -> Optional[Path]:
    try:
        target = path.resolve()
        target.relative_to(blobs.resolve())
    except (OSError, ValueError):
        return None
    return target if target.is_file() else None


def _unlink(path: Path, label: str) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Whisper 모델의 손상된 캐시 파일을 삭제하지 못했습니다(%s)", label)


def _delete_broken(snapshot: Path, items: List[_BrokenFile]) -> None:
    """Remove bad snapshot entries so a normal snapshot_download can write them.

    HuggingFace creates a snapshot path only when it is missing, and on a copy layout
    (Windows without developer mode) it reuses a blob that already exists. A truncated
    blob is removed; a blob whose size already matches the repo is kept and copied back.
    force_download is not used: it rewrites the blob and still leaves the existing copy.
    """
    blobs = _blobs_dir(snapshot)
    for item in items:
        name = _safe_cache_name(item.name)
        if name is None:
            continue
        path = snapshot / name
        if path.is_symlink():
            target = _blob_inside(path, blobs)
            _unlink(path, name)
            if target is not None:
                _unlink(target, name)
        elif path.exists():
            _unlink(path, name)
        etag = _safe_cache_name(item.etag)
        if etag and item.size is not None:
            blob = blobs / etag
            try:
                short = blob.is_file() and not blob.is_symlink() and blob.stat().st_size != item.size
            except OSError:
                short = True
            if short:
                _unlink(blob, name)
        if etag:
            _unlink(blobs / f"{etag}.incomplete", name)


_PROGRESS_POLL_SECONDS = 1.0


def _downloaded_blob_bytes(cache_dir: Path) -> int:
    blobs = cache_dir / "blobs"
    total = 0
    try:
        for entry in blobs.iterdir():
            try:
                if entry.is_file() and not entry.is_symlink():
                    total += entry.stat().st_size
            except OSError:
                continue
    except OSError:
        return 0
    return total


def _fetch_snapshot(snapshot_download, args: dict, repo_id: str, endpoint: str) -> str:
    """One normal download, then at most one more after the bad files have been deleted."""
    snapshot = Path(snapshot_download(**args))
    broken = _broken_files(snapshot, repo_id, endpoint)
    if _snapshot_is_complete(snapshot) and not broken:
        return str(snapshot)
    targets = broken or _zero_byte_files(snapshot)
    if targets:
        _delete_broken(snapshot, targets)
    repaired = Path(snapshot_download(**args))
    broken_after = _broken_files(repaired, repo_id, endpoint)
    if not _snapshot_is_complete(repaired) or broken_after:
        raise ModelDownloadFailed("corrupt")
    return str(repaired)


class WhisperModelManager:
    def __init__(self):
        self._model_configs_override: Optional[Dict[str, Dict]] = None
        # model_name -> {"status","progress","error"}
        self._download_state: Dict[str, Dict] = {}
        self._lock = threading.Lock()

    @property
    def model_configs(self) -> Dict[str, Dict]:
        if self._model_configs_override is not None:
            return self._model_configs_override
        return _load_default_models()

    @model_configs.setter
    def model_configs(self, value: Dict[str, Dict]) -> None:
        self._model_configs_override = value

    # ---- 경로 / 상태 ----
    def _model_cache_dir(self, model_name: str) -> Path:
        repo = self.model_configs[model_name]["repo_id"]
        # HF 캐시 폴더 이름 규칙: models--<org>--<name>
        return whisper_runtime.get_models_dir() / "hub" / ("models--" + repo.replace("/", "--"))

    def get_local_model_path(self, model_name: str) -> Optional[Path]:
        model_name = canonical_model_name(model_name)
        if model_name not in self.model_configs:
            return None
        d = self._model_cache_dir(model_name)
        snaps = d / "snapshots"
        try:
            candidates = sorted(snaps.iterdir(), key=lambda path: path.stat().st_mtime, reverse=True)
            ref = d / "refs" / "main"
            if ref.is_file():
                revision = ref.read_text(encoding="utf-8").strip()
                # 현재 캐시 안의 snapshot만 선택하고 임의의 경로는 사용하지 않음.
                candidates.sort(key=lambda path: path.name != revision)
            return next((path for path in candidates if _snapshot_is_complete(path)), None)
        except OSError:
            return None

    def _is_downloaded(self, model_name: str) -> bool:
        return self.get_local_model_path(model_name) is not None

    def _check_model_status(self, model_name: str) -> ModelStatus:
        with self._lock:
            st = self._download_state.get(model_name)
        if st and st.get("status") == "downloading":
            return ModelStatus.DOWNLOADING
        if st and st.get("status") == "error":
            return ModelStatus.ERROR
        if self._is_downloaded(model_name):
            return ModelStatus.DOWNLOADED
        if not whisper_runtime.is_installed():
            return ModelStatus.ERROR  # 런타임이 설치되지 않아 모델도 쓸 수 없음
        return ModelStatus.AVAILABLE

    def _info(self, model_name: str, *, recommended_model: Optional[str] = None) -> ModelInfo:
        configs = self.model_configs
        cfg = configs[model_name]
        status = self._check_model_status(model_name)
        with self._lock:
            st = self._download_state.get(model_name, {})
            progress = st.get("progress")
        if status == ModelStatus.DOWNLOADING:
            downloaded = _downloaded_blob_bytes(self._model_cache_dir(model_name))
            if downloaded > 0:
                expected = max(1, int(cfg.get("size_bytes") or (145 * 1024 * 1024)))
                live_pct = min(99, max(1, int((downloaded * 100) / expected)))
                progress = max(int(progress or 0), live_pct)
        if recommended_model is None:
            from backend.core.asr_catalog import recommend_local_whisper_model

            recommended_model = recommend_local_whisper_model(available_models=configs)
        raw_langs = cfg.get("languages") or ("multilingual",)
        return ModelInfo(
            name=model_name,
            size=cfg["size"], size_bytes=cfg["size_bytes"],
            description=cfg["description"], accuracy=cfg["accuracy"], speed=cfg["speed"],
            status=status, repo_id=cfg["repo_id"],
            download_progress=progress,
            local_path=str(self._model_cache_dir(model_name)) if status == ModelStatus.DOWNLOADED else None,
            error_message=st.get("error"),
            error_code=st.get("error_code"),
            source=st.get("source"),
            engine=str(cfg.get("engine") or "faster-whisper"),
            min_ram_gb=float(cfg.get("min_ram_gb") or 2.0),
            languages=tuple(raw_langs),
            supports_word_timestamps=bool(cfg.get("supports_word_timestamps", True)),
            tier=str(cfg.get("tier") or "balanced"),
            recommended=(model_name == recommended_model),
        )

    def get_all_models_info(self) -> List[ModelInfo]:
        from backend.core.asr_catalog import recommend_local_whisper_model

        configs = self.model_configs
        recommended_model = recommend_local_whisper_model(available_models=configs)
        return [self._info(name, recommended_model=recommended_model) for name in configs]

    def get_model_info(self, model_name: str) -> Optional[ModelInfo]:
        model_name = canonical_model_name(model_name)
        if model_name not in self.model_configs:
            return None
        return self._info(model_name)

    # ---- 다운로드(백그라운드 스레드, 비차단) ----
    async def download_model(self, model_name: str) -> str:
        """Start a background download. Returns "installed" or "downloading", never "done".

        The download finishes (or fails) later: callers poll get_model_info (RC156 Win QA #5).
        """
        model_name = canonical_model_name(model_name)
        if model_name not in self.model_configs:
            raise ValueError(f"지원하지 않는 모델: {model_name}")
        if not whisper_runtime.is_installed():
            raise RuntimeError("먼저 Whisper 런타임을 설치해 주세요")
        if self._is_downloaded(model_name):
            # A complete resumed cache must recover a previous download error
            # immediately, without requiring an application restart.
            with self._lock:
                st = self._download_state.get(model_name, {})
                if st.get("status") != "downloading":
                    self._download_state[model_name] = {
                        "status": "downloaded", "progress": 100, "error": None,
                    }
            return "installed"
        with self._lock:
            st = self._download_state.get(model_name)
            if st and st.get("status") == "downloading":
                return "downloading"
            self._download_state[model_name] = {"status": "downloading", "progress": 0, "error": None}
        threading.Thread(
            target=self._download_blocking, args=(model_name,),
            name=f"whisper-dl-{model_name}", daemon=True,
        ).start()
        return "downloading"

    def ensure_downloaded(self, model_name: str, poll_seconds: float = 1.0) -> Path:
        """Blocking: the local snapshot, downloading it first (same sources/fallback) when missing.

        Transcription must never let faster-whisper fetch the model itself: that path ignores
        the mirror fallback and leaves no status for the UI.
        """
        model_name = canonical_model_name(model_name)
        if model_name not in self.model_configs:
            raise ValueError(f"지원하지 않는 모델: {model_name}")
        local = self.get_local_model_path(model_name)
        if local is not None:
            return local
        with self._lock:
            st = self._download_state.get(model_name)
            running = bool(st and st.get("status") == "downloading")
            if not running:
                self._download_state[model_name] = {"status": "downloading", "progress": 0, "error": None}
        if running:
            while True:
                with self._lock:
                    st = self._download_state.get(model_name) or {}
                if st.get("status") != "downloading":
                    break
                time.sleep(poll_seconds)
        else:
            self._download_blocking(model_name)
        local = self.get_local_model_path(model_name)
        if local is None:
            with self._lock:
                error = (self._download_state.get(model_name) or {}).get("error")
            raise RuntimeError(error or f"Whisper 모델 {model_name} 다운로드가 완료되지 않았습니다")
        return local

    def _download_blocking(self, model_name: str) -> None:
        cfg = self.model_configs[model_name]
        default_repo_id = cfg["repo_id"]
        mirrors = cfg.get("mirrors") if isinstance(cfg.get("mirrors"), dict) else {}
        try:
            whisper_runtime.ensure_on_path()
            # Always disable Rust/C++ hf_xet before importing huggingface_hub (PYTHON-FASTAPI-D9):
            # hf_xet runs native multithreaded code inside the FastAPI process and crashes on
            # official huggingface.co as well as mirrors; plain HTTP works reliably for all sources.
            _disable_xet()
            os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", str(int(_HF_STALL_TIMEOUT_SEC)))
            os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "15")
            from huggingface_hub import snapshot_download
            _disable_xet()
            try:
                from huggingface_hub import constants as _hf_constants
                _hf_constants.HF_HUB_DOWNLOAD_TIMEOUT = int(_HF_STALL_TIMEOUT_SEC)
                _hf_constants.HF_HUB_ETAG_TIMEOUT = 15
            except Exception:  # noqa: BLE001
                pass
            _silence_download_progress()
            plan = download_plan()
            failures = []
            for index, (source, endpoint) in enumerate(plan):
                repo_id = mirrors.get(source) or default_repo_id
                if source != "modelscope":
                    _disable_xet()
                logger.info("Whisper 모델 %s 다운로드 시작 (%s, 소스 %s)", model_name, repo_id, source)
                args = dict(repo_id=repo_id, cache_dir=str(whisper_runtime.get_models_dir() / "hub"), endpoint=endpoint)
                # A bad snapshot file is deleted and fetched again with a normal download.
                # force_download only refreshes the blob and leaves a copy-layout file in place.
                last_source_err = None
                for attempt in range(2):
                    try:
                        if source == "modelscope":
                            def _on_progress(pct: int) -> None:
                                with self._lock:
                                    cur = self._download_state.get(model_name)
                                    if cur and cur.get("status") == "downloading":
                                        cur["progress"] = max(int(cur.get("progress") or 0), pct)
                            _download_from_modelscope(repo_id, self._model_cache_dir(model_name), progress_cb=_on_progress)
                        else:
                            _fetch_snapshot(snapshot_download, args, repo_id, endpoint)
                        last_source_err = None
                        break
                    except Exception as e:  # noqa: BLE001
                        last_source_err = e
                        if attempt == 0 and download_failure_code(e) == "network":
                            logger.warning("Whisper 모델 %s: %s에서 네트워크가 끊겼습니다(%s). 2초 후 같은 소스로 한 번 재시도합니다",
                                           model_name, source, type(e).__name__)
                            time.sleep(2.0)
                            continue
                        break
                if last_source_err is not None:
                    e = last_source_err
                    failures.append(f"{source}: {type(e).__name__}: {e}")
                    if index + 1 < len(plan):
                        logger.warning("Whisper 모델 %s: %s에서 다운로드에 실패했습니다(%s). %s(으)로 전환합니다",
                                       model_name, source, type(e).__name__, plan[index + 1][0])
                        continue
                    if len(failures) > 1:
                        raise RuntimeError("; ".join(failures)) from e
                    raise e
                with self._lock:
                    self._download_state[model_name] = {
                        "status": "downloaded", "progress": 100, "error": None, "source": source,
                    }
                logger.info("Whisper 모델 %s 다운로드 완료(소스 %s)", model_name, source)
                return
        except Exception as e:  # noqa: BLE001
            # 소스를 바꾸는 과정의 실패는 warning만 남김. 상태가 error가 되면 한 번 보고하며, 이벤트에는 오류 코드만 들어감.
            # error가 아니라 warning: LoggingIntegration(event_level=ERROR)이 복구 가능한 오류를 Sentry에 보내기 때문.
            logger.warning(
                "Whisper 모델 %s 다운로드 실패: %s: %s",
                model_name, type(e).__name__, e,
            )
            failure_code = download_failure_code(e)
            if failure_code != "network":
                from backend.core import sentry_setup
                sentry_setup.capture_studio_exception(ModelDownloadFailed(failure_code), phase="model_download")
            with self._lock:
                self._download_state[model_name] = {
                    "status": "error", "progress": 0, "error": WHISPER_DOWNLOAD_USER_ERROR,
                    "error_code": WHISPER_DOWNLOAD_ERROR_CODE,
                }

    def download_status(self, model_name: str) -> Optional[str]:
        """In-process download state only ("downloading" / "downloaded" / "error"); no disk or network."""
        with self._lock:
            return (self._download_state.get(canonical_model_name(model_name)) or {}).get("status")

    def get_download_progress(self, model_name: str) -> Optional[int]:
        with self._lock:
            st = self._download_state.get(model_name)
        if not st or st.get("status") == "downloaded":
            return 100 if self._is_downloaded(model_name) else None
        return st.get("progress")

    def cancel_download(self, model_name: str) -> bool:
        # snapshot_download는 중단하기 어려움. 여기서는 상태만 지우고, 이미 받은 조각은 남겨 이어받을 수 있게 함
        with self._lock:
            if model_name in self._download_state and self._download_state[model_name].get("status") == "downloading":
                self._download_state[model_name] = {"status": "available", "progress": 0, "error": None}
                return True
        return False

    def delete_model(self, model_name: str) -> bool:
        if model_name not in self.model_configs:
            return False
        try:
            import shutil
            d = self._model_cache_dir(model_name)
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
            with self._lock:
                self._download_state.pop(model_name, None)
            logger.info(f"Whisper 모델 {model_name} 삭제됨")
            return True
        except Exception as e:  # noqa: BLE001
            logger.error(f"Whisper 모델 {model_name} 삭제 실패: {e}")
            return False


_model_manager: Optional[WhisperModelManager] = None


def get_model_manager() -> WhisperModelManager:
    global _model_manager
    if _model_manager is None:
        _model_manager = WhisperModelManager()
    return _model_manager
