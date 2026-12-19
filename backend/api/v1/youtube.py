"""YouTube parse and download API routes."""

import asyncio
from contextlib import contextmanager
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Optional

from fastapi import APIRouter, Form, HTTPException
import yt_dlp

from ...core import config as _core_config


def get_data_directory() -> Path:
    return _core_config.get_data_directory()
from ...utils.ffmpeg_utils import ytdlp_ffmpeg_options
from .async_task_manager import (
    LinkDownloadRequest as YouTubeDownloadRequest,
    LinkDownloadTask as YouTubeDownloadTask,
    create_download_project,
    finalize_downloaded_project,
    save_project_download_progress,
)

logger = logging.getLogger(__name__)
router = APIRouter()
download_tasks: dict = {}

DEFAULT_SUBTITLE_LANGS = ["zh-Hans", "zh", "en"]
DOWNLOAD_PROGRESS_START = 30.0
DOWNLOAD_PROGRESS_END = 60.0
_WHISPER_FALLBACK_ERR = "로컬 Whisper가 자막을 만들지 못했습니다. 「설정 → 기본 모델 → 음성을 자막으로」에서 모델이 다운로드되었는지 확인하고, 영상에 재생 가능한 오디오 트랙이 있는지 확인하세요."


def get_subtitle_langs() -> list:
    raw = os.getenv("AUTOCLIP_YT_SUBTITLE_LANGS", "")
    return [s.strip() for s in raw.split(",") if s.strip()] or list(
        DEFAULT_SUBTITLE_LANGS
    )


def _clean_yt_env(env: dict) -> dict:
    for k in list(env.keys()):
        if k.upper().startswith(("YT_DLP", "YTDL", "YOUTUBE_DL", "YOUTUBEDL")):
            env.pop(k, None)
    return env


@contextmanager
def sanitized_yt_env():
    orig = os.environ.copy()
    try:
        _clean_yt_env(os.environ)
        yield
    finally:
        os.environ.clear()
        os.environ.update(orig)


def _apply_yt_opts(
    opts: dict, browser: Optional[str], client: Optional[str] = None
) -> dict:
    if browser:
        opts["cookiesfrombrowser"] = (browser.lower(),)
    yt_client = (client or os.getenv("AUTOCLIP_YT_CLIENT", "")).strip().lower()
    if yt_client in {"android", "ios", "tv"}:
        opts.setdefault("extractor_args", {}).setdefault("youtube", {}).setdefault(
            "player_client", []
        ).append(yt_client)
    return opts


@router.post("/parse")
async def parse_youtube_video(
    url: str = Form(...),
    browser: Optional[str] = Form(None),
    client: Optional[str] = Form(None),
):
    try:
        if "youtube.com" not in url and "youtu.be" not in url:
            raise HTTPException(status_code=400, detail="유효하지 않은 YouTube 영상 링크입니다")

        def extract_sync():
            cmd = [
                sys.executable,
                "-m",
                "yt_dlp",
                "--ignore-config",
                "--no-warnings",
                "--no-playlist",
                "--dump-json",
                "--skip-download",
                "--no-cache-dir",
            ]
            if browser:
                cmd.extend(["--cookies-from-browser", browser.lower()])
            yt_client = (client or os.getenv("AUTOCLIP_YT_CLIENT", "")).strip().lower()
            if yt_client in {"android", "ios", "tv"}:
                cmd.extend(["--extractor-args", f"youtube:player_client={yt_client}"])
            cmd.append(url)
            from backend.services import ytdlp_runtime

            env = ytdlp_runtime.subprocess_env(_clean_yt_env(os.environ.copy()))
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=60,
                cwd=str(get_data_directory()),
                env=env,
            )
            if res.returncode != 0:
                raise RuntimeError(f"yt-dlp failed: {res.stderr or res.stdout}")
            return json.loads(res.stdout)

        info = await asyncio.get_running_loop().run_in_executor(None, extract_sync)
        return {
            "success": True,
            "video_info": {
                "title": info.get("title", "Unknown"),
                "description": info.get("description", ""),
                "duration": info.get("duration", 0) or 0,
                "uploader": info.get("uploader", "Unknown"),
                "upload_date": info.get("upload_date", ""),
                "view_count": info.get("view_count", 0),
                "like_count": info.get("like_count", 0),
                "thumbnail": info.get("thumbnail", ""),
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("YouTube 영상 분석 실패: %s", exc)
        raise HTTPException(status_code=500, detail=f"분석 실패: {exc}")


@router.post("/download")
async def create_youtube_download_task(request: YouTubeDownloadRequest):
    try:
        opts = _apply_yt_opts(
            {
                "quiet": True,
                "socket_timeout": 30,
                "retries": 2,
                "extractor_retries": 2,
                "no_warnings": True,
                "ignoreconfig": True,
                "noplaylist": True,
                "config_locations": [],
                "cachedir": False,
            },
            request.browser,
        )

        def extract_sync():
            with sanitized_yt_env(), yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(request.url, download=False)

        info = await asyncio.get_running_loop().run_in_executor(None, extract_sync)
        thumb_url = info.get("thumbnail", "")
        return await create_download_project(
            request,
            source_label="YouTube",
            info_key="youtube_info",
            info_payload={
                "url": request.url,
                "browser": request.browser,
                "title": info.get("title", "Unknown"),
                "uploader": info.get("uploader", "Unknown"),
                "duration": info.get("duration", 0),
                "view_count": info.get("view_count", 0),
                "thumbnail_url": thumb_url,
            },
            thumbnail_url=thumb_url,
            task_cls=YouTubeDownloadTask,
            tasks_store=download_tasks,
            task_prefix="youtube_download",
            worker_coro=process_youtube_download_task,
        )
    except Exception as exc:
        logger.error("YouTube 다운로드 작업 생성 실패: %s", exc)
        raise HTTPException(status_code=500, detail=f"작업 생성 실패: {exc}")


@router.get("/tasks/{task_id}")
async def get_youtube_task_status(task_id: str):
    if task_id not in download_tasks:
        raise HTTPException(status_code=404, detail="작업이 존재하지 않습니다")
    return download_tasks[task_id]


@router.get("/tasks")
async def get_all_youtube_tasks():
    return list(download_tasks.values())


async def update_project_download_progress(
    project_id: str, progress: float, message: str
):
    save_project_download_progress(project_id, progress, message)


def make_download_progress_hook(
    project_id: str, task_id: str, min_interval: float = 1.0
):
    state = {"last_write": 0.0, "last_value": DOWNLOAD_PROGRESS_START}

    def hook(d):
        if d.get("status") != "downloading":
            return
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if not total:
            return
        fraction = max(0.0, min(1.0, (d.get("downloaded_bytes") or 0) / total))
        value = round(
            DOWNLOAD_PROGRESS_START
            + fraction * (DOWNLOAD_PROGRESS_END - DOWNLOAD_PROGRESS_START - 1),
            1,
        )
        now = time.monotonic()
        if value <= state["last_value"] or now - state["last_write"] < min_interval:
            return
        state["last_value"], state["last_write"] = value, now
        task = download_tasks.get(task_id)
        if task is not None:
            task.progress = value
        save_project_download_progress(
            project_id, value, f"영상을 다운로드하는 중... {int(fraction * 100)}%"
        )

    return hook


async def process_youtube_download_task(
    task_id: str, request: YouTubeDownloadRequest, project_id: str
):
    try:
        download_tasks[task_id].status = "processing"
        download_tasks[task_id].progress = 10.0
        await update_project_download_progress(project_id, 10.0, "영상 정보를 가져오는 중...")

        temp_root = get_data_directory() / "temp"
        temp_root.mkdir(parents=True, exist_ok=True)
        download_dir = Path(tempfile.mkdtemp(prefix="youtube-", dir=temp_root))
        await update_project_download_progress(project_id, 30.0, "영상을 다운로드하는 중...")

        ydl_opts = _apply_yt_opts(
            {
                "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                'merge_output_format': 'mp4',
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": get_subtitle_langs(),
                "subtitlesformat": "srt",
                "outtmpl": str(download_dir / "%(title)s.%(ext)s"),
                "noplaylist": True,
                "quiet": True,
                "no_warnings": False,
                "ignoreconfig": True,
                "config_locations": [],
                "cachedir": False,
                "progress_hooks": [make_download_progress_hook(project_id, task_id)],
                **ytdlp_ffmpeg_options(),
            },
            request.browser,
        )

        def download_sync():
            from backend.utils.download_recovery import download_with_recovery

            return download_with_recovery(request.url, ydl_opts)

        await asyncio.get_running_loop().run_in_executor(None, download_sync)
        videos = [
            p for ext in ("*.mp4", "*.mkv", "*.webm")
            for p in sorted(download_dir.glob(ext), key=lambda f: f.stat().st_mtime, reverse=True)
            if not p.name.endswith(".part") and ".f" not in p.stem.split(".")[-1:]
        ]
        if not videos:
            raise RuntimeError("다운로드한 영상 파일을 찾을 수 없습니다")
        video_path = str(videos[0])
        subs = list(download_dir.glob("*.srt"))
        subtitle_path: Optional[str] = str(subs[0]) if subs else ""
        subtitle_error: Optional[str] = None

        download_tasks[task_id].progress = 80.0
        await update_project_download_progress(
            project_id, 60.0, "영상 다운로드 완료, 자막 처리 중..."
        )
        if not subtitle_path:
            await update_project_download_progress(
                project_id, 70.0, "Whisper로 자막 생성 중..."
            )
            try:
                from ...utils.speech_recognizer import (
                    SpeechRecognitionError,
                    generate_subtitle_for_video,
                )

                subtitle_path = str(
                    await asyncio.to_thread(
                        generate_subtitle_for_video,
                        Path(video_path),
                        language="auto",
                        model=None,
                    )
                )
                await update_project_download_progress(
                    project_id, 90.0, "자막 생성 완료, 처리 준비 중..."
                )
            except SpeechRecognitionError as exc:
                whisper_err = str(exc)
                try:
                    subtitle_path = (
                        await _try_youtube_subtitle_strategies(
                            request.url, download_dir, request.browser
                        )
                        or None
                    )
                except Exception:
                    subtitle_path = None
                if not subtitle_path:
                    subtitle_error = whisper_err
            except Exception:
                subtitle_path, subtitle_error = None, _WHISPER_FALLBACK_ERR

        await finalize_downloaded_project(
            project_id=project_id,
            task_id=task_id,
            tasks_store=download_tasks,
            source_label="YouTube",
            title_label=request.project_name,
            info_key="youtube_info",
            info_payload={
                "title": request.project_name,
                "uploader": "YouTube",
                "duration": 0,
                "view_count": 0,
                "like_count": 0,
            },
            video_path=video_path,
            subtitle_path=subtitle_path,
            subtitle_error=subtitle_error,
            progress_cb=update_project_download_progress,
            swallow_db_error=True,
        )
    except Exception as exc:
        logger.error("다운로드 작업 처리 실패: %s", exc)
        task = download_tasks[task_id]
        task.status, task.error_message, task.progress = "failed", str(exc), 0.0
        task.updated_at = datetime.now().isoformat()
        try:
            from ...core.database import SessionLocal
            from ...schemas.project import ProjectStatus
            from ...services.download_progress import save_processing_config
            from ...services.project_service import ProjectService

            db = SessionLocal()
            try:
                proj = ProjectService(db).get(project_id)
                if proj and proj.status == ProjectStatus.PENDING:
                    proj.status = ProjectStatus.FAILED
                    save_processing_config(proj, {"error_message": f"다운로드 실패: {exc}"})
                    db.commit()
            finally:
                db.close()
        except Exception as inner:
            logger.error("프로젝트 %s 실패 상태 표시 중 오류: %s", project_id, inner)


async def _run_sub_dl(url: str, opts: dict) -> None:
    def _dl():
        with sanitized_yt_env(), yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.download([url])

    await asyncio.get_running_loop().run_in_executor(None, _dl)


async def _try_youtube_subtitle_strategies(
    url: str, download_dir: Path, browser: Optional[str] = None
) -> str:
    for fn in (
        _try_download_with_different_formats,
        _try_download_with_different_langs,
    ):
        try:
            res = await fn(url, download_dir, browser)
            if res:
                return res
        except Exception:
            continue
    return ""


async def _try_download_with_different_formats(
    url: str, download_dir: Path, browser: Optional[str] = None
) -> str:
    for fmt in ("srt", "vtt", "json3"):
        try:
            opts = _apply_yt_opts(
                {
                    "skip_download": True,
                    "writesubtitles": True,
                    "writeautomaticsub": True,
                    "subtitleslangs": get_subtitle_langs(),
                    "subtitlesformat": fmt,
                    "outtmpl": str(download_dir / "subtitle_%(title)s.%(ext)s"),
                    "noplaylist": True,
                    "quiet": True,
                    "ignoreconfig": True,
                    "config_locations": [],
                    **ytdlp_ffmpeg_options(),
                },
                browser,
            )
            await _run_sub_dl(url, opts)
            found = list(download_dir.glob(f"*.{fmt}"))
            if found:
                sub = str(found[0])
                if fmt == "vtt":
                    srt = sub[:-4] + ".srt"
                    _convert_vtt_to_srt(sub, srt)
                    return srt
                return sub
        except Exception:
            continue
    return ""


async def _try_download_with_different_langs(
    url: str, download_dir: Path, browser: Optional[str] = None
) -> str:
    for langs in (
        ["en", "en-US"],
        ["zh-Hans", "zh"],
        ["ja", "ja-JP"],
        ["ko", "ko-KR"],
        ["auto"],
    ):
        try:
            opts = _apply_yt_opts(
                {
                    "skip_download": True,
                    "writesubtitles": True,
                    "writeautomaticsub": True,
                    "subtitleslangs": langs,
                    "subtitlesformat": "srt",
                    "outtmpl": str(download_dir / "lang_%(title)s.%(ext)s"),
                    "noplaylist": True,
                    "quiet": True,
                    "ignoreconfig": True,
                    "config_locations": [],
                    **ytdlp_ffmpeg_options(),
                },
                browser,
            )
            await _run_sub_dl(url, opts)
            found = list(download_dir.glob("*.srt"))
            if found:
                return str(found[0])
        except Exception:
            continue
    return ""


def _convert_vtt_to_srt(vtt_path: str, srt_path: str) -> None:
    lines = Path(vtt_path).read_text(encoding="utf-8").splitlines()
    out, count, i = [], 1, 0
    while i < len(lines):
        line = lines[i].strip()
        if "-->" in line and not line.startswith(("WEBVTT", "NOTE")):
            out.extend([str(count), line.replace(".", ",")])
            i += 1
            while i < len(lines) and lines[i].strip():
                out.append(lines[i].strip())
                i += 1
            out.append("")
            count += 1
        i += 1
    Path(srt_path).write_text("\n".join(out), encoding="utf-8")
