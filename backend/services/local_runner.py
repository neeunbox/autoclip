"""
로컬 러너: FastAPI도 Celery도 띄우지 않고, 현재 프로세스 안에서 영상 한 편을 전체 파이프라인으로 끝까지 실행합니다.

`autoclip` CLI(backend/cli.py)와 MCP server(backend/mcp_server.py)가 함께 사용합니다.
데스크톱 앱이 실제로 쓰는 `SimplePipelineAdapter`를 재사용하므로 산출물 디렉터리, metadata, SQLite 기록이
모두 데스크톱 앱과 일치합니다. CLI로 만든 클립은 데스크톱 앱을 열어도 볼 수 있습니다.

주의: `configure_environment()`는 `backend.core.database` 관련 모듈을 import 하기 전에 반드시 호출해야 합니다.
SQLAlchemy engine은 import 시점에 `DATABASE_URL`을 기준으로 이미 만들어지기 때문입니다.
"""
from __future__ import annotations

import asyncio
import json
import logging
import atexit
import os
import platform
import re
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

PROVIDER_CHOICES = ("dashscope", "openai", "gemini", "deepseek", "seed", "kimi", "glm", "grok", "infistar", "api88", "apimart", "cometapi", "novita", "ollama", "lmstudio")


# ---------------------------------------------------------------- environment ---
def default_app_dir() -> Path:
    """데스크톱 앱과 같은 데이터 디렉터리: mac은 ~/Library/Application Support/AutoClip."""
    env = os.getenv("AUTOCLIP_DATA_DIR") or os.getenv("AUTOCLIP_APP_DIR")
    if env:
        return Path(env).expanduser()
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "AutoClip"
    if system == "Windows":
        base = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "AutoClip"
    xdg = os.getenv("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "AutoClip"


def configure_environment(data_dir: Optional[Path] = None, quiet: bool = True) -> Path:
    """
    데이터 디렉터리 / 데이터베이스 / 로그 관련 환경 변수를 설정합니다. 실제 데이터 디렉터리를 반환합니다.
    backend.core.database를 import 하기 전에 호출해야 합니다.
    """
    # Headless model/MCP connections need the same reset cleanup as the desktop
    # runtime. The shim is idempotent and applies only to Windows CPython 3.13.
    from backend.core.windows_asyncio import install_windows_proactor_cleanup
    install_windows_proactor_cleanup()
    target = (data_dir or default_app_dir()).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    (target / "logs").mkdir(parents=True, exist_ok=True)
    os.environ["AUTOCLIP_APP_DIR"] = str(target)
    os.environ["AUTOCLIP_DATA_DIR"] = str(target)
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{target / 'autoclip.db'}")
    os.environ.setdefault("LOG_FILE", str(target / "logs" / "cli.log"))
    # 파이프라인 내부 로그는 시끄러움; CLI는 기본적으로 진행률만 보여 주고 로그는 파일에 기록
    if quiet:
        os.environ.setdefault("AUTOCLIP_CLI_QUIET", "1")
    # `backend.*`를 import 할 수 있게 함(어느 cwd에서든 `python -m backend.cli` 실행 가능)
    root = str(Path(__file__).resolve().parent.parent.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    return target


def setup_logging(verbose: bool = False) -> None:
    """CLI 로그 정책: 파일에는 전체를 기록하고, 터미널에는 --verbose일 때만 backend 로그를 출력합니다."""
    log_file = os.getenv("LOG_FILE")
    handlers: List[logging.Handler] = []
    if log_file:
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        handlers.append(fh)
    if verbose:
        sh = logging.StreamHandler(sys.stderr)
        sh.setLevel(logging.INFO)
        sh.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        handlers.append(sh)
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)
    from backend.core.log_redaction import install_log_redaction
    install_log_redaction()
    if not verbose:
        # 서드파티 라이브러리의 WARNING도 화면을 도배하지 않게 함
        for noisy in ("httpx", "openai", "urllib3", "faster_whisper", "sqlalchemy"):
            logging.getLogger(noisy).setLevel(logging.ERROR)


# ---------------------------------------------------------------- LLM config ---
@dataclass
class LLMOverride:
    provider: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None

    def is_empty(self) -> bool:
        return not any([self.provider, self.model, self.base_url, self.api_key])


def configure_llm(override: LLMOverride) -> Dict[str, Any]:
    """
    명령줄로 받은 provider / model / base_url / api_key를 적용합니다.
    덮어쓸 값이 없으면 → 데스크톱 앱의 settings.json을 그대로 사용합니다.
    값이 있으면 → 데이터 디렉터리 아래에 `cli-settings-<pid>.json`을 씁니다(평면 형식, 키는 암호화, 사용자의 정식 설정은 건드리지 않음).
          이 파일로 전역 LLMManager를 초기화합니다. 현재 provider 정보를 반환합니다.
    """
    from backend.core.llm_manager import get_llm_manager, initialize_llm_manager
    from backend.core.local_presets import resolve_provider, LOCAL_PRESETS
    from backend.core.cloud_presets import resolve_cloud_preset
    from backend.core.path_utils import get_data_directory

    if override.is_empty():
        return get_llm_manager().get_current_provider_info()

    base = get_llm_manager()  # 사용자의 정식 설정(key 등)을 기본값으로 읽음
    settings = dict(base.settings)
    settings.pop("llm_provider_preset", None)
    settings.pop("cloud_preset", None)

    provider_in = (override.provider or settings.get("llm_provider") or "dashscope").lower()
    cloud = resolve_cloud_preset(provider_in, override.base_url)
    if cloud:
        provider, base_url, cloud_preset = cloud
        settings["llm_provider"] = provider_in
        settings["openai_base_url"] = base_url
        if override.model:
            settings["model_name"] = override.model
        elif (override.provider or "").lower() in (cloud_preset.key,):
            settings["model_name"] = cloud_preset.default_model
        if override.api_key is not None:
            settings[cloud_preset.api_key_setting] = override.api_key
    else:
        provider, base_url, preset = resolve_provider(provider_in, override.base_url or (settings.get("openai_base_url") if provider_in == "openai" else ""))
        settings["llm_provider"] = provider_in if preset else provider
        if provider == "openai":
            settings["openai_base_url"] = base_url
        if override.model:
            settings["model_name"] = override.model
        elif preset and LOCAL_PRESETS[preset].default_model and (override.provider or "").lower() in LOCAL_PRESETS:
            settings["model_name"] = LOCAL_PRESETS[preset].default_model
        if override.api_key is not None:
            key_field = {
                "dashscope": "dashscope_api_key", "openai": "openai_api_key",
                "gemini": "gemini_api_key", "siliconflow": "siliconflow_api_key",
                "deepseek": "deepseek_api_key",
                "kimi": "kimi_api_key", "glm": "glm_api_key", "grok": "grok_api_key", "infistar": "infistar_api_key", "api88": "api88_api_key", "apimart": "apimart_api_key", "cometapi": "cometapi_api_key", "novita": "novita_api_key", "poyo": "poyo_api_key",
                "seed": "seed_api_key",
            }.get(provider)
            if key_field:
                settings[key_field] = override.api_key

    from backend.core.secret_store import seal_secret

    data_dir = get_data_directory()
    # 키는 평문으로 남기지 않는다(로더가 *_api_key를 복호화함). 동시에 도는 CLI/MCP가 서로 덮어쓰지 않게 프로세스마다 다른 파일을 쓴다.
    sealed = {
        k: (seal_secret(v, data_dir=data_dir) if k.endswith("_api_key") and isinstance(v, str) else v)
        for k, v in settings.items()
    }
    cli_settings = data_dir / f"cli-settings-{os.getpid()}.json"
    tmp = cli_settings.with_suffix(".tmp")
    tmp.write_text(json.dumps(sealed, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, cli_settings)
    atexit.register(cli_settings.unlink, missing_ok=True)  # 실행마다 봉인된 키 사본이 쌓이지 않게 종료 때 지움
    manager = initialize_llm_manager(cli_settings)
    info = manager.get_current_provider_info()
    if not info.get("available"):
        raise RuntimeError(
            f"LLM 제공업체 {info.get('provider')}가 준비되지 않았습니다. 직접 마련한 API Key(또는 로컬 서비스 주소)가 필요합니다."
            f" --api-key / --base-url로 지정하거나, 데스크톱 앱의 「설정 → 서비스 제공자 및 모델」에서 입력한 뒤 연결 테스트를 눌러 주세요."
        )
    return info


def check_llm_connection() -> Dict[str, Any]:
    """현재 전역 LLMManager로 가장 짧은 요청을 보내고 {ok, provider, model, error}를 반환합니다."""
    from backend.core.llm_manager import get_llm_manager
    m = get_llm_manager()
    info = m.get_current_provider_info()
    if not m.current_provider:
        return {
            "ok": False,
            **info,
            "error": "API Key가 설정되지 않았습니다. 직접 마련한 키가 필요합니다. 「설정 → 서비스 제공자 및 모델」에서 제공업체, 키, 모델 이름을 입력한 뒤 연결을 테스트해 주세요.",
        }
    base_url = info.get("base_url")
    if base_url:
        # 로컬 / 자체 구축 서비스는 먼저 주소를 확인해, SDK가 오래 재시도한 끝에 「연결 실패」 한 줄만 남기는 일을 방지
        try:
            import httpx
            from backend.core.llm_providers import is_local_url
            httpx.get(f"{base_url.rstrip('/')}/models", timeout=2.0, headers={"Authorization": "Bearer EMPTY"},
                      trust_env=not is_local_url(base_url))
        except Exception as e:  # noqa: BLE001
            from backend.core.local_presets import LOCAL_PRESETS
            preset = LOCAL_PRESETS.get(info.get("provider") or "")
            tip = f"먼저 {preset.display_name.split('（')[0]}을(를) 시작해 주세요({preset.docs_url})" if preset else "주소가 올바른지, 서비스가 시작되었는지 확인해 주세요"
            return {"ok": False, **info, "error": f"{base_url}에 연결할 수 없습니다: {type(e).__name__}. {tip}"}
    from backend.core.local_presets import context_hint_for
    hint = context_hint_for(m.settings)
    try:
        ok = bool(m.current_provider.test_connection())
        return {
            "ok": ok,
            **info,
            "error": None if ok else "연결 테스트에 실패했습니다. 「설정 → 서비스 제공자 및 모델」에서 직접 마련한 키와 모델 이름을 확인한 뒤 다시 시도해 주세요.",
            **({"context_hint": hint} if hint else {}),
        }
    except Exception as e:  # noqa: BLE001
        return {"ok": False, **info, "error": str(e)[:300]}


# ---------------------------------------------------------------- project ---
@dataclass
class RunRequest:
    video: Path
    srt: Optional[Path] = None
    name: Optional[str] = None
    category: str = "default"
    min_score: Optional[float] = None
    whisper_model: str = "base"
    register_db: bool = True
    project_id: str = field(default_factory=lambda: str(uuid.uuid4()))


def _write_project_json(project_dir: Path, req: RunRequest, extra: Optional[Dict[str, Any]] = None) -> None:
    """`DataSyncService`는 project.json에서 이름을 읽으므로, 겸사겸사 출처도 기록해 둡니다."""
    meta = {
        "project_name": req.name or req.video.stem,
        "description": f"autoclip CLI가 {req.video}에서 생성함",
        "created_at": datetime.now().isoformat(),
        "source": {"video": str(req.video), "srt": str(req.srt) if req.srt else None, "via": "cli"},
        "video_category": req.category,
        **(extra or {}),
    }
    (project_dir / "project.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def _register_project(req: RunRequest, video_path: Path) -> None:
    """SQLite에 프로젝트 행을 만들어, 데스크톱 앱 홈에서 바로 보고 상세 페이지로 들어갈 수 있게 합니다."""
    from backend.core.database import SessionLocal, create_tables
    from backend.models.project import Project, ProjectStatus, ProjectType

    create_tables()
    db = SessionLocal()
    try:
        if db.query(Project).filter(Project.id == req.project_id).first():
            return
        try:
            ptype = ProjectType(req.category)
        except ValueError:
            ptype = ProjectType.DEFAULT if hasattr(ProjectType, "DEFAULT") else list(ProjectType)[0]
        thumbnail = None
        try:
            # 데스크톱 홈 카드에는 썸네일이 필요함; 업로드 흐름과 똑같이 ffmpeg로 한 프레임을 뽑아 base64로 변환
            from backend.utils.thumbnail_generator import generate_project_thumbnail
            thumbnail = generate_project_thumbnail(req.project_id, video_path)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"썸네일 생성 실패: {e}")
        project = Project(
            id=req.project_id,
            name=req.name or req.video.stem,
            description=f"autoclip CLI가 {req.video.name}에서 생성함",
            project_type=ptype,
            status=ProjectStatus.PROCESSING,
            video_path=str(video_path),
            thumbnail=thumbnail,
            processing_config={"source": "cli"},
            project_metadata={"source_url": None, "via": "cli", "original_video": str(req.video), "input_origin": "file"},
        )
        db.add(project)
        db.commit()
        try:
            from backend.services.diagnostics.source import record_input_origin
            record_input_origin(str(project.id), "file")
        except Exception:  # noqa: BLE001 - CLI import still proceeds if the diagnostics note cannot be written
            logger.warning("input origin was not recorded", exc_info=True)
    finally:
        db.close()


def _set_project_status(project_id: str, status: str, error: Optional[str] = None, error_code: Optional[str] = None) -> None:
    try:
        from backend.core.database import SessionLocal
        from backend.models.project import Project, ProjectStatus

        db = SessionLocal()
        try:
            p = db.query(Project).filter(Project.id == project_id).first()
            if not p:
                return
            p.status = ProjectStatus(status)
            p.updated_at = datetime.utcnow()
            if status == "completed":
                p.completed_at = datetime.utcnow()
            if error is not None:
                # Project 테이블에는 error_message 컬럼이 없고 CLI 경로는 Task 행도 만들지 않으므로 metadata에 기록하고,
                # ProjectService.latest_error_message가 이를 대체로 읽으므로 데스크톱 홈 / 상세 페이지에서도 원인을 그대로 볼 수 있음
                meta = dict(p.project_metadata or {})
                meta["last_error"] = error[:2000]
                if error_code:
                    meta["last_error_code"] = error_code
                p.project_metadata = meta
            db.commit()
        finally:
            db.close()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"프로젝트 상태 업데이트 실패: {e}")


def prepare_project(req: RunRequest, link: bool = True) -> Path:
    """
    CLI / MCP 프로젝트 생성 진입점: 먼저 1.5.7 게이트(content 경로)를 실행한 뒤 영상을 raw/에 넣습니다(place_video 참고).
    raw 안의 영상 경로를 반환합니다.
    """
    _resolve_inputs(req)
    from backend.services.studio import preflight
    # The pipeline only sees the SRT copied below (explicit --srt), so a stray input.srt next to the
    # source does not count; the content route always transcribes, whatever the global analysis mode.
    preflight.check(preflight.ResolvedInputs(req.video, req.srt, entry='content'))
    return _place_resolved(req, link)


def _resolve_inputs(req: RunRequest) -> None:
    req.video = req.video.expanduser().resolve()
    if not req.video.exists():
        raise FileNotFoundError(f"영상이 존재하지 않습니다: {req.video}")
    if req.srt:
        req.srt = req.srt.expanduser().resolve()
        if not req.srt.exists():
            raise FileNotFoundError(f"자막이 존재하지 않습니다: {req.srt}")


def place_video(req: RunRequest, link: bool = True) -> Path:
    """
    프로젝트 디렉터리를 만들고 영상을 raw/에 넣습니다(기본은 하드 링크, 실패하면 복사; `link=False`는 강제 복사). 게이트는 실행하지 않음:
    호출자(prepare_project, quick output)가 각자 프로젝트 생성 진입점에서 한 번 판단합니다( ).
    """
    _resolve_inputs(req)
    return _place_resolved(req, link)


def _place_resolved(req: RunRequest, link: bool) -> Path:
    from backend.core.path_utils import get_project_directory
    project_dir = get_project_directory(req.project_id)
    raw_dir = project_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / f"input{req.video.suffix.lower() or '.mp4'}"
    if not target.exists():
        linked = False
        if link:
            try:
                os.link(req.video, target)
                linked = True
            except OSError:
                linked = False
        if not linked:
            shutil.copy2(req.video, target)
    if req.srt:
        srt_target = raw_dir / "input.srt"
        if not srt_target.exists():
            shutil.copy2(req.srt, srt_target)
    _write_project_json(project_dir, req)
    if req.register_db:
        _register_project(req, target)
    return target


ProgressFn = Callable[[Dict[str, Any]], None]


def run_pipeline(req: RunRequest, video_in_raw: Path, on_progress: Optional[ProgressFn] = None) -> Dict[str, Any]:
    """전체 파이프라인을 동기 방식으로 실행합니다(블로킹). adapter의 결과 dict를 반환합니다(status: succeeded / failed)."""
    from backend.services.simple_progress import add_progress_listener, remove_progress_listener
    from backend.services.simple_pipeline_adapter import SimplePipelineAdapter

    import backend.pipeline.step3_scoring as step3
    # CLI에서 명시한 임계값이 설정 페이지보다 우선; 없으면 step3가 설정 페이지 / 기본값을 직접 읽도록 함
    step3.MIN_SCORE_OVERRIDE = float(req.min_score) if req.min_score is not None else None

    srt_in_raw = video_in_raw.parent / "input.srt"
    srt_arg = str(srt_in_raw) if srt_in_raw.exists() else ""

    listener = None
    if on_progress:
        def listener(payload: Dict[str, Any]) -> None:  # noqa: E306
            if payload.get("project_id") == req.project_id:
                on_progress(payload)
        add_progress_listener(listener)
    try:
        adapter = SimplePipelineAdapter(req.project_id, task_id=f"cli-{req.project_id[:8]}")
        result = asyncio.run(adapter.process_project_sync(str(video_in_raw), srt_arg))
    finally:
        if listener:
            remove_progress_listener(listener)

    if req.register_db:
        if result.get("status") == "succeeded":
            _set_project_status(req.project_id, "completed")
        else:
            _set_project_status(req.project_id, "failed", result.get("error"), result.get("error_code"))
    return result


# ---------------------------------------------------------------- results ---
def _load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def normalize_score(score: Any) -> Optional[int]:
    """파이프라인 점수에는 0–1 / 0–10 두 가지 기준이 있으므로 0–100 정수로 통일합니다(프런트엔드 ClipCard와 일치)."""
    if not isinstance(score, (int, float)):
        return None
    s = float(score)
    if s <= 1:
        s *= 100
    elif s <= 10:
        s *= 10
    return int(round(max(0, min(100, s))))


def summarize_project(project_id: str) -> Dict[str, Any]:
    """프로젝트 디렉터리에서 클립 / 컬렉션 / 파일 경로를 읽어 CLI --json과 MCP 반환에 제공합니다."""
    from backend.core.path_utils import get_projects_directory

    project_dir = get_projects_directory() / project_id
    if not project_dir.exists():
        raise FileNotFoundError(f"프로젝트가 존재하지 않습니다: {project_id}")
    meta_dir = project_dir / "metadata"
    out_dir = project_dir / "output"
    project_meta = _load_json(project_dir / "project.json", {})
    if not project_meta.get("project_name"):
        row = _db_projects().get(project_id)
        if row:
            project_meta["project_name"] = row.get("name")
    clips_meta: List[Dict[str, Any]] = _load_json(meta_dir / "clips_metadata.json", [])
    collections_meta: List[Dict[str, Any]] = _load_json(meta_dir / "collections_metadata.json", [])
    video_out = _load_json(out_dir / "step6_video_output.json", {})
    clip_paths: List[str] = video_out.get("clip_paths", []) or []
    collection_paths: List[str] = video_out.get("collection_paths", []) or []

    def find_path(prefix: str, pool: List[str]) -> Optional[str]:
        for p in pool:
            if Path(p).name.startswith(prefix):
                return p
        return None

    clips = []
    for c in clips_meta:
        cid = str(c.get("id"))
        clips.append({
            "id": cid,
            "title": c.get("generated_title") or c.get("title") or c.get("outline"),
            "outline": c.get("outline"),
            "start_time": c.get("start_time"),
            "end_time": c.get("end_time"),
            "score": c.get("final_score"),
            "score_100": normalize_score(c.get("final_score")),
            "reason": c.get("recommend_reason"),
            "file": find_path(f"{cid}_", clip_paths),
        })
    clips.sort(key=lambda x: -(x["score_100"] or 0))
    collections = []
    for col in collections_meta:
        title = col.get("collection_title") or ""
        collections.append({
            "id": str(col.get("id")),
            "title": title,
            "summary": col.get("collection_summary"),
            "clip_ids": [str(x) for x in col.get("clip_ids", [])],
            "file": next((p for p in collection_paths if title and title[:12] in Path(p).name), None),
        })
    return {
        "project_id": project_id,
        "name": project_meta.get("project_name") or project_id[:8],
        "project_dir": str(project_dir),
        "clips_dir": str(out_dir / "clips"),
        "collections_dir": str(out_dir / "collections"),
        "clips": clips,
        "collections": collections,
        "counts": {"clips": len(clips), "collections": len(collections)},
        "source": project_meta.get("source"),
    }


def _db_projects() -> Dict[str, Dict[str, Any]]:
    """SQLite의 프로젝트(데스크톱 앱이 만든 프로젝트에는 project.json이 없고 이름 / 상태가 여기에 있음). 읽지 못하면 빈 값을 반환합니다."""
    try:
        from backend.core.database import SessionLocal
        from backend.models.project import Project

        db = SessionLocal()
        try:
            rows = db.query(Project).all()
            out = {}
            for p in rows:
                status = p.status.value if hasattr(p.status, "value") else str(p.status or "")
                out[p.id] = {"name": p.name, "status": status.lower(), "video_path": p.video_path,
                             "clips": len(getattr(p, "clips", []) or [])}
            return out
        finally:
            db.close()
    except Exception as e:  # noqa: BLE001
        logger.debug(f"데이터베이스 프로젝트 읽기 실패: {e}")
        return {}


def list_projects(limit: int = 50) -> List[Dict[str, Any]]:
    """데이터 디렉터리 아래의 프로젝트(수정 시간 역순). 이름 / 상태는 SQLite를 우선하고 그다음 파일을 봅니다."""
    from backend.core.path_utils import get_projects_directory

    db_rows = _db_projects()
    items = []
    for d in get_projects_directory().iterdir():
        if not d.is_dir():
            continue
        meta = _load_json(d / "project.json", {})
        clips = _load_json(d / "metadata" / "clips_metadata.json", [])
        video_out = _load_json(d / "output" / "step6_video_output.json", {})
        fs_status = "completed" if video_out.get("clip_paths") else ("processed" if clips else "pending")
        row = db_rows.get(d.name, {})
        items.append({
            "project_id": d.name,
            "name": meta.get("project_name") or row.get("name") or d.name[:8],
            "status": row.get("status") or fs_status,
            "clips": len(clips) or row.get("clips", 0),
            "updated_at": datetime.fromtimestamp(d.stat().st_mtime).isoformat(timespec="seconds"),
            "via": (meta.get("source") or {}).get("via") if isinstance(meta.get("source"), dict) else None,
        })
    items.sort(key=lambda x: x["updated_at"], reverse=True)
    return items[:limit]


# ---------------------------------------------------------------- doctor ---
def _ffmpeg_has_libass(ffmpeg_bin: str) -> bool:
    """Return True when the ffmpeg binary has libass (subtitles/ass filter) compiled in."""
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        return bool(re.search(r"\b(?:subtitles|ass)\b", out))
    except Exception:  # noqa: BLE001
        return False


def environment_report() -> Dict[str, Any]:
    """ffmpeg / whisper 런타임 / LLM 설정 / 데이터 디렉터리 개요. `autoclip doctor`와 MCP에서 사용합니다."""
    from backend.core.path_utils import get_data_directory
    from backend.services import whisper_runtime

    report: Dict[str, Any] = {"data_dir": str(get_data_directory()), "python": sys.version.split()[0]}
    try:
        from backend.utils.ffmpeg_utils import get_ffmpeg_path
        ff = get_ffmpeg_path()
        exists = bool(ff and (Path(ff).exists() or shutil.which(ff)))
        if not exists:
            report["ffmpeg"] = {"ok": False, "path": ff, "libass": False, "error": "ffmpeg 를 찾지 못함"}
        else:
            has_libass = _ffmpeg_has_libass(ff)
            if has_libass:
                report["ffmpeg"] = {"ok": True, "path": ff, "libass": True}
            else:
                report["ffmpeg"] = {
                    "ok": False,
                    "path": ff,
                    "libass": False,
                    "error": (
                        f"{ff}에 libass(subtitles/ass 필터)가 없어 자막을 영상에 입힐 수 없습니다."
                        "macOS에서는 정적 FFmpeg가 내장된 AutoClip 데스크톱 버전을 내려받거나 다음을 실행하세요: "
                        "brew install homebrew-ffmpeg/ffmpeg/ffmpeg --with-libass"
                    ),
                }
    except Exception as e:  # noqa: BLE001
        report["ffmpeg"] = {"ok": False, "libass": False, "error": str(e)}
    try:
        st = whisper_runtime.get_status()
        report["whisper"] = {"ok": st.get("status") == "installed", "status": st.get("status"), "models_dir": str(whisper_runtime.get_models_dir())}
    except Exception as e:  # noqa: BLE001
        report["whisper"] = {"ok": False, "error": str(e)}
    report["llm"] = check_llm_connection()
    try:
        # Same visual check as the app's readiness (capability=auto resolves like the pipeline).
        from backend.services import ai_model_settings as ai_models
        from backend.services.studio.readiness import _visual
        report["visual"] = _visual(ai_models.for_editing())
    except Exception as e:  # noqa: BLE001
        report["visual"] = {"ok": False, "error": type(e).__name__}
    return report


def as_dict(obj: Any) -> Dict[str, Any]:
    return asdict(obj) if hasattr(obj, "__dataclass_fields__") else dict(obj)
