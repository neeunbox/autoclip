"""MCP export, publishing, environment diagnostics, and v2 tool gating."""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def _mcp():
    from backend import mcp_server

    return mcp_server


def export_clip(
    project_id: str,
    clip_id: str,
    preset: str = "douyin",
    subtitles: bool = True,
    title_card: bool = True,
) -> Dict[str, Any]:
    from backend.services.publish_export import ExportRequest
    from backend.services.publish_export import export_clip as _export

    try:
        return _export(ExportRequest(project_id, clip_id, preset, subtitles, title_card))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:500]}


def publish_clip(
    project_id: str,
    clip_id: str,
    platforms: List[str],
    user: Optional[str] = None,
    preset: Optional[str] = None,
    title: Optional[str] = None,
    description: Optional[str] = None,
    subtitles: bool = True,
    title_card: bool = True,
    scheduled_date: Optional[str] = None,
    timezone: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
    tid: int = 21,
    visibility: str = "private",
) -> Dict[str, Any]:
    from backend.services import bilibili_publisher as bili
    from backend.services import upload_post_publisher as up

    overseas_raw: List[str] = []
    want_bili = False
    for raw in platforms:
        for part in str(raw).replace(";", ",").split(","):
            name = part.strip().lower()
            if not name:
                continue
            if name in ("bilibili", "b站"):
                want_bili = True
            else:
                overseas_raw.append(name)

    try:
        if want_bili and not overseas_raw:
            record = bili.publish_clip(
                bili.BilibiliPublishRequest(
                    project_id=project_id,
                    clip_id=clip_id,
                    title=title,
                    description=description,
                    subtitles=subtitles,
                    title_card=title_card,
                    scheduled_date=scheduled_date,
                    timezone=timezone,
                    visibility=visibility,
                    tid=tid,
                )
            )
            return {"ok": True, **record}
        if not want_bili:
            return up.publish_clip(
                up.PublishRequest(
                    project_id=project_id,
                    clip_id=clip_id,
                    platforms=overseas_raw or platforms,
                    user=user,
                    preset=preset,
                    title=title,
                    description=description,
                    subtitles=subtitles,
                    title_card=title_card,
                    scheduled_date=scheduled_date,
                    timezone=timezone,
                    extra=extra or {},
                )
            )
        up_res: Dict[str, Any] | None = None
        up_err: str | None = None
        try:
            up_res = up.publish_clip(
                up.PublishRequest(
                    project_id=project_id,
                    clip_id=clip_id,
                    platforms=overseas_raw,
                    user=user,
                    preset=preset,
                    title=title,
                    description=description,
                    subtitles=subtitles,
                    title_card=title_card,
                    scheduled_date=scheduled_date,
                    timezone=timezone,
                    extra=extra or {},
                )
            )
        except Exception as e:  # noqa: BLE001
            up_err = str(e)[:500]

        bili_rec: Dict[str, Any] | None = None
        bili_err: str | None = None
        try:
            bili_rec = bili.publish_clip(
                bili.BilibiliPublishRequest(
                    project_id=project_id,
                    clip_id=clip_id,
                    title=title,
                    description=description,
                    subtitles=subtitles,
                    title_card=title_card,
                    scheduled_date=scheduled_date,
                    timezone=timezone,
                    visibility=visibility,
                    tid=tid,
                )
            )
        except Exception as e:  # noqa: BLE001
            bili_err = str(e)[:500]

        up_out = up_res if up_res is not None else {"ok": False, "error": up_err}
        bili_out = {"ok": True, **bili_rec} if bili_rec is not None else {"ok": False, "error": bili_err}
        if up_err or bili_err:
            errors = [err for err in (up_err, bili_err) if err]
            return {
                "ok": False,
                "partial": (up_res is not None) or (bili_rec is not None),
                "error": "；".join(errors)[:500],
                "upload_post": up_out,
                "bilibili": bili_out,
            }
        return {"ok": True, "upload_post": up_out, "bilibili": bili_out}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:500]}


def publish_bilibili(
    project_id: str,
    clip_id: str,
    title: Optional[str] = None,
    description: Optional[str] = None,
    tid: int = 21,
    visibility: str = "private",
    subtitles: bool = True,
    title_card: bool = True,
    scheduled_date: Optional[str] = None,
    timezone: Optional[str] = None,
    output_variant_id: Optional[str] = None,
) -> Dict[str, Any]:
    from backend.services import bilibili_publisher as bili

    if visibility not in ("private", "public"):
        return {"ok": False, "error": "visibility는 private 또는 public만 가능합니다"}
    try:
        record = bili.publish_clip(
            bili.BilibiliPublishRequest(
                project_id=project_id,
                clip_id=clip_id,
                output_variant_id=output_variant_id,
                title=title,
                description=description,
                subtitles=subtitles,
                title_card=title_card,
                scheduled_date=scheduled_date,
                timezone=timezone,
                visibility=visibility,
                tid=tid,
            )
        )
        return {"ok": True, **record}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:500]}


def get_publish_status(request_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
    from backend.services import upload_post_publisher as up

    try:
        return up.get_status(request_id, project_id=project_id)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "request_id": request_id, "error": str(e)[:500]}


def list_publish_profiles() -> Dict[str, Any]:
    from backend.services import bilibili_publisher as bili
    from backend.services import upload_post_publisher as up

    cfg = up.load_config()
    bcfg = bili.load_config()
    out: Dict[str, Any] = {
        "configured": cfg.configured,
        "source": cfg.source,
        "default_user": cfg.user,
        "platforms": up.PLATFORMS,
        "bilibili": bcfg.public(),
        "bilibili_partitions": list(bili.PARTITIONS),
    }
    if not cfg.configured:
        out["hint"] = (
            "먼저 UPLOAD_POST_API_KEY를 설정하거나 `autoclip publish --api-key … --user … --save`를 실행하세요"
            "(https://app.upload-post.com/api-keys). B站(Bilibili)는 `autoclip publish --bilibili-login`으로 QR 코드 로그인할 수 있습니다"
        )
        return out
    try:
        out["profiles"] = up.list_profiles(cfg)
        out["ok"] = True
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["error"] = str(e)[:500]
    return out


def check_environment(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    from backend.services.local_runner import configure_llm, environment_report

    override = _mcp()._make_override(provider, model, base_url)
    try:
        configure_llm(override)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}
    rep = environment_report()
    rep["ok"] = bool(rep["ffmpeg"]["ok"] and rep["llm"]["ok"])
    return rep


def _v2_enabled() -> bool:
    from backend.services.studio.features import flag_enabled, resolve_features

    return flag_enabled(resolve_features(), "mcp_v2_tools")


def _disabled(project_id: str = "") -> Dict[str, Any]:
    from backend.services import mcp_jobs

    body = mcp_jobs.progress_fields(status="unknown")
    return {"ok": False, "project_id": project_id, "error_code": "disabled", **body}


def cancel_job(project_id: str) -> Dict[str, Any]:
    """Stop a running render. Finished videos stay; the job is marked cancelled."""
    m = _mcp()
    if not m._v2_enabled():
        return _disabled(project_id)
    from backend.services import mcp_jobs

    return mcp_jobs.cancel(project_id)


def list_styles() -> Dict[str, Any]:
    """Editing styles the produce/template parameter accepts. Includes installed templates."""
    m = _mcp()
    if not m._v2_enabled():
        return _disabled()
    from backend.services.studio.templates import registry as template_registry

    styles = [{"id": item.spec.id, "name": item.spec.name.zh} for item in template_registry.list_loaded()]
    styles.append({"id": "classic", "name": "经典"})
    return {"ok": True, "styles": styles}


def _sync_v2_tools() -> None:
    m = _mcp()
    server = m.server
    manager = getattr(server, "_tool_manager", None)
    if manager is None:
        return
    current = {tool.name for tool in manager.list_tools()}
    enabled = m._v2_enabled()
    for fn, name, description in m._V2_SPECS:
        if enabled and name not in current:
            server.add_tool(fn, name=name, description=description)
        elif not enabled and name in current:
            server.remove_tool(name)


def _present_tool(tool):
    if tool.name not in _mcp().LEGACY_TOOLS:
        return tool
    description = tool.description or ""
    if not description.startswith("deprecated:"):
        description = "deprecated: " + description
    meta = dict(tool.meta or {})
    meta["deprecated"] = True
    return tool.model_copy(update={"description": description, "meta": meta})


def register_publish_tools(server: Any) -> None:
    server.tool(
        name="export_clip",
        description=(
            "이미 잘라 둔 클립을 바로 게시할 수 있는 영상으로 렌더링합니다: 9:16(더우인/샤오훙수/Shorts), 자막 번인, 제목 카드. "
            "preset: douyin / xiaohongshu / shorts / bilibili / original。"
            "영상 경로를 반환하며, 같은 인자로 다시 내보내면 캐시를 사용합니다."
        ),
    )(export_clip)
    server.tool(
        name="publish_clip",
        description=(
            "클립을 Bilibili(bilibili, 로컬 쿠키로 직접 업로드) 또는 해외 플랫폼(Upload-Post 경유: tiktok / instagram / youtube / "
            "facebook / linkedin / x / threads / pinterest / bluesky …)에 게시하며, 한 번에 여러 플랫폼에 게시할 수 있습니다. 내부에서 먼저 프리셋대로 영상을 렌더링한 뒤 제출합니다. "
            "해외 플랫폼은 request_id를 반환하며(get_publish_status로 결과 조회), Bilibili 직접 업로드는 bvid / url을 반환합니다. "
            "extra로 해외 플랫폼 필드를 그대로 전달할 수 있고, tid / visibility로 Bilibili 분구와 공개 범위를 제어하며, scheduled_date(ISO-8601)로 예약 게시합니다."
        ),
    )(publish_clip)
    server.tool(
        name="publish_bilibili",
        description=(
            "클립을 Bilibili에 직접 투고합니다(서드파티 게이트웨이 없이, 로컬에 로그인된 Bilibili 계정 사용). "
            "Studio 결과물(clip_id='studio-...' 또는 output_variant_id 전달)과 일반 클립을 지원합니다. "
            "UPOS 다중 경로 자동 장애 복구(bda2 / tx / qn)를 지원하고, 기본 visibility='private'(본인만 볼 수 있음)이며, "
            "tid 기본값은 21(생활·일상; 예: 188 과학기술, 201 지식·교양, 17 게임)입니다. "
            "scheduled_date(ISO-8601) 예약 게시는 현재 시각보다 최소 2시간 이후여야 합니다. "
            "계정이 설정되지 않았다면 데스크톱 앱의 「설정 → 게시」에서 QR 코드로 로그인하거나 `autoclip publish --bilibili-login`을 실행하세요."
        ),
    )(publish_bilibili)
    server.tool(
        name="get_publish_status",
        description="publish_clip의 결과를 조회합니다: status(pending / processing / completed / failed)와 플랫폼별 success / url / error. processing 상태일 때는 10초마다 한 번 조회하면 됩니다.",
    )(get_publish_status)
    server.tool(
        name="list_publish_profiles",
        description="Upload-Post profile / 연결된 해외 플랫폼, 그리고 로컬 Bilibili 계정 설정 상태와 사용 가능한 분구를 확인합니다.",
    )(list_publish_profiles)
    server.tool(
        name="check_environment",
        description="환경 점검: ffmpeg, Whisper 런타임, 모델 연결이 준비되었는지 확인합니다. 영상을 만들기 전에 한 번 호출해 두면 시행착오를 줄일 수 있습니다.",
    )(check_environment)
