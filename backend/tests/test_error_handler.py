"""
오류 처리 시스템 단위 테스트
"""
import time
from unittest.mock import patch, MagicMock

import pytest
from backend.utils.error_handler import (
    AutoClipsException, APIError, NetworkError, ConfigurationError,
    FileIOError, ProcessingError, ValidationError,
    ErrorLevel, ErrorCategory, RetryConfig, CircuitBreaker,
    retry_with_backoff, error_context, ErrorHandler, safe_execute
)


class TestAutoClipsException:
    """기본 예외 클래스 테스트"""
    
    def test_exception_creation(self):
        """예외 생성 테스트"""
        error = AutoClipsException("테스트 오류", ErrorCategory.API)
        assert error.message == "테스트 오류"
        assert error.category == ErrorCategory.API
        assert error.level == ErrorLevel.ERROR
        assert error.timestamp > 0
    
    def test_exception_to_dict(self):
        """예외를 딕셔너리로 변환하는 테스트"""
        original_exception = ValueError("원본 오류")
        error = AutoClipsException(
            "테스트 오류", 
            ErrorCategory.API, 
            ErrorLevel.WARNING,
            {"detail": "상세 정보"},
            original_exception
        )
        
        error_dict = error.to_dict()
        assert error_dict["message"] == "테스트 오류"
        assert error_dict["category"] == "API"
        assert error_dict["level"] == "WARNING"
        assert error_dict["details"]["detail"] == "상세 정보"
        assert "원본 오류" in error_dict["original_exception"]
    
    def test_exception_str_representation(self):
        """예외의 문자열 표현 테스트"""
        error = AutoClipsException("테스트 오류", ErrorCategory.NETWORK)
        assert str(error) == "[NETWORK] 테스트 오류"


class TestSpecificExceptions:
    """개별 예외 클래스 테스트"""
    
    def test_api_error(self):
        """API 오류 테스트"""
        error = APIError("API 호출 실패", status_code=400)
        assert error.category == ErrorCategory.API
        assert error.details["status_code"] == 400
    
    def test_network_error(self):
        """네트워크 오류 테스트"""
        original_exception = ConnectionError("연결 실패")
        error = NetworkError("네트워크 오류", original_exception=original_exception)
        assert error.category == ErrorCategory.NETWORK
        assert error.original_exception == original_exception
    
    def test_file_io_error(self):
        """파일 입출력 오류 테스트"""
        error = FileIOError("파일 읽기 실패", file_path="/test/file.txt")
        assert error.category == ErrorCategory.FILE_IO
        assert error.details["file_path"] == "/test/file.txt"
    
    def test_processing_error(self):
        """처리 오류 테스트"""
        error = ProcessingError("처리 실패", step="Step 1")
        assert error.category == ErrorCategory.PROCESSING
        assert error.details["step"] == "Step 1"
    
    def test_validation_error(self):
        """검증 오류 테스트"""
        error = ValidationError("검증 실패", field="api_key")
        assert error.category == ErrorCategory.VALIDATION
        assert error.level == ErrorLevel.WARNING
        assert error.details["field"] == "api_key"


class TestRetryConfig:
    """재시도 설정 테스트"""
    
    def test_retry_config_defaults(self):
        """재시도 설정 기본값 테스트"""
        config = RetryConfig()
        assert config.max_retries == 3
        assert config.base_delay == 1.0
        assert config.max_delay == 60.0
        assert config.exponential_base == 2.0
        assert len(config.retryable_exceptions) > 0
    
    def test_retry_config_custom_values(self):
        """재시도 설정 사용자 지정 값 테스트"""
        config = RetryConfig(
            max_retries=5,
            base_delay=2.0,
            max_delay=120.0
        )
        assert config.max_retries == 5
        assert config.base_delay == 2.0
        assert config.max_delay == 120.0


class TestCircuitBreaker:
    """서킷 브레이커 테스트"""
    
    def test_circuit_breaker_initial_state(self):
        """서킷 브레이커 초기 상태 테스트"""
        cb = CircuitBreaker()
        assert cb.state == "CLOSED"
        assert cb.failure_count == 0
    
    def test_circuit_breaker_successful_call(self):
        """서킷 브레이커 호출 성공 테스트"""
        cb = CircuitBreaker()
        
        def success_func():
            return "success"
        
        result = cb.call(success_func)
        assert result == "success"
        assert cb.state == "CLOSED"
    
    def test_circuit_breaker_failure_threshold(self):
        """서킷 브레이커 실패 임계값 테스트"""
        cb = CircuitBreaker(failure_threshold=2)
        
        def failing_func():
            raise ValueError("테스트 실패")
        
        # 첫 번째 실패
        with patch('time.time', return_value=1000):
            with pytest.raises(ValueError):
                cb.call(failing_func)
            assert cb.state == "CLOSED"
            assert cb.failure_count == 1
        
        # 두 번째 실패로 차단 발생
        with patch('time.time', return_value=1001):
            with pytest.raises(ValueError):
                cb.call(failing_func)
            assert cb.state == "OPEN"
            assert cb.failure_count == 2
    
    def test_circuit_breaker_recovery(self):
        """서킷 브레이커 복구 테스트"""
        cb = CircuitBreaker(failure_threshold=1, recovery_timeout=1.0)
        
        def failing_func():
            raise ValueError("테스트 실패")
        
        # 차단 발생
        with patch('time.time', return_value=1000):
            with pytest.raises(ValueError):
                cb.call(failing_func)
            assert cb.state == "OPEN"
        
        # 복구 시간이 지나면 상태가 반개방으로 바뀐다
        with patch('time.time', return_value=1002):  # 복구 시간 초과
            def success_func():
                return "success"
            
            result = cb.call(success_func)
            assert result == "success"
            assert cb.state == "CLOSED"  # 성공하면 닫힌다


class TestRetryDecorator:
    """재시도 데코레이터 테스트"""
    
    def test_retry_success_on_first_try(self):
        """첫 시도에 성공하는 경우 테스트"""
        @retry_with_backoff()
        def success_func():
            return "success"
        
        result = success_func()
        assert result == "success"
    
    def test_retry_success_after_failures(self):
        """실패 후 재시도 성공 테스트"""
        call_count = 0
        
        @retry_with_backoff(RetryConfig(max_retries=2, base_delay=0.1))
        def failing_then_success():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise NetworkError("네트워크 오류")
            return "success"
        
        result = failing_then_success()
        assert result == "success"
        assert call_count == 3
    
    def test_retry_max_attempts_exceeded(self):
        """최대 재시도 횟수 초과 테스트"""
        @retry_with_backoff(RetryConfig(max_retries=1, base_delay=0.1))
        def always_failing():
            raise APIError("API 오류")
        
        with pytest.raises(APIError):
            always_failing()


class TestErrorContext:
    """오류 컨텍스트 관리자 테스트"""
    
    def test_error_context_no_exception(self):
        """예외가 없는 경우 테스트"""
        with error_context(ErrorCategory.API):
            result = "success"
        
        assert result == "success"
    
    def test_error_context_with_exception(self):
        """예외가 있는 경우 테스트"""
        with pytest.raises(APIError):
            with error_context(ErrorCategory.API):
                raise ValueError("원본 오류")
    
    def test_error_context_preserves_auto_clips_exception(self):
        """AutoClipsException 유지 테스트"""
        original_error = APIError("API 오류")
        with pytest.raises(APIError) as exc_info:
            with error_context(ErrorCategory.NETWORK):
                raise original_error
        
        assert exc_info.value == original_error


class TestErrorHandler:
    """오류 처리기 테스트"""
    
    def test_error_handler_initialization(self):
        """오류 처리기 초기화 테스트"""
        handler = ErrorHandler()
        assert len(handler.error_log) == 0
        assert len(handler.circuit_breakers) == 0
    
    def test_error_handler_handle_error(self):
        """오류 처리 테스트"""
        handler = ErrorHandler()
        error = APIError("테스트 API 오류")
        
        with patch('logging.Logger.error') as mock_logger:
            handler.handle_error(error, "테스트 컨텍스트")
            
            assert len(handler.error_log) == 1
            assert handler.error_log[0] == error
            mock_logger.assert_called_once()
    
    def test_error_handler_get_circuit_breaker(self):
        """서킷 브레이커 가져오기 테스트"""
        handler = ErrorHandler()
        
        cb1 = handler.get_circuit_breaker("test")
        cb2 = handler.get_circuit_breaker("test")
        
        assert cb1 is cb2  # 같은 이름은 같은 인스턴스를 반환한다
        assert len(handler.circuit_breakers) == 1
    
    def test_error_handler_get_error_summary(self):
        """오류 요약 가져오기 테스트"""
        handler = ErrorHandler()
        
        # 오류가 없을 때
        summary = handler.get_error_summary()
        assert summary["total_errors"] == 0
        
        # 오류가 있을 때
        handler.handle_error(APIError("API 오류1"))
        handler.handle_error(NetworkError("네트워크 오류"))
        handler.handle_error(APIError("API 오류2"))
        
        summary = handler.get_error_summary()
        assert summary["total_errors"] == 3
        assert summary["error_counts"]["API"] == 2
        assert summary["error_counts"]["NETWORK"] == 1
        assert summary["latest_error"] is not None
    
    def test_error_handler_clear_error_log(self):
        """오류 로그 비우기 테스트"""
        handler = ErrorHandler()
        handler.handle_error(APIError("테스트 오류"))
        assert len(handler.error_log) == 1
        
        handler.clear_error_log()
        assert len(handler.error_log) == 0


class TestSafeExecute:
    """안전 실행 함수 테스트"""
    
    def test_safe_execute_success(self):
        """정상 실행 테스트"""
        def success_func():
            return "success"
        
        result = safe_execute(success_func, context="테스트")
        assert result == "success"
    
    def test_safe_execute_with_retry(self):
        """재시도가 있는 실행 테스트"""
        call_count = 0
        
        def failing_then_success():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise NetworkError("네트워크 오류")
            return "success"
        
        retry_config = RetryConfig(max_retries=1, base_delay=0.1)
        result = safe_execute(failing_then_success, context="테스트", retry_config=retry_config)
        assert result == "success"
        assert call_count == 2
    
    def test_safe_execute_handles_auto_clips_exception(self):
        """AutoClipsException 처리 테스트"""
        def raise_auto_clips_error():
            raise APIError("API 오류")
        
        with pytest.raises(APIError):
            safe_execute(raise_auto_clips_error, context="테스트")
    
    def test_safe_execute_converts_generic_exception(self):
        """일반 예외 변환 테스트"""
        def raise_generic_error():
            raise ValueError("일반 오류")
        
        with pytest.raises(AutoClipsException) as exc_info:
            safe_execute(raise_generic_error, context="테스트")
        
        assert exc_info.value.category == ErrorCategory.SYSTEM
        assert "일반 오류" in str(exc_info.value)


# 테스트 보조 함수
def test_error_level_enum():
    """오류 수준 열거형 테스트"""
    assert ErrorLevel.DEBUG.value == "DEBUG"
    assert ErrorLevel.ERROR.value == "ERROR"
    assert ErrorLevel.CRITICAL.value == "CRITICAL"


def test_error_category_enum():
    """오류 분류 열거형 테스트"""
    assert ErrorCategory.API.value == "API"
    assert ErrorCategory.NETWORK.value == "NETWORK"
    assert ErrorCategory.CONFIGURATION.value == "CONFIGURATION"


if __name__ == '__main__':
    pytest.main([__file__]) 