"""File upload and media streaming API routes."""
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ...core.database import get_db
from ...models.clip import Clip
from ...models.collection import Collection
from ...models.project import Project
from ...repositories.clip_repository import ClipRepository
from ...repositories.collection_repository import CollectionRepository
from ...services.storage_service import StorageService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/files", tags=["파일 관리"])


def _require_project(db: Session, project_id: str) -> Project:
    proj = db.query(Project).filter(Project.id == project_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="프로젝트가 존재하지 않습니다")
    return proj


def _require_video_path(raw_path: str | None, label: str) -> Path:
    if not raw_path or not Path(raw_path).exists():
        raise HTTPException(status_code=404, detail=f"{label} 파일이 존재하지 않습니다")
    return Path(raw_path)


@router.get("/clips/{clip_id}/content")
async def get_clip_content(clip_id: str, db: Session = Depends(get_db)):
    clip = db.query(Clip).filter(Clip.id == clip_id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="클립이 존재하지 않습니다")
    content = ClipRepository(db).get_clip_content(clip_id)
    if not content:
        raise HTTPException(status_code=404, detail="클립 내용이 존재하지 않습니다")
    return {"clip_id": clip_id, "content": content, "metadata": {"title": clip.title, "duration": clip.duration, "score": clip.score, "video_path": clip.video_path}}


@router.get("/collections/{collection_id}/content")
async def get_collection_content(collection_id: str, db: Session = Depends(get_db)):
    col = db.query(Collection).filter(Collection.id == collection_id).first()
    if not col:
        raise HTTPException(status_code=404, detail="모음이 존재하지 않습니다")
    content = CollectionRepository(db).get_collection_content(collection_id)
    if not content:
        raise HTTPException(status_code=404, detail="모음 내용이 존재하지 않습니다")
    return {"collection_id": collection_id, "content": content, "metadata": {"name": col.name, "description": col.description, "clips_count": col.clips_count, "export_path": col.export_path}}


@router.get("/clips/{clip_id}/download")
async def download_clip_file(clip_id: str, db: Session = Depends(get_db)):
    clip = db.query(Clip).filter(Clip.id == clip_id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="클립이 존재하지 않습니다")
    path = _require_video_path(clip.video_path, "클립")
    return FileResponse(path=str(path), filename=f"clip_{clip_id}.mp4", media_type="video/mp4")


@router.get("/projects/{project_id}/clips/{clip_id}")
async def get_project_clip_video(project_id: str, clip_id: str, db: Session = Depends(get_db)):
    _require_project(db, project_id)
    clip = db.query(Clip).filter(Clip.id == clip_id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="클립이 존재하지 않습니다")
    if clip.project_id != project_id:
        raise HTTPException(status_code=403, detail="클립이 해당 프로젝트에 속하지 않습니다")
    path = _require_video_path(clip.video_path, "클립")
    return FileResponse(path=str(path), filename=f"clip_{clip_id}.mp4", media_type="video/mp4", content_disposition_type="inline", headers={"Accept-Ranges": "bytes", "Cache-Control": "no-cache"})


@router.get("/collections/{collection_id}/download")
async def download_collection_file(collection_id: str, db: Session = Depends(get_db)):
    col = db.query(Collection).filter(Collection.id == collection_id).first()
    if not col:
        raise HTTPException(status_code=404, detail="모음이 존재하지 않습니다")
    path = _require_video_path(col.export_path, "모음")
    return FileResponse(path=str(path), filename=f"collection_{collection_id}.mp4", media_type="video/mp4")


@router.get("/projects/{project_id}/collections/{collection_id}")
async def get_project_collection_video(project_id: str, collection_id: str, db: Session = Depends(get_db)):
    _require_project(db, project_id)
    col = db.query(Collection).filter(Collection.id == collection_id, Collection.project_id == project_id).first()
    if not col:
        raise HTTPException(status_code=404, detail="모음이 존재하지 않습니다")
    path = _require_video_path(col.export_path, "모음")
    return FileResponse(path=str(path), filename=f"collection_{collection_id}.mp4", media_type="video/mp4", content_disposition_type="inline", headers={"Accept-Ranges": "bytes", "Cache-Control": "no-cache"})


@router.delete("/projects/{project_id}/cleanup")
async def cleanup_project_files(project_id: str, keep_days: int = Query(30), db: Session = Depends(get_db)):
    _require_project(db, project_id)
    StorageService(project_id).cleanup_old_files(project_id, keep_days)
    return {"success": True, "project_id": project_id, "keep_days": keep_days, "message": f"프로젝트 {project_id}의 오래된 파일 정리를 완료했습니다"}
