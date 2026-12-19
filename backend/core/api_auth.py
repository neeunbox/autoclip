"""Global API token authentication middleware for non-loopback and token-protected deployments.

Policy:
  - Health checks and non-``/api/`` routes (static SPA assets, docs) pass through.
  - ``OPTIONS`` CORS preflight requests pass through.
  - If ``AUTOCLIP_API_TOKEN`` is configured: every ``/api/*`` request (except health endpoints)
    must supply a matching ``Authorization: Bearer <token>`` or ``X-AutoClip-Token: <token>``
    header (constant-time ``hmac.compare_digest`` on bytes). Missing/invalid tokens receive ``401``.
    A header-authenticated HTTP response also sets an ``HttpOnly`` media cookie (an HMAC of the
    token, never the token itself) so ``<video>``/``<img>`` preview requests, which cannot send
    headers, are accepted on ``GET``/``HEAD`` only. Writes and websockets always need the header.
  - If ``AUTOCLIP_API_TOKEN`` is unset:
    - Loopback peers (``127.0.0.1``, ``::1``, ``localhost``, ``testclient``, or any loopback IP)
      are allowed seamlessly (desktop app, local CLI, and TestClient suites).
    - Non-loopback peers fail closed with ``403`` unless ``AUTOCLIP_ALLOW_UNAUTHENTICATED_LAN=1``
      is explicitly opted into.

``extract_presented_token``/``token_matches``/``is_local_request`` are shared with
``settings_auth`` so both guards judge tokens and local peers identically.
"""
from __future__ import annotations

import functools
import hashlib
import hmac
import ipaddress
import os
import socket
import struct

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})
_MEDIA_COOKIE_NAME = "autoclip_media"
_MEDIA_COOKIE_CONTEXT = b"autoclip-media-cookie"
_PUBLIC_API_PATHS = frozenset({
    "/api/v1/health",
    "/api/v1/health/",
    "/api/v1/system/health",
})


def _header(scope: Scope, name: bytes) -> str:
    for key, value in scope.get("headers") or ():
        if key == name:
            return value.decode("latin-1").strip()
    return ""


def _is_loopback_ip_str(raw: str) -> bool:
    host = raw.strip().lower().strip("[]")
    if "%" in host:
        host = host.split("%", 1)[0]
    if host in _LOOPBACK_HOSTS:
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped.is_loopback
    return addr.is_loopback


def is_loopback_client(scope: Scope) -> bool:
    """Return True when the direct TCP peer is loopback (or Starlette TestClient)."""
    client = scope.get("client")
    if not client or not isinstance(client, (tuple, list)) or not client[0]:
        return False
    return _is_loopback_ip_str(str(client[0]))


def _has_non_loopback_forwarded_client(scope: Scope) -> bool:
    """Return True when reverse-proxy forwarding headers indicate a non-loopback origin client."""
    xff = _header(scope, b"x-forwarded-for")
    if xff:
        first_hop = xff.split(",", 1)[0].strip()
        if first_hop and not _is_loopback_ip_str(first_hop):
            return True
    x_real_ip = _header(scope, b"x-real-ip")
    return bool(x_real_ip and not _is_loopback_ip_str(x_real_ip))


def _in_docker_container() -> bool:
    return (os.getenv("AUTOCLIP_IN_DOCKER") or "").strip() == "1" or os.path.exists("/.dockerenv")


def _parse_proc_net_route_gateway(route_text: str) -> str | None:
    """Extract the IPv4 default gateway address from Linux ``/proc/net/route`` content."""
    for line in route_text.splitlines()[1:]:
        fields = line.strip().split()
        if len(fields) < 4:
            continue
        destination, gateway_hex, flags_hex = fields[1], fields[2], fields[3]
        if destination != "00000000":
            continue
        try:
            flags = int(flags_hex, 16)
            gw_int = int(gateway_hex, 16)
        except ValueError:
            continue
        # RTF_GATEWAY (0x2) marks an active gateway route.
        if not (flags & 0x2) or gw_int == 0:
            continue
        return socket.inet_ntoa(struct.pack("<L", gw_int))
    return None


@functools.lru_cache(maxsize=1)
def _docker_bridge_gateway_ip() -> str | None:
    """Return this container's unique default bridge gateway IP (process-cached)."""
    try:
        with open("/proc/net/route", encoding="utf-8") as fh:
            return _parse_proc_net_route_gateway(fh.read())
    except OSError:
        return None


def _is_docker_host_loopback(scope: Scope) -> bool:
    """Allow host-to-container traffic arriving strictly from this container's Docker default gateway."""
    if not _in_docker_container():
        return False
    gateway_ip = _docker_bridge_gateway_ip()
    if not gateway_ip:
        return False
    client = scope.get("client")
    if not client or not isinstance(client, (tuple, list)) or not client[0]:
        return False
    peer = str(client[0]).strip().lower().strip("[]")
    return peer == gateway_ip


def is_local_request(scope: Scope) -> bool:
    """Return True when the request comes from this PC (loopback or Docker host gateway) and was not proxied from outside."""
    return (is_loopback_client(scope) or _is_docker_host_loopback(scope)) and not _has_non_loopback_forwarded_client(scope)


def _raw_header(scope: Scope, name: bytes) -> bytes:
    for key, value in scope.get("headers") or ():
        if key == name:
            return bytes(value).strip()
    return b""


def extract_presented_token(scope: Scope) -> bytes:
    """Return the raw header token bytes (HTTP headers are latin-1 on the wire, clients may send UTF-8)."""
    auth = _raw_header(scope, b"authorization")
    if auth[:7].lower() == b"bearer ":
        return auth[7:].strip()
    return _raw_header(scope, b"x-autoclip-token")


def token_matches(scope: Scope, expected: str) -> bool:
    """Constant-time comparison of the header token with ``expected`` as bytes (non-ASCII safe)."""
    presented = extract_presented_token(scope)
    return bool(presented) and hmac.compare_digest(presented, expected.encode("utf-8"))


def _media_cookie_value(token: str) -> bytes:
    return hmac.new(token.encode("utf-8"), _MEDIA_COOKIE_CONTEXT, hashlib.sha256).hexdigest().encode("ascii")


def _media_cookie_matches(scope: Scope, expected: bytes) -> bool:
    for part in _raw_header(scope, b"cookie").split(b";"):
        name, separator, value = part.strip().partition(b"=")
        if separator and name == _MEDIA_COOKIE_NAME.encode("ascii") and hmac.compare_digest(value.strip(), expected):
            return True
    return False


def _is_https(scope: Scope) -> bool:
    forwarded = _header(scope, b"x-forwarded-proto").split(",", 1)[0].strip().lower()
    return scope.get("scheme") == "https" or forwarded == "https"


def _with_media_cookie(scope: Scope, send: Send, value: bytes) -> Send:
    cookie = f"{_MEDIA_COOKIE_NAME}={value.decode('ascii')}; HttpOnly; SameSite=Strict; Path=/api"
    if _is_https(scope):
        cookie += "; Secure"

    async def send_with_cookie(message) -> None:
        if message["type"] == "http.response.start":
            message = {**message, "headers": [*(message.get("headers") or ()), (b"set-cookie", cookie.encode("ascii"))]}
        await send(message)

    return send_with_cookie


class ApiTokenAuthMiddleware:
    """Pure ASGI authentication guard protecting all ``/api/*`` endpoints."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path") or "")
        if not path.startswith("/api/") or path in _PUBLIC_API_PATHS:
            await self.app(scope, receive, send)
            return

        if scope["type"] == "http" and str(scope.get("method") or "GET").upper() == "OPTIONS":
            await self.app(scope, receive, send)
            return

        configured_token = (os.getenv("AUTOCLIP_API_TOKEN") or "").strip()
        if configured_token:
            is_http = scope["type"] == "http"
            cookie_value = _media_cookie_value(configured_token)
            if token_matches(scope, configured_token):
                if is_http and not _media_cookie_matches(scope, cookie_value):
                    send = _with_media_cookie(scope, send, cookie_value)
            elif (
                is_http
                and str(scope.get("method") or "GET").upper() in ("GET", "HEAD")
                and _media_cookie_matches(scope, cookie_value)
            ):
                pass  # media preview: cookie proves an earlier header-authenticated session
            else:
                await self._reject(
                    scope,
                    receive,
                    send,
                    status_code=401,
                    detail="유효한 API 액세스 토큰이 필요합니다",
                    error_code="authentication",
                )
                return
            await self.app(scope, receive, send)
            return

        if is_local_request(scope):
            await self.app(scope, receive, send)
            return

        if (os.getenv("AUTOCLIP_ALLOW_UNAUTHENTICATED_LAN") or "").strip() == "1":
            await self.app(scope, receive, send)
            return

        await self._reject(
            scope,
            receive,
            send,
            status_code=403,
            detail="로컬이 아닌 곳에서 접근하려면 AUTOCLIP_API_TOKEN 환경 변수를 설정해야 합니다",
            error_code="permission_denied",
        )

    async def _reject(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        *,
        status_code: int,
        detail: str,
        error_code: str,
    ) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        response = JSONResponse(
            status_code=status_code,
            content={"detail": detail, "error_code": error_code},
            headers={"WWW-Authenticate": "Bearer"} if status_code == 401 else None,
        )
        await response(scope, receive, send)
