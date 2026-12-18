"""
Step 1: 개요 추출 - 전사 텍스트에서 구조적인 개요를 추출합니다
"""
import json
import re
from typing import List, Dict, Any, Optional
from pathlib import Path

# 의존성 가져오기
from ..utils.llm_client import LLMClient
from ..utils.text_processor import TextProcessor
from ..core.shared_config import PROMPT_FILES, METADATA_DIR
from .failures import (
    MODEL_CALL_MESSAGES,
    PipelineFailure, HINT_CHECK_LLM, HINT_SUBTITLE, looks_like_llm_setup_error, llm_key_failure,
    http_status_of, model_call_error_code,
)

from backend.core.llm_telemetry import sanitize_exception_text, log_safe_exception
from backend.core.failure_logging import failure_logger, chunk_failure_context

logger = failure_logger(__name__)

_MIN_SPLIT_CHARS = 800
_MIN_SPLIT_HALF_CHARS = 100
_MAX_SPLIT_DEPTH = 1
_CONTEXT_TOO_LONG_TOKENS = (
    "context_length_exceeded",
    "maximum context length",
    "too many tokens",
    "prompt is too long",
    "request too large",
    "payload too large",
    "input length",
    "context window",
)


_NON_SPLITTABLE_UPSTREAM_TYPES = frozenset({
    "invalid_key",
    "insufficient_quota",
    "permission_denied",
    "model_not_found",
    "bad_endpoint",
})
_TRUNCATED_FINISH_REASONS = frozenset({"length", "max_tokens", "max_output_tokens"})


def is_splittable_chunk_error(exc: BaseException) -> bool:
    """True when an LLM call failed due to timeout, truncation, or oversized context."""
    from backend.core.job_budget import JobDurationExceeded
    from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted
    from backend.core.upstream_errors import UpstreamErrorType, classify_exception, http_error_parts

    if isinstance(exc, (JobStopped, ProjectDeleted, ServiceRestarted, JobDurationExceeded)):
        return False
    info = classify_exception(exc)
    if info.error_type.value in _NON_SPLITTABLE_UPSTREAM_TYPES:
        return False
    if isinstance(exc, TimeoutError):
        return True
    if info.error_type in {UpstreamErrorType.TIMEOUT, UpstreamErrorType.OUTPUT_TRUNCATED}:
        return True
    status, body = http_error_parts(exc)
    if status is None:
        status = http_status_of(exc)
    if status == 413:
        return True
    haystack = f"{type(exc).__name__} {exc} {body}".lower()
    return any(tok in haystack for tok in _CONTEXT_TOO_LONG_TOKENS)


def _split_chunk_text(text: str) -> Optional[tuple[str, str]]:
    if len(text) < _MIN_SPLIT_CHARS:
        return None
    mid = len(text) // 2
    lo = len(text) // 4
    hi = (len(text) * 3) // 4
    left_nl = text.rfind("\n", lo, mid + 1)
    right_nl = text.find("\n", mid, hi + 1)
    if left_nl != -1 and right_nl != -1:
        cut = left_nl if (mid - left_nl) <= (right_nl - mid) else right_nl
    elif left_nl != -1:
        cut = left_nl
    elif right_nl != -1:
        cut = right_nl
    else:
        cut = mid
    first = text[:cut].strip()
    second = text[cut:].strip()
    if len(first) < _MIN_SPLIT_HALF_CHARS or len(second) < _MIN_SPLIT_HALF_CHARS:
        return None
    return first, second

class OutlineExtractor:
    """개요 추출기(리팩터링 버전)"""
    
    def __init__(self, metadata_dir: Path = None, prompt_files: Dict = None):
        self.llm_client = LLMClient()
        self.text_processor = TextProcessor()
        
        # 전달받은 metadata_dir 또는 기본값을 사용
        if metadata_dir is None:
            metadata_dir = METADATA_DIR
        self.metadata_dir = metadata_dir
        
        # 전달받은 prompt_files 또는 기본값을 사용
        if prompt_files is None:
            prompt_files = PROMPT_FILES
        
        # 프롬프트 로드
        with open(prompt_files['outline'], 'r', encoding='utf-8') as f:
            self.outline_prompt = f.read()
            
        # 중간 텍스트 블록을 저장할 디렉터리 생성
        self.chunks_dir = self.metadata_dir / "step1_chunks"
        self.chunks_dir.mkdir(parents=True, exist_ok=True)
        # 중간 SRT 블록을 저장할 디렉터리 생성
        self.srt_chunks_dir = self.metadata_dir / "step1_srt_chunks"
        self.srt_chunks_dir.mkdir(parents=True, exist_ok=True)

    def extract_outline(self, srt_path: Path) -> List[Dict]:
        """
        SRT 파일에서 영상 개요를 추출합니다
        
        Args:
            srt_path: SRT 파일 경로
            
        Returns:
            영상 개요 리스트
        """
        logger.info("영상 개요 추출을 시작합니다...")
        
        # 1. SRT 파일 파싱. 빈 자막 / 파싱 실패는 파이프라인을 실패시켜야 하며, 조용히 []를 반환해 뒤에서 0 클립으로 끝나게 해서는 안 됩니다
        try:
            srt_data = self.text_processor.parse_srt(srt_path)
        except Exception as e:
            logger.error(f"SRT 파일 파싱 실패: {sanitize_exception_text(e)}")
            raise PipelineFailure("SUBTITLE", f"자막 파일을 해석할 수 없습니다: {sanitize_exception_text(e)}", HINT_SUBTITLE) from e
        if not srt_data:
            logger.warning("SRT 파일이 비어 있거나 파싱에 실패했습니다")
            raise PipelineFailure("SUBTITLE", "자막 파일이 비어 있어 분석할 텍스트가 없습니다.", HINT_SUBTITLE, code="transcription_empty")
            
        # 1.5 길이 프로필: 짧은 영상에 팟캐스트 파라미터를 그대로 쓰면 안 됩니다(#59). 디스크에 써서 step2 / step3가 재사용
        from .quality import profile_from_srt, save_profile
        from backend.core.job_budget import adapt_clip_job_for_duration, touch_clip_job_progress
        profile = profile_from_srt(srt_data)
        adapt_clip_job_for_duration(profile.total_sec)
        save_profile(profile, self.metadata_dir)
        outline_prompt = self.outline_prompt + profile.prompt_hint()
        logger.info(f"길이 프로필: {profile.tier}, 총 길이 {profile.total_sec:.0f}s, 권장 주제 수 {profile.topics_hint}")

        # 2. 시간 기준 지능형 분할(짧은 / 중간 영상은 통째로 한 블록, 긴 영상은 ~30분당 한 블록)
        interval = 30 if profile.tier == "long" else max(1, int(profile.total_sec // 60) + 1)
        chunks = self.text_processor.chunk_srt_data(srt_data, interval_minutes=interval)
        # 로컬/호환 인터페이스는 유효 분할 상한을 2000으로 낮춥니다. step2는 여기서 디스크에 쓴 자막 블록을 읽고 더 나누지 않습니다.
        from .settings import effective_chunk_size
        chunk_chars = effective_chunk_size()
        chunks = self.text_processor.limit_srt_chunk_size(chunks, chunk_chars)
        logger.info(f"텍스트를 ~{interval}분/블록으로 분할, 블록당 상한 {chunk_chars}자, 총 {len(chunks)}개 블록")
        
        # 3. 텍스트 블록과 SRT 블록을 중간 파일로 저장
        chunk_files = self._save_chunks_to_files(chunks)
        self._save_srt_chunks(chunks)
        
        all_outlines = []
        failed_chunks = 0
        last_error: Optional[BaseException] = None
        
        # 4. 각 텍스트 블록마다 독립적으로 모델 호출(병렬, 결과는 블록 순서대로)
        from backend.core.llm_degrade import chunk_call_budget
        from . import shard_cache

        call, cache_route = None, None
        if chunk_files:
            call, cache_route = shard_cache.pin_call_route(self.llm_client.call_with_retry)

        @chunk_call_budget()
        @chunk_failure_context("step1_outline")
        def outline_chunk(item):
            from backend.core.job_budget import JobDurationExceeded
            from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted, checkpoint
            from backend.core.result_retry import MAX_ATTEMPTS, classify_for_retry

            stop_errors = (JobStopped, ProjectDeleted, ServiceRestarted, JobDurationExceeded)
            i, chunk_file = item
            logger.info(f"{i+1}/{len(chunks)}번째 텍스트 블록 처리 중")
            try:
                with open(chunk_file, 'r', encoding='utf-8') as f:
                    chunk_text = f.read()
            except Exception as e:
                e = log_safe_exception(e)
                logger.error(f"{i+1}번째 텍스트 블록 처리 실패: {sanitize_exception_text(e)}")
                return [], e

            def _outline_text(text: str, depth: int = 0):
                from backend.core import llm_usage
                from backend.core.llm_degrade import fail_fast_on_timeout, single_attempt_cap

                cache_generation = shard_cache.generation(self.metadata_dir)
                logical_key = shard_cache.make_key(
                    engine='legacy_step1',
                    engine_version=1,
                    source={'srt': srt_data},
                    prompt=outline_prompt,
                    payload={'text': text},
                    window={
                        'chunk_index': i,
                        'depth': depth,
                        'content_hash': shard_cache.digest(text),
                    },
                    route=cache_route,
                    generation=cache_generation,
                )

                def cached_validate(value):
                    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
                        raise ValueError('cached outline is invalid')
                    for item in value:
                        if (
                            set(item) != {'title', 'subtopics', 'chunk_index'}
                            or not isinstance(item['title'], str)
                            or not item['title'].strip()
                            or type(item['chunk_index']) is not int
                            or not isinstance(item['subtopics'], list)
                            or not all(isinstance(topic, str) for topic in item['subtopics'])
                        ):
                            raise ValueError('cached outline fields are invalid')
                    return value

                cached_outline = shard_cache.load(
                    self.metadata_dir,
                    logical_key,
                    validate=cached_validate,
                )
                if cached_outline is not None:
                    return cached_outline, None

                halves = _split_chunk_text(text) if depth < _MAX_SPLIT_DEPTH else None
                can_split = halves is not None
                local_error: Exception | None = None
                attempts_for_slice = 1 if depth > 0 else MAX_ATTEMPTS
                for attempt in range(attempts_for_slice):
                    checkpoint()
                    llm_usage.set_last_finish_reason(None)
                    try:
                        # Reserve shared CHUNK_CALL_CAP (6) budget:
                        # - depth == 0: fail fast on TIMEOUT only so halves can run while 429/5xx degrade normally.
                        # - depth > 0: cap each half to 1 attempt so a failing left half never starves the right half.
                        with fail_fast_on_timeout(can_split), single_attempt_cap(depth > 0):
                            response = call(outline_prompt, {"text": text})
                    except stop_errors:
                        raise
                    except Exception as raw_err:
                        splittable = can_split and is_splittable_chunk_error(raw_err)
                        e = log_safe_exception(raw_err)
                        local_error = e
                        if splittable and halves is not None:
                            logger.warning(
                                "%d번째 텍스트 블록이 시간 초과 또는 길이 초과를 일으켜(depth=%d, %d자) 반으로 나눠 재시도합니다",
                                i + 1, depth + 1, len(text),
                            )
                            left_out, left_err = _outline_text(halves[0], depth + 1)
                            right_out, right_err = _outline_text(halves[1], depth + 1)
                            combined = left_out + right_out
                            if combined:
                                return combined, None
                            return [], (left_err or right_err or e)
                        _kind, retryable = classify_for_retry(e)
                        logger.error(f"{i+1}번째 텍스트 블록 처리 실패: {sanitize_exception_text(e)}")
                        if not retryable:
                            return [], e
                        if attempt >= attempts_for_slice - 1:
                            return [], e
                        continue
                    if not response:
                        if can_split and halves is not None and llm_usage.last_finish_reason() in _TRUNCATED_FINISH_REASONS:
                            logger.warning(
                                "%d번째 텍스트 블록이 빈 잘림 응답을 반환해(depth=%d, %d자) 반으로 나눠 재시도합니다",
                                i + 1, depth + 1, len(text),
                            )
                            left_out, left_err = _outline_text(halves[0], depth + 1)
                            right_out, right_err = _outline_text(halves[1], depth + 1)
                            combined = left_out + right_out
                            if combined:
                                return combined, None
                            return [], (left_err or right_err)
                        logger.warning(f"{i+1}번째 텍스트 블록 처리 중 빈 응답이 반환되었습니다")
                        if attempt >= attempts_for_slice - 1:
                            return [], None
                        continue
                    parsed = self._parse_outline_response(response, i)
                    if parsed:
                        shard_cache.store(
                            self.metadata_dir,
                            logical_key,
                            parsed,
                            validate=cached_validate,
                        )
                        touch_clip_job_progress()
                        return parsed, None
                    if can_split and halves is not None and llm_usage.last_finish_reason() in _TRUNCATED_FINISH_REASONS:
                        logger.warning(
                            "%d번째 텍스트 블록의 출력이 잘려(depth=%d, %d자) 반으로 나눠 재시도합니다",
                            i + 1, depth + 1, len(text),
                        )
                        left_out, left_err = _outline_text(halves[0], depth + 1)
                        right_out, right_err = _outline_text(halves[1], depth + 1)
                        combined = left_out + right_out
                        if combined:
                            return combined, None
                        return [], (left_err or right_err)
                    if attempt >= attempts_for_slice - 1:
                        return [], None
                return [], local_error

            from backend.core.llm_degrade import chunk_call_budget
            with chunk_call_budget():
                return _outline_text(chunk_text, 0)

        from .concurrency import map_chunks
        for parsed_outlines, error in map_chunks(outline_chunk, enumerate(chunk_files)):
            # 블록 하나의 실패는 계속 진행해도 됩니다(긴 영상에서 한 블록이 가끔 시간 초과돼도 전체를 망치면 안 됨). 다만 기록은 남깁니다:
            # 전부 실패 = 제공자 / key / 모델이 잘못된 것이므로, 빈 개요를 내보내지 말고 반드시 오류를 내야 합니다
            if error is not None:
                failed_chunks += 1
                last_error = error
            all_outlines.extend(parsed_outlines)

        total_chunks = len(chunk_files)
        if total_chunks and failed_chunks == total_chunks:
            # Logs and user messages must both exclude the provider's raw text.
            logger.warning("개요 추출 실패: %s/%s개 텍스트 블록의 모델 호출이 모두 실패했습니다. 마지막 오류: %s: %s",
                           failed_chunks, total_chunks, type(last_error).__name__, sanitize_exception_text(last_error))
            detail = f"개요 추출 실패: 텍스트 블록 {failed_chunks}/{total_chunks}개의 모델 호출이 모두 실패했습니다."
            from backend.core.llm_retry import studio_code_for
            from backend.core.upstream_errors import (
                UpstreamErrorType,
                classify_exception,
                http_error_parts,
            )
            info = classify_exception(last_error) if last_error is not None else None
            status = None
            kind = ""
            if info is not None and last_error is not None:
                status, _body = http_error_parts(last_error)
                kind = info.error_type.value
            if info is not None and info.error_type is not UpstreamErrorType.UNKNOWN:
                raise PipelineFailure(
                    "ANALYZE", MODEL_CALL_MESSAGES["llm_auth_invalid"] if info.error_type is UpstreamErrorType.INVALID_KEY else info.hint_key, "",
                    code=studio_code_for(info.error_type, status),
                    http_status=status or http_status_of(last_error),
                    upstream_error_type=kind,
                ) from last_error
            if looks_like_llm_setup_error(str(http_error_parts(last_error)[1])):
                raise llm_key_failure("ANALYZE", detail) from last_error
            code = studio_code_for(info.error_type, status) if info is not None else model_call_error_code(last_error)
            fixed = MODEL_CALL_MESSAGES.get(code)
            if fixed:
                raise PipelineFailure(
                    "ANALYZE", fixed, "", code=code,
                    http_status=status, upstream_error_type=kind,
                ) from last_error
            raise PipelineFailure(
                "ANALYZE", detail, HINT_CHECK_LLM, code=code,
                http_status=status, upstream_error_type=kind,
            ) from last_error
        if failed_chunks:
            logger.warning(f"{failed_chunks}/{total_chunks}개 텍스트 블록이 실패해 나머지 블록으로 계속합니다. 마지막 오류: {sanitize_exception_text(last_error)}")
        
        # 5. 병합 및 중복 제거
        final_outlines = self._merge_outlines(all_outlines)
        if not final_outlines:
            raise PipelineFailure(
                "ANALYZE",
                f"모델이 반환한 내용을 개요로 해석할 수 없습니다(텍스트 블록 {total_chunks}개에서 유효한 주제를 얻지 못했습니다).",
                "더 강하거나 안정적인 모델(예: qwen-plus / gpt-4o-mini)로 바꿔 다시 시도하세요. 로컬 모델이라면 긴 중국어 텍스트를 지원하는지 확인하세요.",
                code="invalid_response",
            )
        
        logger.info(f"개요 추출 완료, 총 {len(final_outlines)}개 주제")
        return final_outlines

    def _save_chunks_to_files(self, chunks: List[Dict]) -> List[Path]:
        """텍스트 블록을 개별 .txt 파일로 저장"""
        chunk_files = []
        for chunk in chunks:
            chunk_index = chunk['chunk_index']
            text_content = chunk['text']
            file_path = self.chunks_dir / f"chunk_{chunk_index}.txt"
            
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(text_content)
            chunk_files.append(file_path)
        
        logger.info("모든 텍스트 블록을 저장했습니다")
        return chunk_files

    def _save_srt_chunks(self, chunks: List[Dict]):
        """SRT 데이터 블록을 개별 .json 파일로 저장"""
        for chunk in chunks:
            chunk_index = chunk['chunk_index']
            srt_entries = chunk['srt_entries']
            file_path = self.srt_chunks_dir / f"chunk_{chunk_index}.json"
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(srt_entries, f, ensure_ascii=False, indent=2)
        
        (self.srt_chunks_dir / "manifest.json").write_text(
            json.dumps([f"chunk_{chunk['chunk_index']}.json" for chunk in chunks]), encoding="utf-8"
        )
        logger.info("모든 SRT 블록을 저장했습니다")

    def _parse_outline_response(self, response: str, chunk_index: int) -> List[Dict]:
        """
        대형 모델의 개요 응답을 파싱합니다 (이전 버전과 동일하며 품질 검사는 없음)
        
        Args:
            response: 대형 모델 응답
            chunk_index: 현재 처리 중인 블록 인덱스
            
        Returns:
            파싱된 개요 구조
        """
        # 분류 프롬프트에 JSON과 Markdown 규약이 함께 있으므로, 하위 단계가 쓰는 구조로 통일합니다.
        from ..utils.llm_client import strip_thinking_blocks
        response = strip_thinking_blocks(response)
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", response.strip(), flags=re.IGNORECASE)
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            data = None
        if isinstance(data, list):
            return [
                {"title": item["title"].strip(),
                 "subtopics": [s.strip() for s in item.get("subtopics", []) if isinstance(s, str) and s.strip()],
                 "chunk_index": chunk_index}
                for item in data
                if isinstance(item, dict) and isinstance(item.get("title"), str)
                and item["title"].strip() and isinstance(item.get("subtopics", []), list)
            ]
        outlines = []
        lines = response.split('\n')
        current_outline = None
        
        for line in lines:
            line = line.strip()
            
            if re.match(r'^\d+\.\s*\*\*', line):
                if current_outline:
                    outlines.append(current_outline)
                
                topic_name = line.split('**')[1] if '**' in line else line.split('.', 1)[1].strip()
                current_outline = {
                    'title': topic_name,
                    'subtopics': [],
                    'chunk_index': chunk_index
                }
            
            elif line.startswith('-') and current_outline:
                subtopic = line[1:].strip()
                if subtopic and len(subtopic) <= 200:
                    current_outline['subtopics'].append(subtopic)
        
        if current_outline:
            outlines.append(current_outline)
        
        return outlines
    
    def _merge_outlines(self, outlines: List[Dict]) -> List[Dict]:
        """
        개요를 병합하고 중복을 제거하며, 가장 먼저 나온 버전을 남깁니다
        """
        unique_outlines = {}
        for outline in outlines:
            title = outline['title']
            if title not in unique_outlines:
                unique_outlines[title] = outline
        return list(unique_outlines.values())
    
    def save_outline(self, outlines: List[Dict], output_path: Optional[Path] = None) -> Path:
        """
        개요를 파일로 저장합니다
        """
        if output_path is None:
            output_path = self.metadata_dir / "step1_outline.json"
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(outlines, f, ensure_ascii=False, indent=2)
        
        logger.info("개요를 저장했습니다")
        return output_path
    

def run_step1_outline(srt_path: Path, metadata_dir: Path = None, output_path: Optional[Path] = None, prompt_files: Dict = None) -> List[Dict]:
    """
    Step 1 실행: 개요 추출
    """
    if metadata_dir is None:
        metadata_dir = METADATA_DIR
        
    extractor = OutlineExtractor(metadata_dir, prompt_files)
    outlines = extractor.extract_outline(srt_path)
    
    if output_path is None:
        output_path = metadata_dir / "step1_outline.json"
        
    extractor.save_outline(outlines, output_path)
    
    return outlines
