"""
통합 발행 게이트웨이 추상화(PublishGateway)와 「플랫폼」 중심의 커넥터 개요.

실제 발행 채널 4개를 모두 통합합니다(기존 API와의 하위 호환을 100% 유지):
- BilibiliGateway   : Bilibili 원클릭 직접 연결(앱 QR 스캔 / Cookie)
- BlueskyGateway    : Bluesky ATProto 5초 직접 연결(Handle + App Password)
- ZernioGateway     : 해외 통합 채널(기본 권장, getlate.dev, 무료 계정 2개에 TikTok 포함)
- UploadPostGateway : 해외 통합 채널(기존 Upload-Post API Key / Profile과 호환)

여기에 중국 내 4개 플랫폼(Douyin / Xiaohongshu / 위챗 채널 / 콰이쇼우)의 「로컬 무위험 제어 직행」 기능을 더해,
프런트엔드 <PlatformConnectors />와 홈 PlatformPicker의 녹색 점에 필요한 플랫폼 상태 목록을 통일해 반환합니다.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal, Protocol, runtime_checkable

from backend.services import bilibili_publisher as bili
from backend.services import bluesky_publisher as bsky
from backend.services import upload_post_publisher as up
from backend.services import zernio_publisher as zernio
from backend.services.platform_strategy import PLATFORM_STRATEGIES

logger = logging.getLogger(__name__)

ConnectorMode = Literal["direct", "overseas_gateway", "local_launcher"]

OVERSEAS_GATEWAY_PLATFORMS: tuple[str, ...] = (
    "youtube",
    "tiktok",
    "instagram",
    "x",
    "linkedin",
    "threads",
)

DOMESTIC_LAUNCHER_PLATFORMS: tuple[str, ...] = (
    "douyin",
    "xiaohongshu",
    "wechat_channels",
    "kuaishou",
)

DIRECT_PLATFORMS: tuple[str, ...] = (
    "bilibili",
    "bluesky",
)

# Canonical platform -> studio strategy_id list (used by homepage PlatformPicker green dots)
PLATFORM_TO_STRATEGIES: dict[str, tuple[str, ...]] = {
    "bilibili": ("bilibili",),
    "bluesky": ("bluesky",),
    "youtube": ("youtube_shorts", "youtube_long"),
    "tiktok": ("tiktok",),
    "instagram": ("instagram_reels",),
    "x": ("x",),
    "linkedin": ("linkedin",),
    "threads": ("threads",),
    "douyin": ("douyin",),
    "xiaohongshu": ("xiaohongshu",),
    "wechat_channels": ("wechat_channels",),
    "kuaishou": ("kuaishou",),
}


@dataclass(frozen=True)
class GatewayStatus:
    id: str
    configured: bool
    source: str
    connected_platforms: tuple[str, ...] = ()
    reconnect_platforms: tuple[str, ...] = ()
    account_label: str = ""
    error: str | None = None


@runtime_checkable
class PublishGateway(Protocol):
    id: str
    label: str
    kind: Literal["direct", "overseas_gateway"]
    supported_platforms: tuple[str, ...]

    def status(self, *, fetch_remote: bool = True) -> GatewayStatus: ...
    def get_job(self, job_id: str) -> dict[str, Any] | None: ...


class BilibiliGateway:
    id = "bilibili"
    label = "Bilibili"
    kind: Literal["direct", "overseas_gateway"] = "direct"
    supported_platforms = ("bilibili",)

    def status(self, *, fetch_remote: bool = True) -> GatewayStatus:
        cfg = bili.load_config()
        return GatewayStatus(
            id=self.id,
            configured=cfg.configured,
            source=cfg.source,
            connected_platforms=("bilibili",) if cfg.configured else (),
            account_label=cfg.nickname or (f"UID {cfg.uid}" if cfg.uid else ""),
        )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return bili.get_publish_job(job_id)


class BlueskyGateway:
    id = "bluesky"
    label = "Bluesky"
    kind: Literal["direct", "overseas_gateway"] = "direct"
    supported_platforms = ("bluesky",)

    def status(self, *, fetch_remote: bool = True) -> GatewayStatus:
        cfg = bsky.load_config()
        return GatewayStatus(
            id=self.id,
            configured=cfg.configured,
            source=cfg.source,
            connected_platforms=("bluesky",) if cfg.configured else (),
            account_label=f"@{cfg.handle}" if cfg.handle else "",
        )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return bsky.get_publish_job(job_id)


class ZernioGateway:
    id = "zernio"
    label = "Zernio"
    kind: Literal["direct", "overseas_gateway"] = "overseas_gateway"
    supported_platforms = tuple(zernio.PLATFORMS)

    def status(self, *, fetch_remote: bool = True) -> GatewayStatus:
        cfg = zernio.load_config()
        if not cfg.configured:
            return GatewayStatus(id=self.id, configured=False, source=cfg.source)
        if not fetch_remote:
            return GatewayStatus(id=self.id, configured=True, source=cfg.source)
        try:
            accounts = zernio.list_accounts(config=cfg)
            connected = tuple(sorted({acc["platform"] for acc in accounts if acc["active"]}))
            reconnect = tuple(sorted({acc["platform"] for acc in accounts if acc["needs_reconnect"]}))
            return GatewayStatus(
                id=self.id,
                configured=True,
                source=cfg.source,
                connected_platforms=connected,
                reconnect_platforms=reconnect,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Zernio 계정 목록 읽기 실패: %s", exc)
            return GatewayStatus(id=self.id, configured=True, source=cfg.source, error=str(exc)[:300])

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return zernio.get_publish_job(job_id)


class UploadPostGateway:
    id = "upload_post"
    label = "Upload-Post"
    kind: Literal["direct", "overseas_gateway"] = "overseas_gateway"
    supported_platforms = tuple(up.PLATFORMS)

    def status(self, *, fetch_remote: bool = True) -> GatewayStatus:
        cfg = up.load_config()
        if not cfg.configured:
            return GatewayStatus(id=self.id, configured=False, source=cfg.source, account_label=cfg.user)
        if not fetch_remote:
            return GatewayStatus(id=self.id, configured=True, source=cfg.source, account_label=cfg.user)
        try:
            profiles = up.list_profiles(config=cfg)
            selected = next((p for p in profiles if p.get("username") == cfg.user), None) or (profiles[0] if profiles else None)
            connected = tuple(selected.get("connected_platforms") or []) if selected else ()
            reconnect = tuple(selected.get("reconnect_platforms") or []) if selected else ()
            return GatewayStatus(
                id=self.id,
                configured=True,
                source=cfg.source,
                connected_platforms=connected,
                reconnect_platforms=reconnect,
                account_label=str(selected.get("username") or cfg.user) if selected else cfg.user,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Upload-Post profile 목록 읽기 실패: %s", exc)
            return GatewayStatus(id=self.id, configured=True, source=cfg.source, account_label=cfg.user, error=str(exc)[:300])

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return up.get_publish_job(job_id)


GATEWAYS: dict[str, PublishGateway] = {
    "bilibili": BilibiliGateway(),
    "bluesky": BlueskyGateway(),
    "zernio": ZernioGateway(),
    "upload_post": UploadPostGateway(),
}




def get_connectors_overview(*, fetch_remote: bool = True) -> dict[str, Any]:
    """모든 직접 연결과 해외 게이트웨이의 상태를 모아 「플랫폼」 중심의 통합 커넥터 뷰를 반환합니다."""
    bili_cfg = bili.load_config()
    bsky_cfg = bsky.load_config()
    zernio_cfg = zernio.load_config()
    up_cfg = up.load_config()

    zernio_accounts: list[dict[str, Any]] = []
    zernio_connected: list[str] = []
    zernio_reconnect: list[str] = []
    zernio_error: str | None = None
    if zernio_cfg.configured and fetch_remote:
        try:
            zernio_accounts = zernio.list_accounts(config=zernio_cfg)
            zernio_connected = sorted({acc["platform"] for acc in zernio_accounts if acc["active"]})
            zernio_reconnect = sorted({acc["platform"] for acc in zernio_accounts if acc["needs_reconnect"]})
        except Exception as exc:  # noqa: BLE001
            zernio_error = str(exc)[:300]

    up_profiles: list[dict[str, Any]] = []
    up_selected_user = up_cfg.user
    up_connected: list[str] = []
    up_reconnect: list[str] = []
    up_error: str | None = None
    if up_cfg.configured and fetch_remote:
        try:
            up_profiles = up.list_profiles(config=up_cfg)
            selected = next((p for p in up_profiles if p.get("username") == up_cfg.user), None) or (up_profiles[0] if up_profiles else None)
            if selected:
                up_selected_user = str(selected.get("username") or up_cfg.user)
                up_connected = list(selected.get("connected_platforms") or [])
                up_reconnect = list(selected.get("reconnect_platforms") or [])
        except Exception as exc:  # noqa: BLE001
            up_error = str(exc)[:300]

    zernio_acc_by_platform: dict[str, dict[str, Any]] = {}
    for acc in zernio_accounts:
        if acc["active"] and acc["platform"] not in zernio_acc_by_platform:
            zernio_acc_by_platform[acc["platform"]] = acc

    overseas_preferred = "upload_post" if (up_cfg.configured and not zernio_cfg.configured) else "zernio"

    platforms: list[dict[str, Any]] = []

    # 1. Direct 1-click connectors (Bilibili, Bluesky)
    platforms.append({
        "platform": "bilibili",
        "strategy_ids": list(PLATFORM_TO_STRATEGIES["bilibili"]),
        "mode": "direct",
        "connected": bili_cfg.configured,
        "gateway": "bilibili" if bili_cfg.configured else None,
        "account_label": bili_cfg.nickname or (f"UID {bili_cfg.uid}" if bili_cfg.uid else ""),
        "needs_reconnect": False,
        "creator_upload_url": None,
    })

    bsky_via_direct = bsky_cfg.configured
    bsky_via_zernio = (not bsky_via_direct) and ("bluesky" in zernio_connected)
    bsky_via_up = (not bsky_via_direct and not bsky_via_zernio) and ("bluesky" in up_connected)
    bsky_gateway = "bluesky" if bsky_via_direct else ("zernio" if bsky_via_zernio else ("upload_post" if bsky_via_up else None))
    bsky_label = (
        f"@{bsky_cfg.handle}" if bsky_via_direct else (
            zernio_acc_by_platform["bluesky"]["display_name"] if bsky_via_zernio else (
                up_selected_user if bsky_via_up else ""
            )
        )
    )
    platforms.append({
        "platform": "bluesky",
        "strategy_ids": list(PLATFORM_TO_STRATEGIES["bluesky"]),
        "mode": "direct",
        "connected": bool(bsky_gateway),
        "gateway": bsky_gateway,
        "account_label": bsky_label,
        "needs_reconnect": (not bsky_via_direct) and ("bluesky" in zernio_reconnect or "bluesky" in up_reconnect),
        "creator_upload_url": None,
    })

    # 2. Overseas unified gateway platforms (YouTube, TikTok, Instagram, X, LinkedIn, Threads)
    for plat in OVERSEAS_GATEWAY_PLATFORMS:
        in_zernio = plat in zernio_connected
        in_up = plat in up_connected
        if in_zernio:
            gw = "zernio"
            acc = zernio_acc_by_platform.get(plat) or {}
            label = acc.get("display_name") or acc.get("username") or "Zernio"
        elif in_up:
            gw = "upload_post"
            label = up_selected_user or "Upload-Post"
        else:
            gw = None
            label = ""
        needs_reauth = (not gw) and ((plat in zernio_reconnect) or (plat in up_reconnect))
        platforms.append({
            "platform": plat,
            "strategy_ids": list(PLATFORM_TO_STRATEGIES[plat]),
            "mode": "overseas_gateway",
            "connected": bool(gw),
            "gateway": gw,
            "account_label": label,
            "needs_reconnect": needs_reauth,
            "creator_upload_url": None,
        })

    # 3. Domestic zero-risk local launcher platforms
    for plat in DOMESTIC_LAUNCHER_PLATFORMS:
        spec = PLATFORM_STRATEGIES.get(plat)
        platforms.append({
            "platform": plat,
            "strategy_ids": list(PLATFORM_TO_STRATEGIES[plat]),
            "mode": "local_launcher",
            "connected": True,
            "gateway": "local_launcher",
            "account_label": "",
            "needs_reconnect": False,
            "creator_upload_url": spec.creator_upload_url if spec else None,
        })

    connected_authorized = [p for p in platforms if p["mode"] != "local_launcher" and p["connected"]]
    connected_strategy_ids = sorted({
        sid for p in connected_authorized for sid in p["strategy_ids"]
    })

    from backend.services.publish_capabilities import capabilities_payload

    return {
        "connected_count": len(connected_authorized),
        "connected_strategy_ids": connected_strategy_ids,
        "overseas_preferred": overseas_preferred,
        "capabilities": capabilities_payload(),
        "platforms": platforms,
        "channels": {
            "bilibili": {
                **bili_cfg.public(),
                "partitions": list(bili.PARTITIONS),
                "lines": list(bili.UPOS_LINES),
            },
            "bluesky": bsky_cfg.public(),
            "zernio": {
                **zernio_cfg.public(),
                "accounts": zernio_accounts,
                "connected_platforms": zernio_connected,
                "reconnect_platforms": zernio_reconnect,
                "error": zernio_error,
            },
            "upload_post": {
                "configured": up_cfg.configured,
                "source": up_cfg.source,
                "api_key_masked": up_cfg.masked_key(),
                "user": up_selected_user,
                "profiles": up_profiles,
                "connected_platforms": up_connected,
                "reconnect_platforms": up_reconnect,
                "error": up_error,
            },
        },
    }
