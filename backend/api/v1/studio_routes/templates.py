"""Studio template catalog, recommendation, and AI style cloning routes."""

import asyncio
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from backend.core.failure_codes import UserFacingError

router = APIRouter()

_ALLOWED_URL_DOMAINS = ("youtube.com", "youtu.be", "bilibili.com", "b23.tv")


@router.post("/template-recommend")
async def template_recommend(
    url: str | None = Form(None),
    header: UploadFile | None = File(None),
):
    """Recommend an editing style from a link or a file header. No download."""
    if url:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or not any(host == domain or host.endswith("." + domain) for domain in _ALLOWED_URL_DOMAINS)
        ):
            raise HTTPException(422, "HTTPS 형식의 Bilibili 또는 YouTube 영상 링크만 지원합니다")
    blob = None
    if header is not None:
        try:
            blob = await header.read(1024 * 1024)
        finally:
            await header.close()
    if not url and not blob:
        raise HTTPException(422, "영상 링크 또는 파일을 제공해 주세요")
    from starlette.concurrency import run_in_threadpool
    from backend.services.studio.template_recommend import recommend_template

    return await run_in_threadpool(recommend_template, url=url, header=blob)


@router.get("/templates")
def list_templates(include_remote: bool = True, locale: str | None = None):
    """Return built-in, user-installed, and cached remote packaging templates."""
    from backend.services.studio.templates import catalog

    if include_remote:
        catalog.trigger_background_sync()
    return catalog.list_template_items(include_remote=include_remote, locale=locale)


@router.post("/templates/sync")
def sync_templates(force: bool = True, locale: str | None = None):
    """Refresh remote template catalog metadata from GitHub Releases / configured URL."""
    from backend.services.studio.templates import catalog

    try:
        catalog.sync_catalog(force=force)
    except catalog.TemplateCatalogError as error:
        raise HTTPException(502, str(error)) from None
    return catalog.list_template_items(include_remote=True, locale=locale)


@router.post("/templates/import")
async def import_template_archive(archive: UploadFile = File(...)):
    """Install a local .zip template pack into the user template directory."""
    from backend.services.studio.templates import catalog

    try:
        blob = await archive.read(catalog.MAX_ARCHIVE_BYTES + 1)
    finally:
        await archive.close()
    if not blob:
        raise HTTPException(422, "유효한 템플릿 ZIP 파일을 업로드해 주세요")
    try:
        installed = catalog.install_from_archive(blob, source_url="local-upload")
    except catalog.TemplateCatalogLockedError as error:
        raise HTTPException(409, {"detail": str(error), "error_code": "file_locked"}) from None
    except catalog.TemplateCatalogError as error:
        raise HTTPException(422, str(error)) from None
    return {
        "installed": installed.spec.id,
        "version": installed.spec.effective_meta().package_version,
        **catalog.list_template_items(include_remote=True),
    }


@router.get("/templates/clone/readiness")
def template_clone_readiness():
    """Report whether the configured AI model supports vision frame analysis for style cloning."""
    from backend.services.studio.templates import cloner

    return cloner.vision_readiness()


_CLONE_VIDEO_MAX_BYTES = 52 * 1024 * 1024


async def _read_clone_video(upload: UploadFile | None) -> bytes:
    if upload is None:
        return b""
    try:
        data = await upload.read(_CLONE_VIDEO_MAX_BYTES + 1)
    finally:
        await upload.close()
    if len(data) > _CLONE_VIDEO_MAX_BYTES:
        raise HTTPException(413, "영상 파일이 너무 큽니다. 52MB 이하 파일을 사용해 주세요")
    return data


@router.post("/templates/clone")
async def start_template_clone(
    reference_url: str = Form(default=""),
    prompt_hint: str = Form(default=""),
    depth_mode: str = Form(default="auto"),
    file: UploadFile | None = File(default=None),
    preview_file: UploadFile | None = File(default=None),
):
    """Start an async in-app AI style cloning job from a reference URL, local video, or prompt."""
    from backend.services.studio.templates import cloner

    mode = depth_mode if depth_mode in ("auto", "on", "off") else "auto"
    ref_url = reference_url.strip()
    if ref_url:
        from backend.services.studio.templates.cloner_parts.media_and_vision import validate_public_reference_url

        try:
            ref_url = await asyncio.to_thread(validate_public_reference_url, ref_url)
        except UserFacingError as error:
            raise HTTPException(422, str(error)) from None
    ref_path = None
    prev_path = None
    # Both uploads are checked before anything is written, so a refusal leaves no folder behind.
    raw = await _read_clone_video(file)
    praw = await _read_clone_video(preview_file)
    if not ref_url and not raw and not prompt_hint.strip():
        raise HTTPException(422, "참고 영상 링크를 붙여넣거나, 로컬 영상을 업로드하거나, 스타일 설명을 입력해 주세요")
    if raw:
        tmp_dir = cloner.clone_jobs_root() / f"_upload_{uuid.uuid4().hex[:8]}"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        ref_path = tmp_dir / "upload.mp4"
        ref_path.write_bytes(raw)
    if praw:
        pdir = cloner.clone_jobs_root() / f"_preview_{uuid.uuid4().hex[:8]}"
        pdir.mkdir(parents=True, exist_ok=True)
        prev_path = pdir / "preview_src.mp4"
        prev_path.write_bytes(praw)
    try:
        return cloner.start_clone_job(
            reference_url=ref_url,
            reference_file=ref_path,
            preview_file=prev_path,
            prompt_hint=prompt_hint.strip(),
            depth_mode=mode,  # type: ignore[arg-type]
        )
    except UserFacingError as error:
        raise HTTPException(422, str(error)) from None


@router.post("/templates/{template_id}/edit-copy")
def edit_template_copy(template_id: str):
    """Create an independent clone job from the saved source without model inference."""
    from backend.services.studio.templates import cloner

    try:
        return cloner.reopen_clone_job(template_id)
    except UserFacingError as error:
        raise HTTPException(422, str(error)) from None


@router.get("/templates/clone/{job_id}")
def get_template_clone_status(job_id: str):
    """Poll status, extracted frames, blueprint, and 3s preview URLs for a style clone job."""
    from backend.services.studio.templates import cloner

    try:
        return cloner.get_clone_job(job_id)
    except UserFacingError as error:
        raise HTTPException(404, str(error)) from None


class TemplateCloneRefineRequest(BaseModel):
    variable_overrides: dict | None = None
    instruction: str = ""


@router.post("/templates/clone/{job_id}/refine")
def refine_template_clone(job_id: str, body: TemplateCloneRefineRequest):
    """Apply instant variable overrides or a 1-line natural-language tweak and refresh 3s preview."""
    from backend.services.studio.templates import cloner

    try:
        return cloner.refine_clone_job(
            job_id,
            variable_overrides=body.variable_overrides,
            instruction=body.instruction,
        )
    except UserFacingError as error:
        raise HTTPException(422, str(error)) from None


@router.post("/templates/clone/{job_id}/revert")
def revert_template_clone(job_id: str):
    """Undo the last refinement revision on an active style clone job."""
    from backend.services.studio.templates import cloner

    try:
        return cloner.revert_clone_job(job_id)
    except UserFacingError as error:
        raise HTTPException(422, str(error)) from None


class TemplateCloneSaveRequest(BaseModel):
    name_zh: str | None = None
    name_en: str | None = None


@router.post("/templates/clone/{job_id}/save")
def save_template_clone(job_id: str, body: TemplateCloneSaveRequest):
    """Persist the cloned template into user_templates and return the refreshed catalog."""
    from backend.services.studio.templates import catalog, cloner

    try:
        saved = cloner.save_clone_job(job_id, name_zh=body.name_zh, name_en=body.name_en)
    except UserFacingError as error:
        raise HTTPException(422, str(error)) from None
    return {**saved, **catalog.list_template_items(include_remote=True)}


@router.get("/templates/clone/{job_id}/assets/{rel_path:path}")
def template_clone_asset(job_id: str, rel_path: str):
    """Serve temporary keyframes or 3s preview video for an active clone job."""
    from backend.services.studio.templates import cloner

    try:
        asset = cloner.resolve_clone_asset(job_id, rel_path)
    except UserFacingError:
        raise HTTPException(404, "미리보기 파일이 존재하지 않습니다") from None
    media_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
    }.get(asset.suffix.lower(), "application/octet-stream")
    return FileResponse(asset, media_type=media_type)


@router.get("/templates/{template_id}/export")
def export_template(template_id: str):
    """Export an installed template as a shareable .zip package."""
    from backend.services.studio.templates import cloner

    try:
        filename, payload = cloner.export_template_zip(template_id)
    except UserFacingError as error:
        raise HTTPException(404, str(error)) from None
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


class TemplateVarsUpdateRequest(BaseModel):
    vars: dict = Field(default_factory=dict)


@router.put("/templates/{template_id}/vars")
def update_template_vars(template_id: str, body: TemplateVarsUpdateRequest):
    """Save per-template brand variable overrides (accent_color, font_scale, depth_enabled, etc.)."""
    from backend.services.studio.templates import registry, user_vars

    loaded = registry.get_loaded(template_id)
    if loaded is None:
        raise HTTPException(404, f"템플릿을 찾을 수 없습니다: {template_id}")
    merged = user_vars.write_user_vars(loaded.spec, body.vars)
    return {"template_id": template_id, "vars": merged}


@router.post("/templates/{template_id}/install")
def install_template(template_id: str):
    """Download, verify SHA-256 + security contract, and hot-install a remote template."""
    from backend.services.studio.templates import catalog

    try:
        installed = catalog.install_remote_template(template_id)
    except catalog.TemplateCatalogLockedError as error:
        raise HTTPException(409, {"detail": str(error), "error_code": "file_locked"}) from None
    except catalog.TemplateCatalogError as error:
        raise HTTPException(422, str(error)) from None
    return {
        "installed": installed.spec.id,
        "version": installed.spec.effective_meta().package_version,
        **catalog.list_template_items(include_remote=True),
    }


@router.delete("/templates/{template_id}")
def uninstall_template(template_id: str):
    """Remove a user-installed template (built-in templates cannot be removed)."""
    from backend.services.studio.templates import catalog

    try:
        catalog.uninstall_template(template_id)
    except catalog.TemplateCatalogError as error:
        raise HTTPException(404, str(error)) from None
    return {"removed": template_id, **catalog.list_template_items(include_remote=True)}


@router.get("/templates/{template_id}/assets/{filename}")
def template_preview_asset(template_id: str, filename: str):
    """Serve local preview poster/video for a built-in or user-installed template."""
    from backend.services.studio.templates import catalog

    asset = catalog.resolve_preview_asset(template_id, filename)
    if asset is None:
        raise HTTPException(404, "템플릿 미리보기 리소스가 존재하지 않습니다")
    media_type = {
        "poster.webp": "image/webp",
        "preview.mp4": "video/mp4",
        "preview.webm": "video/webm",
    }.get(filename, "application/octet-stream")
    return FileResponse(asset, media_type=media_type)
