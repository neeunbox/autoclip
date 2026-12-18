"""Core MCP tools: version, zero-key prepare/render, recordings scan, quick output, and legacy clip jobs."""
from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend import __version__
from backend.services.local_runner import LLMOverride, RunRequest

try:  # mcp 2.x
    from mcp.server.mcpserver import Context  # type: ignore
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import Context  # type: ignore

logger = logging.getLogger("backend.mcp_server")


def _mcp():
    from backend import mcp_server

    return mcp_server


def get_version() -> Dict[str, Any]:
    return {"version": __version__}


def prepare_media_tool(
    source: str,
    name: Optional[str] = None,
    srt_path: Optional[str] = None,
    browser: Optional[str] = None,
    transcribe: bool = True,
    extract_keyframes: bool = False,
) -> Dict[str, Any]:
    from backend.services import zero_key_pipeline

    try:
        return zero_key_pipeline.prepare_media(
            source,
            name=name,
            srt_path=srt_path,
            browser=browser,
            transcribe=transcribe,
            extract_keyframes=extract_keyframes,
        )
    except (ValueError, FileNotFoundError) as error:
        return {"ok": False, "error_code": "invalid_input", "error": str(error), "llm_calls": 0}
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "error_code": "failed", "error": str(error), "llm_calls": 0}


def render_from_plan_tool(
    project_id: str,
    clips: List[Dict[str, Any]],
    platforms: Optional[List[str]] = None,
    template: Optional[str] = None,
    subtitles: bool = True,
    brand_outro: bool = False,
    export_kits: bool = True,
    portrait_layout: str = "auto",
) -> Dict[str, Any]:
    from backend.services import zero_key_pipeline

    try:
        return zero_key_pipeline.render_from_plan(
            project_id,
            {
                "clips": clips,
                "platforms": platforms or ["douyin"],
                "template": template,
                "subtitles": subtitles,
                "brand_outro": brand_outro,
                "portrait_layout": portrait_layout,
            },
            export_kits=export_kits,
        )
    except (ValueError, FileNotFoundError) as error:
        return {"ok": False, "error_code": "invalid_input", "error": str(error), "llm_calls": 0}
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "error_code": "failed", "error": str(error), "llm_calls": 0}


def list_recordings(
    directory: Optional[str] = None,
    limit: int = 10,
    since_hours: Optional[float] = None,
) -> Dict[str, Any]:
    from datetime import datetime, timezone

    video_exts = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".flv"}
    candidates: List[Path] = []
    if directory and directory.strip():
        candidates.append(Path(directory).expanduser())
    else:
        try:
            from backend.services.obs import settings as obs_settings

            obs_dir = (obs_settings.read() or {}).get("directory")
            if isinstance(obs_dir, str) and obs_dir.strip():
                candidates.append(Path(obs_dir).expanduser())
        except Exception:  # noqa: BLE001
            pass
        home = Path.home()
        candidates.extend([home / "Movies", home / "Videos"])

    target_dir: Optional[Path] = None
    for cand in candidates:
        try:
            resolved = cand.resolve()
            if resolved.is_dir():
                target_dir = resolved
                break
        except OSError:
            continue

    if target_dir is None:
        return {
            "ok": False,
            "error_code": "invalid_input",
            "error": "사용 가능한 화면 녹화 디렉터리를 찾지 못했습니다. directory 인자를 명시적으로 전달하세요(예: OBS 설정의 녹화 경로).",
            "recordings": [],
        }

    cap = max(1, min(int(limit or 10), 50))
    now_ts = time.time()
    cutoff_ts = now_ts - float(since_hours) * 3600.0 if since_hours is not None else None
    found: List[tuple[float, Dict[str, Any]]] = []
    try:
        for entry in target_dir.iterdir():
            if not entry.is_file() or entry.suffix.lower() not in video_exts:
                continue
            stat = entry.stat()
            if cutoff_ts is not None and stat.st_mtime < cutoff_ts:
                continue
            found.append(
                (
                    stat.st_mtime,
                    {
                        "name": entry.name,
                        "path": str(entry.resolve()),
                        "size_mb": round(stat.st_size / (1024 * 1024), 2),
                        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                        "age_hours": round(max(0.0, (now_ts - stat.st_mtime) / 3600.0), 2),
                    },
                )
            )
    except OSError as error:
        return {"ok": False, "error_code": "failed", "error": str(error), "recordings": []}

    found.sort(key=lambda pair: pair[0], reverse=True)
    return {
        "ok": True,
        "directory": str(target_dir),
        "count": len(found[:cap]),
        "recordings": [item for _, item in found[:cap]],
    }


def start_quick_output(
    source: str,
    platforms: Optional[List[str]] = None,
    name: Optional[str] = None,
    srt_path: Optional[str] = None,
    instruction: str = "",
    browser: Optional[str] = None,
    portrait_style: str = "auto",
    template: Optional[str] = None,
    goal: str = "auto",
    replay_source: Optional[str] = None,
    max_clips: Optional[int] = None,
    start_sec: Optional[float] = None,
    end_sec: Optional[float] = None,
    portrait_layout: str = "auto",
) -> Dict[str, Any]:
    from backend.services import mcp_jobs
    from backend.services import quick_output_runner as quick
    from backend.services.studio.template_choice import style_for_request

    try:
        project_id = quick.start(
            source,
            platforms or ["douyin"],
            name=name,
            srt_path=srt_path,
            instruction=instruction,
            browser=browser,
            portrait_style=portrait_style,
            template=template,
            goal=goal,
            replay_source=replay_source,
            max_clips=max_clips,
            start_sec=start_sec,
            end_sec=end_sec,
            portrait_layout=portrait_layout,
        )
    except quick.StyleDisabled as error:
        return {
            "ok": False,
            "error_code": "disabled",
            "error": str(error),
            **mcp_jobs.progress_fields(status="failed"),
        }
    except (ValueError, FileNotFoundError) as error:
        return {
            "ok": False,
            "error_code": "invalid_input",
            "error": str(error),
            **mcp_jobs.progress_fields(status="failed"),
        }
    mcp_jobs.write_job(project_id, status="running", progress=0, stage="screening", kind="quick", error_code="none")
    record = mcp_jobs.read_job(project_id) or {}
    return {
        "ok": True,
        "version": __version__,
        "project_id": project_id,
        **style_for_request(template),
        **mcp_jobs.progress_fields(status="running", progress=0, stage="screening", started_at=record.get("started_at")),
    }


def get_quick_output_status(project_id: str, export_kits: bool = False) -> Dict[str, Any]:
    from backend.services import mcp_jobs
    from backend.services import quick_output_runner as quick

    if not mcp_jobs.valid_id(project_id):
        return mcp_jobs.lookup(project_id)
    try:
        result = quick.status(project_id, export_kits=export_kits)
    except FileNotFoundError:
        return mcp_jobs.lookup(project_id)
    except ValueError as error:
        return {
            "ok": False,
            "project_id": project_id,
            "error_code": "invalid_input",
            "error": str(error),
            **mcp_jobs.progress_fields(status="unknown"),
        }
    view = mcp_jobs.progress_fields(
        status=result.get("status") or "unknown",
        progress=result.get("progress"),
        stage=result.get("stage") or result.get("phase"),
    )
    view.update(result)
    return {"ok": result.get("status") not in ("failed", "unknown", "interrupted", "cancelled"), **view}


def _job_update(project_id: str, **fields: Any) -> None:
    m = _mcp()
    with m._jobs_lock:
        m._jobs.setdefault(project_id, {})
        m._jobs[project_id].update(fields)
        snapshot = dict(m._jobs[project_id])
    from backend.services import mcp_jobs

    mcp_jobs.write_job(
        project_id,
        status=snapshot.get("status"),
        progress=snapshot.get("percent", snapshot.get("progress")),
        stage=snapshot.get("stage"),
        kind=snapshot.get("kind") or "clip",
        result=snapshot.get("result"),
        error_code=snapshot.get("error_code"),
    )


def _run_job(req: RunRequest, override: LLMOverride, link: bool) -> Dict[str, Any]:
    """블로킹 실행. 스레드 안에서 호출한다."""
    from backend.services.local_runner import configure_llm, prepare_project, run_pipeline, summarize_project
    from backend.services.studio.preflight import SourceRejected
    from backend.services.studio.readiness import TranscriptionNotReady

    m = _mcp()
    with m._pipeline_lock:
        try:
            info = configure_llm(override)
            video_in_raw = prepare_project(req, link=link)
            m._job_update(req.project_id, status="running", llm=info, percent=0, stage="INGEST", message="开始")

            def on_progress(p: Dict[str, Any]) -> None:
                m._job_update(
                    req.project_id, percent=p.get("percent", 0), stage=p.get("stage"), message=p.get("message")
                )

            result = run_pipeline(req, video_in_raw, on_progress=on_progress)
            if result.get("status") != "succeeded":
                from backend.services.mcp_telemetry import normalize_error

                m._job_update(
                    req.project_id,
                    status="failed",
                    error_code=normalize_error(result.get("error_code"), ok=False),
                    error=result.get("error") or "처리 실패",
                )
                return m._jobs[req.project_id]
            summary = summarize_project(req.project_id)
            m._job_update(
                req.project_id,
                status="completed",
                percent=100,
                stage="DONE",
                message="完成",
                error_code="none",
                result=summary,
            )
            return m._jobs[req.project_id]
        except SourceRejected as e:
            m._job_update(req.project_id, status="failed", error_code=e.code, error=str(e)[:500])
            return m._jobs[req.project_id]
        except TranscriptionNotReady as e:
            m._job_update(req.project_id, status="failed", error_code="invalid_input", error=str(e)[:500])
            return m._jobs[req.project_id]
        except Exception as e:  # noqa: BLE001
            logger.exception("MCP 작업 실패")
            m._job_update(req.project_id, status="failed", error_code="failed", error=str(e)[:500])
            return m._jobs[req.project_id]


def _make_request(
    video_path: str, srt_path: Optional[str], name: Optional[str], category: str, min_score: Optional[float]
) -> RunRequest:
    return RunRequest(
        video=Path(video_path),
        srt=Path(srt_path) if srt_path else None,
        name=name,
        category=category or "default",
        min_score=min_score,
    )


def _env_api_key() -> Optional[str]:
    raw = (os.getenv("AUTOCLIP_API_KEY") or "").strip()
    if not raw or (raw.startswith("${") and raw.endswith("}")):
        return None
    return raw


def _make_override(provider: Optional[str], model: Optional[str], base_url: Optional[str]) -> LLMOverride:
    return LLMOverride(provider=provider, model=model, base_url=base_url, api_key=_mcp()._env_api_key())


async def clip_video(
    video_path: str,
    ctx: Context,
    srt_path: Optional[str] = None,
    name: Optional[str] = None,
    category: str = "default",
    min_score: Optional[float] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    m = _mcp()
    req = m._make_request(video_path, srt_path, name, category, min_score)
    override = m._make_override(provider, model, base_url)
    m._job_update(req.project_id, status="queued", percent=0, video=str(req.video))

    task = asyncio.create_task(asyncio.to_thread(m._run_job, req, override, True))
    last_percent = -1
    while not task.done():
        await asyncio.sleep(1.0)
        job = m._jobs.get(req.project_id, {})
        pct = int(job.get("percent") or 0)
        if pct != last_percent:
            last_percent = pct
            try:
                await ctx.report_progress(pct, 100, f"{job.get('stage', '')} {job.get('message', '')}".strip())
            except Exception:  # noqa: BLE001
                pass
    job = task.result()
    if job.get("status") != "completed":
        return {
            "ok": False,
            "project_id": req.project_id,
            "error_code": job.get("error_code") or "failed",
            "error": job.get("error", "처리 실패"),
        }
    return {"ok": True, **job["result"], "llm": job.get("llm")}


def start_clip_job(
    video_path: str,
    srt_path: Optional[str] = None,
    name: Optional[str] = None,
    category: str = "default",
    min_score: Optional[float] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    from backend.services import mcp_jobs

    m = _mcp()
    req = m._make_request(video_path, srt_path, name, category, min_score)
    if not req.video.expanduser().exists():
        return {
            "ok": False,
            "error_code": "invalid_input",
            "error": f"영상이 없음: {req.video}",
            **mcp_jobs.progress_fields(status="failed"),
        }
    override = m._make_override(provider, model, base_url)
    m._job_update(req.project_id, status="queued", percent=0, stage="queued", video=str(req.video))
    record = mcp_jobs.read_job(req.project_id) or {}
    t = threading.Thread(
        target=m._run_job, args=(req, override, True), daemon=True, name=f"autoclip-{req.project_id[:8]}"
    )
    t.start()
    return {
        "ok": True,
        "project_id": req.project_id,
        "hint": "get_job_status로 폴링하세요. 간격은 poll_after_sec를 참고하세요.",
        **mcp_jobs.progress_fields(status="queued", progress=0, stage="queued", started_at=record.get("started_at")),
    }


def get_job_status(project_id: str) -> Dict[str, Any]:
    from backend.services import mcp_jobs

    return mcp_jobs.lookup(project_id)


def get_project(project_id: str) -> Dict[str, Any]:
    from backend.services.local_runner import summarize_project

    try:
        return {"ok": True, **summarize_project(project_id)}
    except FileNotFoundError as e:
        return {"ok": False, "error": str(e)}


def list_projects(limit: int = 20) -> List[Dict[str, Any]]:
    from backend.services.local_runner import list_projects as _list

    return _list(limit=limit)


def list_providers() -> Dict[str, Any]:
    from backend.core.llm_manager import get_llm_manager
    from backend.core.local_presets import presets_as_dicts

    return {
        "current": get_llm_manager().get_current_provider_info(),
        "cloud": [
            "dashscope",
            "openai",
            "gemini",
            "deepseek",
            "seed",
            "kimi",
            "glm",
            "grok",
            "infistar",
            "api88",
            "apimart",
            "cometapi",
            "novita",
        ],
        "local_presets": presets_as_dicts(),
    }


def register_core_tools(server: Any) -> None:
    server.tool(name="get_version", description="AutoClip CLI / MCP의 버전 번호를 읽어 동료의 테스트 환경과 대조합니다.")(get_version)
    server.tool(
        name="prepare_media",
        description="API Key 불필요 전처리(LLM을 전혀 호출하지 않음): 로컬 영상 또는 HTTPS YouTube/Bilibili 링크를 가져와 로컬 전사를 수행하고 project_id, 영상 길이, srt_path, 자막 구간을 반환합니다. 현재 Agent가 자신의 구독 한도로 하이라이트를 분석한 뒤 render_from_plan을 호출해 영상을 만들 수 있게 합니다.",
    )(prepare_media_tool)
    server.tool(
        name="render_from_plan",
        description="API Key 불필요 영상 제작(LLM을 전혀 호출하지 않음): 현재 Agent가 만든 clips 클립 계획(각 항목에 title, start, end 또는 scenes, 선택 항목으로 hook/cover_title/caption/tags 포함)을 받아 platforms와 template에 따라 영상, 기본 레이아웃 커버, ZIP 게시 패키지를 로컬에서 렌더링합니다. portrait_layout(auto/crop/blur): blur는 전체 화면을 보존하므로 화면 녹화, PPT, 차트에 적합합니다.",
    )(render_from_plan_tool)
    server.tool(
        name="list_recordings",
        description="로컬 OBS 녹화 또는 지정한 디렉터리의 영상 파일을 읽기 전용으로 스캔해, 수정 시각 역순으로 절대 경로, 크기, 길이 단서를 반환합니다. 「어젯밤 OBS 녹화 스캔」 같은 한 문장 요청에 적합합니다.",
    )(list_recordings)
    server.tool(
        name="start_quick_output",
        description="원클릭 영상 제작: 로컬 영상 또는 HTTPS YouTube / Bilibili 링크를 platforms에 맞춰 영상, 커버, 게시 문구로 자동 제작합니다. goal(auto/content/highlight/promo), replay_source(obs/twitch_file 등 게임 방송 녹화 소스), max_clips(1-20개 상한), start_sec/end_sec(매우 긴 녹화의 시간 구간), portrait_layout(auto/crop/blur), template(editorial/street/news/cinema/classic 및 클라우드에서 설치한 템플릿, mcp_v2_tools를 켜야 함)을 지원합니다. 즉시 project_id를 반환하며, 이후 get_quick_output_status로 조회합니다.",
    )(start_quick_output)
    server.tool(
        name="get_quick_output_status",
        description="원클릭 영상 제작 상태를 조회합니다. progress, stage, eta, poll_after_sec와 플랫폼별 영상, 커버, 문구를 반환합니다. 완료 후 export_kits=true로 게시 패키지 ZIP 경로를 받으세요. 찾을 수 없는 작업은 unknown, 프로세스가 없으면 interrupted입니다. 이 도구는 모델을 호출하거나 제작을 시작하지 않습니다.",
    )(get_quick_output_status)
    server.tool(
        name="clip_video",
        description=(
            "로컬 영상 하나를 하이라이트 클립으로 자릅니다(동기 방식, 수 분에서 수십 분 소요되며 그동안 진행률을 보냅니다). "
            "클립 목록(제목 / 시작·종료 시간 / 점수 / mp4 경로)과 모음집을 반환합니다. "
            "provider는 dashscope / openai / gemini / deepseek / seed / kimi / glm / grok / infistar / api88 / apimart / ollama / lmstudio 중에서 선택할 수 있으며, 비워 두면 데스크톱 앱에 설정된 모델을 사용합니다."
        ),
    )(clip_video)
    server.tool(
        name="start_clip_job",
        description="백그라운드에서 영상 제작을 시작하고 즉시 project_id를 반환합니다. 이후 get_job_status로 진행률과 결과를 폴링하세요. 클라이언트가 도구 호출 한 번에 타임아웃 제한을 두는 경우에 적합합니다.",
    )(start_clip_job)
    server.tool(
        name="get_job_status",
        description="start_clip_job으로 시작한 작업을 조회합니다. progress, stage, eta, poll_after_sec를 반환합니다. 기록이 없으면 unknown, 작업 프로세스가 없으면 interrupted이며, 찾을 수 없는 프로젝트를 completed로 보고하지 않습니다.",
    )(get_job_status)
    server.tool(
        name="get_project",
        description="처리가 끝난 프로젝트의 클립(제목 / 시간 / 점수 / 파일), 모음집, 출력 디렉터리를 읽습니다.",
    )(get_project)
    server.tool(name="list_projects", description="최근 AutoClip 프로젝트를 나열합니다(데스크톱 앱과 데이터 디렉터리를 공유).")(list_projects)
    server.tool(
        name="list_providers",
        description="사용 가능한 모델 제공자와 로컬 프리셋(ollama / lmstudio의 기본 주소와 모델), 그리고 현재 사용 중인 설정을 반환합니다.",
    )(list_providers)
