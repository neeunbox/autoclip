"""Access-control guard for sensitive configuration endpoints (/api/v1/settings/*).

Policy (GitHub #1240):
- When ``AUTOCLIP_API_TOKEN`` is set: every request must present a matching token via
  ``Authorization: Bearer <token>`` or ``X-AutoClip-Token: <token>`` (constant-time comparison).
  Missing or mismatched tokens return HTTP 401. The media cookie accepted for ``GET`` previews by
  ``api_auth`` is never accepted here.
- When ``AUTOCLIP_API_TOKEN`` is unset: only requests from this PC (loopback, the Docker host
  gateway, or in-process ASGI ``testclient``, without non-loopback forwarding headers) are
  permitted. Other requests return HTTP 403 even with ``AUTOCLIP_ALLOW_UNAUTHENTICATED_LAN=1``.
  Token and local-peer checks live in ``api_auth`` and are shared with the global middleware.
"""
from __future__ import annotations

import ipaddress
import logging
import os

from fastapi import HTTPException, Request

from backend.core.api_auth import is_local_request, token_matches

logger = logging.getLogger(__name__)


def configured_api_token() -> str:
    return (os.getenv("AUTOCLIP_API_TOKEN") or "").strip()


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    cleaned = host.strip().lower()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    if "%" in cleaned:
        cleaned = cleaned.split("%", 1)[0]
    if cleaned in {"localhost", "127.0.0.1", "::1"}:
        return True
    try:
        addr = ipaddress.ip_address(cleaned)
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
            return addr.ipv4_mapped.is_loopback
        return addr.is_loopback
    except ValueError:
        return False


def require_settings_access(request: Request) -> None:
    """FastAPI dependency enforcing token auth or local-only access on /api/v1/settings/*."""
    expected = configured_api_token()
    if expected:
        if not token_matches(request.scope, expected):
            raise HTTPException(
                status_code=401,
                detail="인증되지 않음: 유효한 AUTOCLIP_API_TOKEN을 제공하세요(Authorization: Bearer 또는 X-AutoClip-Token)",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return

    if not is_local_request(request.scope):
        raise HTTPException(
            status_code=403,
            detail="로컬 PC가 아닌 주소에서의 설정 인터페이스 접근은 금지되어 있습니다: 서버에서 AUTOCLIP_API_TOKEN 환경 변수를 설정한 뒤 다시 시도하세요",
        )


def warn_if_non_loopback_without_token(host: str | None = None) -> bool:
    """Log a clear startup warning if bound to a non-loopback host without AUTOCLIP_API_TOKEN."""
    bind_host = (host or os.getenv("AUTOCLIP_HOST") or os.getenv("AUTOCLIP_BIND_HOST") or "").strip()
    if not bind_host or is_loopback_host(bind_host):
        return False
    if configured_api_token():
        return False
    logger.warning(
        "SECURITY WARNING: AutoClip is bound to non-loopback host '%s' without AUTOCLIP_API_TOKEN. "
        "Non-loopback requests to /api/v1/settings/* will be rejected with HTTP 403. "
        "Set AUTOCLIP_API_TOKEN if remote configuration access is required.",
        bind_host,
    )
    return True
