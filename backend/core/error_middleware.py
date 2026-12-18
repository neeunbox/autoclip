"""
통합 오류 처리 미들웨어
FastAPI 애플리케이션에 통합 오류 처리 메커니즘을 제공
"""
import re

import logging
import traceback
import time
import asyncio
import functools
from typing import Union
from contextlib import contextmanager
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..utils.error_handler import AutoClipsException, ErrorCategory, ErrorLevel
from ..services.exceptions import ServiceError

logger = logging.getLogger(__name__)


class ErrorResponse:
    """통합 오류 응답 형식"""
    
    def __init__(self, 
                 error_code: str,
                 message: str,
                 details: dict = None,
                 request_id: str = None):
        self.error_code = error_code
        self.message = message
        self.details = details or {}
        self.request_id = request_id
        self.timestamp = None
    
    def to_dict(self) -> dict:
        return {
            "error": {
                "code": self.error_code,
                "message": self.message,
                "details": self.details,
                "request_id": self.request_id,
                "timestamp": self.timestamp
            }
        }


def create_error_response(
    status_code: int,
    error_code: str,
    message: str,
    details: dict = None,
    request_id: str = None,
    *,
    detail=None,
) -> JSONResponse:
    """통합 형식의 오류 응답을 만든다.

    D6: always expose a top-level FastAPI-compatible ``detail`` so frontend
    ``errorText`` (reads ``response.data.detail``) keeps the human message
    instead of falling back to an Axios status-code sentence.
    """
    response = ErrorResponse(error_code, message, details, request_id)
    response.timestamp = time.time()
    content = response.to_dict()
    if detail is not None:
        content["detail"] = detail
    elif isinstance(message, str) and message:
        content["detail"] = message
    return JSONResponse(
        status_code=status_code,
        content=content,
    )


async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """전역 예외 핸들러"""
    request_id = getattr(request.state, 'request_id', None)
    
    # 예외 상세를 기록한다. 검증 오류의 str()에는 잘린 input이 포함되므로 키의 꼬리 부분을 먼저 지워야 한다.
    from backend.core.log_redaction import redact_text
    logger.error(
        "처리되지 않은 예외: %s: %s",
        type(exc).__name__,
        redact_text(str(exc)),
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
            "traceback": redact_text(traceback.format_exc()),
        }
    )
    if not isinstance(exc, (HTTPException, RequestValidationError, StarletteHTTPException)):
        try:
            import sentry_sdk
            sentry_sdk.capture_exception(exc)
        except Exception:
            pass
    
    # 예외 유형에 따라 다른 오류 응답을 반환
    if isinstance(exc, AutoClipsException):
        return handle_autoclips_exception(exc, request_id)
    elif isinstance(exc, ServiceError):
        return handle_service_error(exc, request_id)
    elif isinstance(exc, HTTPException):
        return handle_http_exception(exc, request_id)
    elif isinstance(exc, RequestValidationError):
        return handle_validation_error(exc, request_id)
    elif isinstance(exc, StarletteHTTPException):
        return handle_starlette_http_exception(exc, request_id)
    else:
        return handle_generic_exception(exc, request_id)


def handle_autoclips_exception(exc: AutoClipsException, request_id: str = None) -> JSONResponse:
    """AutoClipsException 처리"""
    status_code = get_status_code_for_category(exc.category)
    
    return create_error_response(
        status_code=status_code,
        error_code=f"AUTOCLIPS_{exc.category.value}",
        message=exc.message,
        details=exc.details,
        request_id=request_id
    )


def handle_service_error(exc: ServiceError, request_id: str = None) -> JSONResponse:
    """ServiceError 처리"""
    status_code = get_status_code_for_service_error(exc.error_code)
    
    return create_error_response(
        status_code=status_code,
        error_code=exc.error_code.value,
        message=exc.message,
        details=exc.details,
        request_id=request_id
    )


def handle_http_exception(exc: HTTPException, request_id: str = None) -> JSONResponse:
    """HTTPException 처리 — redact secrets that may appear in detail strings."""
    detail = exc.detail
    if isinstance(detail, (dict, list)):
        detail = _redact_validation_value(detail)
    elif isinstance(detail, str):
        from backend.core.log_redaction import redact_text
        detail = redact_text(detail)
    message = detail if isinstance(detail, str) else "요청 실패"
    return create_error_response(
        status_code=exc.status_code,
        error_code=f"HTTP_{exc.status_code}",
        message=message,
        details={"detail": detail} if not isinstance(detail, str) else None,
        request_id=request_id,
        detail=detail,
    )


async def http_exception_handler_safe(request: Request, exc: HTTPException) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    return handle_http_exception(exc, request_id)


# Credential-bearing keys that must never appear in 422 / HTTP error bodies.
_SECRET_KEYS = frozenset({
    "api_key", "apikey", "api-key", "access_token", "access-token",
    "authorization", "password", "secret", "secret_key", "token",
    "x-api-key", "x-goog-api-key", "http_headers", "extra_body", "_http_headers_text", "_extra_body_text",
})


def _redact_validation_value(value):
    """Strip credential fields from Pydantic/FastAPI error `input` / `ctx` trees."""
    from backend.core.log_redaction import redact_text
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if str(key).lower() in _SECRET_KEYS:
                out[key] = "[REDACTED]"
            else:
                out[key] = _redact_validation_value(item)
        return out
    if isinstance(value, (list, tuple)):
        return [_redact_validation_value(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    # Pydantic puts raw Exception objects in ctx["error"] — stringify, then redact.
    return redact_text(str(value))


def _loc_is_secret(loc) -> bool:
    return any(str(part).lower() in _SECRET_KEYS for part in (loc or ()))


_CJK = re.compile(r"[\u4e00-\u9fff\uac00-\ud7a3]")
_PYDANTIC_PREFIXES = ("Value error, ", "Assertion failed, ")
_TYPE_HINTS = {
    "missing": "필수 항목이 비어 있습니다. 채운 뒤 저장하세요",
    "string_type": "여기에는 텍스트를 입력해야 합니다",
    "int_parsing": "여기에는 정수를 입력해야 합니다", "int_type": "여기에는 정수를 입력해야 합니다",
    "float_parsing": "여기에는 숫자를 입력해야 합니다", "float_type": "여기에는 숫자를 입력해야 합니다",
    "bool_parsing": "여기에서는 예 또는 아니요만 선택할 수 있습니다", "bool_type": "여기에서는 예 또는 아니요만 선택할 수 있습니다",
    "literal_error": "선택 항목이 허용 범위를 벗어났습니다. 다시 선택하세요", "enum": "선택 항목이 허용 범위를 벗어났습니다. 다시 선택하세요",
    "json_invalid": "요청 내용 형식이 올바르지 않습니다. 페이지를 새로고침한 뒤 다시 시도하세요",
    "list_type": "여기의 형식이 올바르지 않습니다. 다시 선택하세요", "dict_type": "여기의 형식이 올바르지 않습니다. 다시 입력하세요",
    "model_type": "여기의 형식이 올바르지 않습니다. 다시 입력하세요",
    "url_parsing": "주소 형식이 올바르지 않습니다. http(s)://로 시작하는 전체 주소를 입력하세요", "url_scheme": "주소 형식이 올바르지 않습니다. http(s)://로 시작하는 전체 주소를 입력하세요",
}


def validation_message(error: dict) -> str:
    """Beginner-readable Chinese message for one pydantic error; never quotes the input."""
    kind = str(error.get("type") or "")
    loc = error.get("loc", ())
    msg = str(error.get("msg") or "")
    for prefix in _PYDANTIC_PREFIXES:
        if msg.startswith(prefix):
            msg = msg[len(prefix):]
    if any(str(part) in {"http_headers", "extra_body"} for part in loc):
        return "사용자 지정 요청 설정 형식이 올바르지 않습니다. JSON과 예약 필드를 확인하세요"
    if _loc_is_secret(loc):
        if kind == "string_too_long":
            return "키가 너무 깁니다. 잘못 붙여넣지 않았는지 확인하세요"
        if kind == "missing":
            return "키를 입력하세요"
        return "키 형식이 올바르지 않습니다. 다시 붙여넣으세요"
    if kind == "string_too_long":
        limit = (error.get("ctx") or {}).get("max_length")
        return f"내용이 너무 깁니다(최대 {limit}자). 잘못 붙여넣지 않았는지 확인하세요" if limit else "내용이 너무 깁니다. 잘못 붙여넣지 않았는지 확인하세요"
    if kind == "string_too_short":
        return "내용이 너무 짧습니다. 보완한 뒤 저장하세요"
    if _CJK.search(msg):
        return msg  # our own validators already speak Chinese
    return _TYPE_HINTS.get(kind) or "입력한 내용의 형식이 올바르지 않습니다. 확인한 뒤 다시 시도하세요"


def handle_validation_error(exc: RequestValidationError, request_id: str = None) -> JSONResponse:
    """요청 검증 오류 처리 — never echo credential-bearing `input` (beginner self-test 422 leak)."""
    errors = []
    for error in exc.errors():
        loc = error.get("loc", ())
        entry = {
            "field": ".".join(str(part) for part in loc),
            "message": validation_message(error),
            "type": error.get("type", ""),
            "loc": list(loc),
        }
        # D5: when loc points at api_key / password / …, wipe the string input
        # entirely — regex alone misses non sk-/AIza secrets.
        # E4: a credential field never echoes its input, whatever its type (str, number,
        # list, object) — the input is omitted outright, and so is ctx (it can quote it).
        if _loc_is_secret(loc):
            pass
        else:
            if "input" in error:
                entry["input"] = _redact_validation_value(error["input"])
            if "ctx" in error:
                entry["ctx"] = _redact_validation_value(error["ctx"])
        errors.append(entry)

    return create_error_response(
        status_code=422,
        error_code="VALIDATION_ERROR",
        message="요청 매개변수 검증 실패",
        details={"errors": errors},
        request_id=request_id,
        detail=errors,
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Registered explicitly so FastAPI's default handler (which echoes input) is replaced."""
    request_id = getattr(request.state, "request_id", None)
    return handle_validation_error(exc, request_id)


def handle_starlette_http_exception(exc: StarletteHTTPException, request_id: str = None) -> JSONResponse:
    """StarletteHTTPException 처리"""
    from backend.core.log_redaction import redact_text
    message = redact_text(str(exc.detail))
    return create_error_response(
        status_code=exc.status_code,
        error_code=f"STARLETTE_{exc.status_code}",
        message=message,
        request_id=request_id,
        detail=message,
    )


def handle_generic_exception(exc: Exception, request_id: str = None) -> JSONResponse:
    """일반 예외 처리"""
    return create_error_response(
        status_code=500,
        error_code="INTERNAL_SERVER_ERROR",
        message="서버 내부 오류",
        details={"exception_type": type(exc).__name__},
        request_id=request_id
    )


def get_status_code_for_category(category: ErrorCategory) -> int:
    """오류 분류에 따라 HTTP 상태 코드 가져오기"""
    status_mapping = {
        ErrorCategory.CONFIGURATION: 500,
        ErrorCategory.NETWORK: 503,
        ErrorCategory.API: 502,
        ErrorCategory.FILE_IO: 500,
        ErrorCategory.PROCESSING: 500,
        ErrorCategory.VALIDATION: 400,
        ErrorCategory.SYSTEM: 500
    }
    return status_mapping.get(category, 500)


def get_status_code_for_service_error(error_code) -> int:
    """서비스 오류 코드에 따라 HTTP 상태 코드 가져오기"""
    status_mapping = {
        "CONFIG_NOT_FOUND": 500,
        "CONFIG_INVALID": 500,
        "CONFIG_MISSING_REQUIRED": 500,
        "FILE_NOT_FOUND": 404,
        "FILE_PERMISSION_DENIED": 403,
        "FILE_CORRUPTED": 500,
        "PROCESSING_FAILED": 500,
        "STEP_EXECUTION_FAILED": 500,
        "PIPELINE_VALIDATION_FAILED": 400,
        "TASK_NOT_FOUND": 404,
        "TASK_ALREADY_RUNNING": 409,
        "TASK_CANCELLED": 410,
        "PROJECT_NOT_FOUND": 404,
        "PROJECT_ALREADY_EXISTS": 409,
        "SYSTEM_ERROR": 500,
        "NETWORK_ERROR": 503,
        "TIMEOUT_ERROR": 504,
        "CONCURRENT_ACCESS": 409,
        "LOCK_ACQUISITION_FAILED": 423,
        "UNKNOWN_ERROR": 500
    }
    return status_mapping.get(error_code.value, 500)


# 데코레이터: 자동 오류 처리


# 컨텍스트 매니저: 오류 컨텍스트
@contextmanager
def error_context(category: ErrorCategory, context_info: dict = None):
    """오류 컨텍스트 매니저"""
    try:
        yield
    except Exception as e:
        if isinstance(e, AutoClipsException):
            # 이미 사용자 정의 예외이므로 그대로 던진다
            raise
        else:
            # 사용자 정의 예외로 변환
            details = context_info or {}
            details["original_exception_type"] = type(e).__name__
            
            raise AutoClipsException(
                message=str(e),
                category=category,
                details=details,
                original_exception=e
            )
