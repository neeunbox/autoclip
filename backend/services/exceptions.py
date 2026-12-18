"""
서비스 예외 체계
통합 예외 처리 메커니즘
"""

import logging
from typing import Optional, Dict, Any
from enum import Enum

logger = logging.getLogger(__name__)


class ErrorCode(Enum):
    """오류 코드 열거형"""
    # 설정 관련 오류
    CONFIG_NOT_FOUND = "CONFIG_NOT_FOUND"
    CONFIG_INVALID = "CONFIG_INVALID"
    CONFIG_MISSING_REQUIRED = "CONFIG_MISSING_REQUIRED"
    
    # 파일 관련 오류
    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    FILE_PERMISSION_DENIED = "FILE_PERMISSION_DENIED"
    FILE_CORRUPTED = "FILE_CORRUPTED"
    
    # 처리 관련 오류
    PROCESSING_FAILED = "PROCESSING_FAILED"
    STEP_EXECUTION_FAILED = "STEP_EXECUTION_FAILED"
    PIPELINE_VALIDATION_FAILED = "PIPELINE_VALIDATION_FAILED"
    
    # 작업 관련 오류
    TASK_NOT_FOUND = "TASK_NOT_FOUND"
    TASK_ALREADY_RUNNING = "TASK_ALREADY_RUNNING"
    TASK_CANCELLED = "TASK_CANCELLED"
    
    # 프로젝트 관련 오류
    PROJECT_NOT_FOUND = "PROJECT_NOT_FOUND"
    PROJECT_ALREADY_EXISTS = "PROJECT_ALREADY_EXISTS"
    
    # 시스템 관련 오류
    SYSTEM_ERROR = "SYSTEM_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"
    TIMEOUT_ERROR = "TIMEOUT_ERROR"
    
    # 동시성 관련 오류
    CONCURRENT_ACCESS = "CONCURRENT_ACCESS"
    LOCK_ACQUISITION_FAILED = "LOCK_ACQUISITION_FAILED"
    
    # 알 수 없는 오류
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


class ServiceError(Exception):
    """서비스 예외 기본 클래스"""
    
    def __init__(self, 
                 message: str,
                 error_code: ErrorCode = ErrorCode.UNKNOWN_ERROR,
                 details: Optional[Dict[str, Any]] = None,
                 cause: Optional[Exception] = None):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        self.cause = cause
        self.timestamp = None  # 하위 클래스에서 설정됨
        
        # 오류 로그 기록
        self._log_error()
    
    def _log_error(self):
        """오류 로그 기록"""
        log_message = f"ServiceError: {self.error_code.value} - {self.message}"
        if self.details:
            log_message += f" | Details: {self.details}"
        if self.cause:
            log_message += f" | Cause: {self.cause}"
        
        logger.error(log_message)
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리 형식으로 변환"""
        return {
            "error_code": self.error_code.value,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None
        }


class ConfigurationError(ServiceError):
    """설정 관련 오류"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
        super().__init__(message, ErrorCode.CONFIG_INVALID, details, cause)


class FileOperationError(ServiceError):
    """파일 작업 관련 오류"""
    
    def __init__(self, message: str, file_path: Optional[str] = None, details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
        if file_path:
            details = details or {}
            details["file_path"] = file_path
        super().__init__(message, ErrorCode.FILE_NOT_FOUND, details, cause)


class ProcessingError(ServiceError):
    """처리 관련 오류"""
    
    def __init__(self, message: str, step_name: Optional[str] = None, details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
        if step_name:
            details = details or {}
            details["step_name"] = step_name
        super().__init__(message, ErrorCode.PROCESSING_FAILED, details, cause)


class TaskError(ServiceError):
    """작업 관련 오류"""
    
    def __init__(self, message: str, task_id: Optional[str] = None, details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
        if task_id:
            details = details or {}
            details["task_id"] = task_id
        super().__init__(message, ErrorCode.TASK_NOT_FOUND, details, cause)


class ProjectError(ServiceError):
    """프로젝트 관련 오류"""
    
    def __init__(self, message: str, project_id: Optional[str] = None, details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
        if project_id:
            details = details or {}
            details["project_id"] = project_id
        super().__init__(message, ErrorCode.PROJECT_NOT_FOUND, details, cause)


class ConcurrentError(ServiceError):
    """동시성 관련 오류"""
    
    def __init__(self, message: str, resource: Optional[str] = None, details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
        if resource:
            details = details or {}
            details["resource"] = resource
        super().__init__(message, ErrorCode.CONCURRENT_ACCESS, details, cause)


class SystemError(ServiceError):
    """시스템 관련 오류"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
        super().__init__(message, ErrorCode.SYSTEM_ERROR, details, cause)


def handle_service_error(func):
    """서비스 오류 처리 데코레이터"""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ServiceError:
            # ServiceError 다시 던지기
            raise
        except Exception as e:
            # 그 밖의 예외를 ServiceError로 감싸기
            logger.error(f"처리되지 않은 예외: {e}")
            raise SystemError(f"시스템 오류: {str(e)}", cause=e)
    return wrapper


def create_error_response(error: ServiceError) -> Dict[str, Any]:
    """오류 응답 생성"""
    return {
        "success": False,
        "error": error.to_dict()
    }


