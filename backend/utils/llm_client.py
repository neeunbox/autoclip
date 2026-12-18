"""
대형 모델 클라이언트 - 호환성 래퍼, 새 LLM 매니저를 사용합니다
"""
from backend.core.failure_attribution import ModelResponseInvalid  
import json
import os
import re
from typing import Dict, Any, List
from collections.abc import Generator

# 가져오기 문제 수정
try:
    from ..core.shared_config import MODEL_NAME
except ImportError:
    # 상대 가져오기가 실패하면 절대 가져오기를 시도
    import sys
    from pathlib import Path
    backend_path = Path(__file__).parent.parent
    if str(backend_path) not in sys.path:
        sys.path.insert(0, str(backend_path))
    from core.shared_config import MODEL_NAME

# 새 LLM 매니저 가져오기
try:
    from ..core.llm_manager import get_llm_manager
except ImportError:
    # 상대 가져오기가 실패하면 절대 가져오기를 시도
    import sys
    from pathlib import Path
    backend_path = Path(__file__).parent.parent
    if str(backend_path) not in sys.path:
        sys.path.insert(0, str(backend_path))
    from core.llm_manager import get_llm_manager

from backend.core.llm_telemetry import sanitize_exception_text, log_safe_exception
from backend.core.failure_logging import failure_logger
from backend.core.job_budget import JobDurationExceeded
from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted

logger = failure_logger(__name__)

_THINK_BLOCK_RE = re.compile(
    r'<(?:think|thought|thinking)\b[^>]*>[\s\S]*?</(?:think|thought|thinking)>',
    re.IGNORECASE,
)
_OPEN_THINK_TAG_RE = re.compile(r'<(?:think|thought|thinking)\b[^>]*>', re.IGNORECASE)
_FENCED_JSON_RE = re.compile(r'```(?:json)?\s*([\s\S]*?)\s*```', re.IGNORECASE)


def strip_thinking_blocks(text: str) -> str:
    """Strip <think>/<thought>/<thinking> reasoning blocks emitted by local & hybrid models."""
    cleaned = _THINK_BLOCK_RE.sub('', str(text or '')).strip()
    if cleaned and _OPEN_THINK_TAG_RE.search(cleaned):
        # Some local models emit an unclosed <think> before a fenced block or JSON payload.
        cleaned = _OPEN_THINK_TAG_RE.sub('', cleaned).strip()
    return cleaned

class LLMClient:
    """LLM 클라이언트 - 호환성 래퍼"""
    
    def __init__(self):
        self.model = MODEL_NAME
        self.llm_manager = get_llm_manager()
    
    def call(self, prompt: str, input_data: Any = None, **kwargs) -> str:
        """
        대형 모델 API 호출 - 새 LLM 매니저 사용
        
        Args:
            prompt: 프롬프트
            input_data: 입력 데이터
            
        Returns:
            모델 응답 텍스트
        """
        try:
            return self.llm_manager.call(prompt, input_data, **kwargs)
        except (JobDurationExceeded, JobStopped, ProjectDeleted, ServiceRestarted):
            raise
        except Exception as e:
            logger.error("LLM 호출 실패: %s", sanitize_exception_text(e))
            raise log_safe_exception(e) from None
    
    def call_with_retry(self, prompt: str, input_data: Any = None, max_retries: int = 3, **kwargs) -> str:
        """
        재시도 메커니즘이 있는 API 호출
        
        Args:
            prompt: 프롬프트
            input_data: 입력 데이터
            max_retries: 최대 재시도 횟수
            
        Returns:
            모델 응답 텍스트
        """
        try:
            return self.llm_manager.call_with_retry(prompt, input_data, max_retries, **kwargs)
        except (JobDurationExceeded, JobStopped, ProjectDeleted, ServiceRestarted, ModelResponseInvalid):
            raise
        except Exception as e:
            logger.error("LLM 재시도 호출 실패: %s", sanitize_exception_text(e))
            raise log_safe_exception(e) from None
    
    def _preprocess_llm_response(self, response: str) -> str:
        """
        LLM 응답을 전처리하여 흔한 비-JSON 내용을 제거합니다
        """
        # 앞부분의 제목과 설명 문구 제거
        lines = response.split('\n')
        json_start = -1
        
        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith('[') or stripped.startswith('{'):
                json_start = i
                break
        
        if json_start >= 0:
            response = '\n'.join(lines[json_start:])
        
        # 끝부분의 비-JSON 내용 제거
        if '```' in response:
            # ```가 여러 개 있으면 첫 번째 앞의 내용만 취함
            parts = response.split('```')
            if len(parts) > 1:
                response = parts[0]
        
        return response.strip()
    
    
    def _validate_json_structure(self, parsed_data: Any) -> bool:
        """
        JSON 구조의 유효성을 검증합니다
        """
        try:
            if not isinstance(parsed_data, list):
                logger.error(f"응답이 배열 형식이 아닙니다. 실제 타입: {type(parsed_data)}")
                return False
            
            for i, item in enumerate(parsed_data):
                if not isinstance(item, dict):
                    logger.error(f"{i}번째 요소가 객체 형식이 아닙니다. 실제 타입: {type(item)}")
                    return False
                    
                # 기본 필드 확인(필요에 따라 조정 가능)
                if 'outline' in item or 'start_time' in item or 'end_time' in item:
                    required_fields = ['outline', 'start_time', 'end_time']
                    for field in required_fields:
                        if field not in item:
                            logger.error(f"{i}번째 요소에 필수 필드가 없습니다: {field}")
                            return False
        except Exception as e:
            logger.error("JSON 구조 검증 중 오류: %s", sanitize_exception_text(e))
            return False
        
        return True
    
    def parse_json_response(self, response: str) -> Any:
        """
        Markdown 형식이 섞여 있을 수 있는 텍스트에서 JSON 객체를 파싱합니다.
        이 함수는 다단계 오류 허용 메커니즘을 갖습니다:
        1. 응답을 전처리하여 비-JSON 내용을 제거합니다.
        2. Markdown 코드 블록에서 먼저 추출합니다.
        3. 실패하면 (정제 후) 응답 전체를 직접 파싱해 봅니다.
        4. 다시 실패하면 범용 정규식으로 JSON을 찾아 파싱합니다.
        5. 마지막으로 흔한 JSON 오류를 고친 뒤 파싱을 시도합니다.
        """
        
        def sanitize_string(s: str) -> str:
            """강화된 정제 함수, JSON 파싱을 실패시킬 수 있는 문자를 제거합니다"""
            # BOM 표시 제거
            s = s.lstrip('\ufeff')
            # 앞뒤 공백 제거
            s = s.strip()
            # 있을 수 있는 제어 문자 제거(필요한 줄바꿈과 탭은 유지)
            s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', s)
            return s
        
        def fix_common_json_errors(json_str: str) -> str:
            """흔한 JSON 형식 오류를 고칩니다"""
            # 디버깅용으로 원본 문자열 기록
            original_str = json_str
            
            # 1. 쉼표 누락 수정
            json_str = re.sub(r'}\s*{', '},{', json_str)
            json_str = re.sub(r']\s*\[', '],[', json_str)
            
            # 2. 객체 사이의 쉼표 누락 수정(더 정밀한 패턴)
            json_str = re.sub(r'}\s*\n\s*{', '},\n{', json_str)
            
            # 3. 불필요한 쉼표 수정
            json_str = re.sub(r',\s*}', '}', json_str)
            json_str = re.sub(r',\s*]', ']', json_str)
            
            # 4. 작은따옴표를 큰따옴표로 수정
            json_str = re.sub(r"'([^']*?)'\s*:", r'"\1":', json_str)
            json_str = re.sub(r":\s*'([^']*?)'", r': "\1"', json_str)
            
            # 5. 따옴표 없는 필드 이름 수정(객체 시작/쉼표 뒤의 따옴표 없는 키만 매칭해, 이미 따옴표가 있는 키나 문자열 값 속의 콜론을 깨뜨리지 않음)
            json_str = re.sub(r'([{,]\s*)([a-zA-Z_][a-zA-Z0-9_]*)\s*:', r'\1"\2":', json_str)
            
            # 6. 줄바꿈 문제 수정
            json_str = re.sub(r'\n\s*\n', '\n', json_str)
            
            # 7. 배열과 객체가 올바르게 닫혔는지 확인
            # 중괄호와 대괄호 개수 세기
            open_braces = json_str.count('{')
            close_braces = json_str.count('}')
            open_brackets = json_str.count('[')
            close_brackets = json_str.count(']')
            
            # 괄호가 맞지 않으면 수정을 시도
            if open_braces > close_braces:
                json_str += '}' * (open_braces - close_braces)
            if open_brackets > close_brackets:
                json_str += ']' * (open_brackets - close_brackets)
            
            # 수정 과정 기록
            if json_str != original_str:
                logger.debug("JSON 수정 전 length=%s", len(original_str))
                logger.debug("JSON 수정 후 length=%s", len(json_str))
            
            return json_str

        response = strip_thinking_blocks(response)

        # 1. Markdown 코드 블록에서 먼저 추출 시도(_preprocess_llm_response가 ```를 자르기 전에 해야 함)
        for match in _FENCED_JSON_RE.finditer(response):
            json_str = sanitize_string(match.group(1))
            if not json_str:
                continue
            try:
                return json.loads(json_str)
            except json.JSONDecodeError as e:
                logger.warning("Markdown에서 추출한 내용의 파싱 실패 (%s length=%s), 수정 후 다시 파싱을 시도합니다.", sanitize_exception_text(e), len(json_str))
                try:
                    fixed_json = fix_common_json_errors(json_str)
                    return json.loads(fixed_json)
                except json.JSONDecodeError:
                    continue

        # 2. 응답 전체를 직접 파싱 시도
        try:
            sanitized_response = sanitize_string(response)
            if sanitized_response:
                return json.loads(sanitized_response)
        except json.JSONDecodeError:
            pass

        # 3. 처음 나오는 유효한 JSON 배열/객체를 정밀 스캔(본문의 [1]이나 {note} 때문에 탐욕 정규식이 잘못 잘리는 것을 방지)
        sanitized_full = sanitize_string(response)
        decoder = json.JSONDecoder()
        scan_index = 0
        while scan_index < len(sanitized_full):
            if sanitized_full[scan_index] in '{[':
                try:
                    parsed_obj, _ = decoder.raw_decode(sanitized_full, scan_index)
                    if isinstance(parsed_obj, (dict, list)):
                        return parsed_obj
                except json.JSONDecodeError:
                    pass
            scan_index += 1

        # 4. 응답을 전처리해 비-JSON 내용을 제거한 뒤 다시 시도
        preprocessed = self._preprocess_llm_response(response)
        logger.debug("전처리 후 응답 length=%s", len(preprocessed))
        try:
            sanitized_response = sanitize_string(preprocessed)
            if sanitized_response:
                return json.loads(sanitized_response)
        except json.JSONDecodeError:
            # 5. 마지막 시도: 범용 정규식으로 찾아 흔한 JSON 오류를 수정
            logger.warning("응답 직접 파싱에 실패해 범용 정규식으로 JSON 찾기를 시도합니다...")
            matched_candidate = False
            for candidate in (preprocessed, response):
                json_match = re.search(r'\[[\s\S]*\]|\{[\s\S]*\}', candidate, re.DOTALL)
                if not json_match:
                    continue
                matched_candidate = True
                json_str = sanitize_string(json_match.group())
                try:
                    return json.loads(json_str)
                except json.JSONDecodeError:
                    try:
                        fixed_json = fix_common_json_errors(json_str)
                        return json.loads(fixed_json)
                    except json.JSONDecodeError as final_e:
                        logger.error("최종 파싱 시도 실패: %s length=%s", sanitize_exception_text(final_e), len(response))
            if matched_candidate:
                # the model answered (200) with content that is not JSON: a model failure.
                raise ModelResponseInvalid(f"응답에서 올바른 JSON 을 파싱할 수 없음 length={len(response)}") from None

            # 범용 정규식으로도 못 찾으면 완전히 실패 처리
            raise ModelResponseInvalid(f"응답에서 올바른 JSON 을 파싱할 수 없음 length={len(response)}") from None
    
    def get_current_provider_info(self) -> Dict[str, Any]:
        """현재 제공자 정보를 가져옵니다"""
        return self.llm_manager.get_current_provider_info()
