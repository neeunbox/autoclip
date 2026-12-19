"""
로컬 백엔드의 출처 가드.

백엔드에는 로그인 상태가 없어서, 이곳으로 HTTP 요청을 보낼 수 있는 모든 페이지가 설정의 API Key를 읽고 가져오기와 게시를 실행할 수 있다.
브라우저에서 연 일반 웹페이지도 127.0.0.1로 요청을 보낼 수 있으므로 서버 측에서 막아야 한다:

1. CORS는 AutoClip 자체 프런트엔드에만 허용하며, 다른 웹페이지는 응답을 읽을 수 없다.
2. Origin이 있는 쓰기 요청(POST/PUT/PATCH/DELETE)은 허용된 출처에서 오거나 요청 Host와 동일 출처여야 한다.
   form / multipart 같은 "단순 요청"은 프리플라이트를 일으키지 않으므로 CORS만으로는 막을 수 없다.
3. 데스크톱 모드는 Host가 127.0.0.1 / localhost인 요청만 받아 DNS 리바인딩을 막는다.
   웹 모드는 AUTOCLIP_API_TOKEN이 없을 때만 Host를 검사한다. localhost류, IP 주소 그대로인 Host, 점이 없는 이름
   (도커 서비스명 등), AUTOCLIP_ALLOWED_ORIGINS에 등록된 호스트만 받고, 그 밖의 도메인은 거절한다.

CLI, curl, Tauri의 reqwest는 Origin을 붙이지 않으므로 그대로 허용한다.
Docker를 LAN IP나 사용자 지정 도메인으로 접속할 때는 AUTOCLIP_ALLOWED_ORIGINS로 출처를 추가한다(쉼표 구분).
토큰 없이 도메인으로 접속하면 그 도메인도 AUTOCLIP_ALLOWED_ORIGINS에 등록해야 한다.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

# Tauri 2: macOS / Linux는 tauri://localhost, Windows는 http(s)://tauri.localhost. 3000은 Vite 개발 포트
DEFAULT_ALLOWED_ORIGINS = (
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)

LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1", "[::1]"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# 거부하기 전에 요청 본문을 최대 얼마나 읽고 얼마나 기다릴지(W157-F5)
DRAIN_LIMIT_BYTES = 1024 * 1024
DRAIN_TIMEOUT_SEC = 5.0


def allowed_origins() -> list[str]:
    extra = [o.strip().rstrip("/") for o in os.getenv("AUTOCLIP_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    return list(dict.fromkeys([*DEFAULT_ALLOWED_ORIGINS, *extra]))


def _header(scope: Scope, name: bytes) -> str:
    for key, value in scope.get("headers") or ():
        if key == name:
            return value.decode("latin-1")
    return ""


def _hostname(host: str) -> str:
    host = host.strip().lower()
    if host.startswith("["):
        return host.split("]")[0] + "]"
    return host.rsplit(":", 1)[0] if ":" in host else host


def _bare_host(host: str) -> str:
    """Host 헤더에서 포트와 끝의 점을 뺀 이름(`[::1]:8000`, `evil.example.com.:80` 포함)."""
    host = host.strip().lower()
    if host.startswith("["):
        name = host[1:].split("]", 1)[0]
    else:
        name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    return name.rstrip(".")


def _web_host_allowed(host: str, origins: Iterable[str]) -> bool:
    """웹 모드 DNS 리바인딩 방어: 리바인딩에는 도메인이 필요하므로 IP, 점 없는 이름, 등록된 도메인만 받는다."""
    name = _bare_host(host)
    if name == "localhost" or name.endswith(".localhost") or "." not in name:
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    return name in {(urlsplit(o).hostname or "").rstrip(".") for o in origins}


def is_same_origin(origin: str, host: str) -> bool:
    """Origin의 host:port가 요청 Host와 일치한다(Docker에서 :8000으로 직접 접속하거나 리버스 프록시가 Host를 유지하는 경우)."""
    if not origin or not host:
        return False
    parsed = urlsplit(origin)
    return bool(parsed.netloc) and parsed.netloc.lower() == host.strip().lower()


class LocalOriginGuard:
    def __init__(self, app: ASGIApp, origins: Iterable[str], enforce_local_host: bool) -> None:
        self.app = app
        self.origins = {o.lower() for o in origins}
        self.enforce_local_host = enforce_local_host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        host = _header(scope, b"host")
        if self.enforce_local_host and host and _hostname(host) not in LOCAL_HOSTNAMES:
            await self._reject(scope, receive, send, "host_not_allowed")
            return
        if (
            not self.enforce_local_host
            and host
            and not (os.getenv("AUTOCLIP_API_TOKEN") or "").strip()
            and not _web_host_allowed(host, self.origins)
        ):
            await self._reject(scope, receive, send, "host_not_allowed")
            return

        origin = _header(scope, b"origin").rstrip("/").lower()
        method = scope.get("method", "GET").upper()
        cross_site_write = scope["type"] == "http" and method not in SAFE_METHODS
        if origin and (cross_site_write or scope["type"] == "websocket"):
            from backend.core.api_auth import is_loopback_client

            trust_proxy = is_loopback_client(scope) or (os.getenv("AUTOCLIP_TRUST_PROXY") or "").strip() == "1"
            forwarded_host = _header(scope, b"x-forwarded-host") if trust_proxy else ""
            trusted = (
                origin in self.origins
                or is_same_origin(origin, host)
                or (bool(forwarded_host) and is_same_origin(origin, forwarded_host))
            )
            if not trusted:
                await self._reject(scope, receive, send, "origin_not_allowed")
                return

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracked_send(message):
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except RuntimeError as exc:
            # Starlette FileResponse.__call__ converts pre-header os.stat FileNotFoundError
            # into RuntimeError("File at path ... does not exist.").
            msg = str(exc)
            if not response_started and msg.startswith("File at path ") and msg.endswith(" does not exist."):
                response = JSONResponse(status_code=404, content={"detail": "파일이 없거나 이미 제거되었습니다"})
                await response(scope, receive, send)
                return
            raise
        except FileNotFoundError:
            # Starlette FileResponse._handle_single_range sends 206 headers before
            # opening the file; if the project or export vanished concurrently,
            # terminate cleanly instead of bubbling an unhandled 500 to Sentry.
            if not response_started:
                response = JSONResponse(status_code=404, content={"detail": "파일이 없거나 이미 제거되었습니다"})
                await response(scope, receive, send)
                return
            logger.debug("Streamed file vanished after response headers were sent")
            try:
                await send({"type": "http.response.body", "body": b"", "more_body": False})
            except Exception:  # noqa: BLE001 - client may have disconnected already
                pass

    async def _reject(self, scope: Scope, receive: Receive, send: Send, code: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        # W157-F5: 요청 본문을 모두 읽은 뒤 403을 응답한다. 클라이언트가 Connection: close(urllib 기본값)를 보내면
        # uvicorn은 응답 직후 연결을 닫는데, 요청 본문을 아직 읽지 않았거나 전송 중이면 Windows가 RST를 보내
        # 클라이언트는 403을 받지 못하고 ConnectionAbortedError 10053 / 10054만 보게 된다.
        await _drain_body(receive)
        response = JSONResponse(
            status_code=403,
            content={"detail": "허용되지 않는 요청 출처입니다", "error_code": code},
        )
        await response(scope, receive, send)


async def _drain_body(receive: Receive) -> None:
    """요청 본문을 읽어 버린다(상한과 타임아웃 있음). 서버가 연결을 닫을 때 커널에 읽지 않은 데이터가 남지 않게 하기 위함이다."""
    async def drain() -> None:
        total = 0
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                return  # http.disconnect
            total += len(message.get("body", b""))
            if not message.get("more_body", False) or total > DRAIN_LIMIT_BYTES:
                return

    try:
        await asyncio.wait_for(drain(), timeout=DRAIN_TIMEOUT_SEC)
    except asyncio.TimeoutError:
        pass
