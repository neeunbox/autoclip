"""
Step 2: 타임라인 추출 - 개요의 각 주제에 대해 구체적인 시간 구간을 찾습니다
"""
import json
import math
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
from collections import defaultdict, Counter

# 의존성 가져오기
from ..utils.llm_client import LLMClient
from ..utils.text_processor import TextProcessor
from .quality import to_seconds, to_srt_time, save_report
from .failures import PipelineFailure, http_status_of, timeline_failure_from_report
from ..core.shared_config import PROMPT_FILES, METADATA_DIR
from ..core.llm_degrade import chunk_call_budget

from backend.core.llm_telemetry import sanitize_exception_text
from backend.core.failure_logging import failure_logger, chunk_failure_context

logger = failure_logger(__name__)

class TimelineExtractor:
    """개요와 SRT 자막에서 정밀한 타임라인을 추출합니다"""
    
    def __init__(self, metadata_dir: Path = None, prompt_files: Dict = None):
        self.llm_client = LLMClient()
        self.text_processor = TextProcessor()
        
        # 전달받은 metadata_dir 또는 기본값을 사용
        if metadata_dir is None:
            metadata_dir = METADATA_DIR
        self.metadata_dir = metadata_dir
        
        # 프롬프트 로드
        prompt_files_to_use = prompt_files if prompt_files is not None else PROMPT_FILES
        self.prompt_files = prompt_files_to_use
        with open(prompt_files_to_use['timeline'], 'r', encoding='utf-8') as f:
            self.timeline_prompt = f.read()
            
        # SRT 블록 디렉터리
        self.srt_chunks_dir = self.metadata_dir / "step1_srt_chunks"
        self.timeline_chunks_dir = self.metadata_dir / "step2_timeline_chunks"
        self.llm_raw_output_dir = self.metadata_dir / "step2_llm_raw_output"

    def extract_timeline(
        self,
        outlines: List[Dict],
        *,
        chunk_budgets: Optional[Dict] = None,
        use_shard_cache: bool = True,
    ) -> List[Dict]:
        """
        주제 시간 구간을 추출합니다.
        새 버전의 특징:
        - 미리 분할된 SRT 기반
        - 블록 단위 일괄 처리
        - 원본 LLM 응답을 캐시해 중복 호출 방지
        - 각 블록의 처리 결과를 중간 파일로 저장해 견고성 강화
        """
        logger.info("주제 시간 구간 추출을 시작합니다...")
        # Counts and stable codes only: safe to share without subtitles, keys or paths.
        self.extraction_report = {"topics": len(outlines), "chunks": [], "parsed": 0, "output": 0}
        self._stamp_weak_local_timeline()
        # Clear this stage's previous-run result before any early failure.
        save_report({"step2": {"input": 0, "output": 0, "dropped": [], "merged": [],
                               "extended": 0, "trimmed": 0},
                     "step2_extraction": self.extraction_report}, self.metadata_dir)
        
        if not outlines:
            logger.warning("개요 데이터가 비어 있어 타임라인을 추출할 수 없습니다.")
            save_report({"step2_extraction": self.extraction_report}, self.metadata_dir)
            return []

        if not self.srt_chunks_dir.exists():
            logger.error("SRT 블록 디렉터리가 없습니다. 먼저 Step 1을 실행하세요.")
            self.extraction_report["chunks"] = [{"outcome": "missing_subtitles"}]
            save_report({"step2_extraction": self.extraction_report}, self.metadata_dir)
            return []

        # 1. 이 단계에 필요한 디렉터리 생성
        self.timeline_chunks_dir.mkdir(parents=True, exist_ok=True)
        self.llm_raw_output_dir.mkdir(parents=True, exist_ok=True)

        # 길이 프로필을 프롬프트에 덧붙임(프롬프트에 박혀 있는 90초 / 3–6분을 덮어씀)
        from .quality import load_profile
        profile = load_profile(self.metadata_dir)
        timeline_prompt = self.timeline_prompt + (profile.prompt_hint() if profile else "")

        # 2. chunk_index 기준으로 모든 개요를 그룹화
        outlines_by_chunk = defaultdict(list)
        for outline in outlines:
            chunk_index = outline.get('chunk_index')
            if chunk_index is not None:
                outlines_by_chunk[chunk_index].append(outline)
            else:
                self.extraction_report["chunks"].append({"outcome": "missing_subtitles", "topics": 1})
                logger.warning("  > 주제에 chunk_index가 없어 건너뜁니다.")

        all_timeline_data = []
        current_srt_entries = []
        # 3. 각 블록마다 독립적으로 모델 호출(병렬), 결과는 블록 순서대로 병합하고 독립 JSON 파일로도 저장
        import threading
        from .concurrency import map_chunks
        from . import shard_cache
        parse_lock = threading.Lock()
        if chunk_budgets is None:
            chunk_budgets = {}
        call, cache_route = shard_cache.pin_call_route(self.llm_client.call_with_retry)

        @chunk_failure_context("step2_timeline")
        def timeline_chunk(item):
            # Keep each ledger across whole-extraction retries, including workers.
            with chunk_call_budget(chunk_budgets.get(item[0])) as budget:
                chunk_budgets[item[0]] = budget
                return extract_chunk(item)

        def extract_chunk(item):
            chunk_index, chunk_outlines = item
            srt_entries, parsed = [], []
            logger.info(f"블록 {chunk_index} 처리, {len(chunk_outlines)}개 주제 포함...")
            chunk_report = {"index": chunk_index, "topics": len(chunk_outlines),
                            "attempts": 0, "outcome": "missing_subtitles"}
            
            # 결과 파일은 진단용일 뿐이며, 이번 반환값은 이번에 검증에 성공한 블록으로만 구성됩니다
            chunk_output_path = self.timeline_chunks_dir / f"chunk_{chunk_index}.json"

            from backend.core.job_budget import JobDurationExceeded
            from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted, checkpoint
            stop_errors = (JobStopped, ProjectDeleted, ServiceRestarted, JobDurationExceeded)

            try:
                cache_generation = shard_cache.generation(self.metadata_dir)
                # 먼저 해당 SRT 블록 파일을 로드합니다. 캐시 사용 여부와 관계없이 이 정보가 필요합니다
                srt_chunk_path = self.srt_chunks_dir / f"chunk_{chunk_index}.json"
                if not srt_chunk_path.exists():
                    logger.warning("  > 해당 SRT 블록 파일을 찾을 수 없어 블록 전체를 건너뜁니다.")
                    return chunk_report, srt_entries, parsed
                
                with open(srt_chunk_path, 'r', encoding='utf-8') as f:
                    srt_chunk_data = json.load(f)

                if not srt_chunk_data:
                    logger.warning("  > SRT 블록 파일이 비어 있어 블록 전체를 건너뜁니다.")
                    return chunk_report, srt_entries, parsed

                srt_entries = srt_chunk_data
                llm_cache_path = self.llm_raw_output_dir / f"chunk_{chunk_index}.txt"
                cached = llm_cache_path.exists()
                if cached:
                    from backend.services.studio.pipeline_resume import model_matches, read_stamp

                    stamp = read_stamp(self.metadata_dir)
                    if stamp is not None and not model_matches(stamp, self.prompt_files):
                        cached = False
                chunk_report["source"] = "cache" if cached else "model"

                from backend.core import llm_usage
                from backend.core.llm_degrade import fail_fast_on_timeout, single_attempt_cap
                from backend.core.result_retry import MAX_ATTEMPTS
                from backend.core.upstream_errors import classify_exception
                from .step1_outline import (
                    _TRUNCATED_FINISH_REASONS,
                    is_splittable_chunk_error,
                )

                outline_payload = [{"title": o.get("title"), "subtopics": o.get("subtopics")} for o in chunk_outlines]

                def _format_srt_entries(entries: List[Dict[str, Any]]) -> str:
                    return "\n\n".join(
                        f"{sub['index']}\n{sub['start_time']} --> {sub['end_time']}\n{sub['text']}"
                        for sub in entries
                    )

                def _split_srt_entries(entries: List[Dict[str, Any]]) -> Optional[tuple[List[Dict[str, Any]], List[Dict[str, Any]]]]:
                    if len(entries) < 8:
                        return None
                    mid = len(entries) // 2
                    overlap = 2
                    left = entries[:min(len(entries), mid + overlap)]
                    right = entries[max(0, mid - overlap):]
                    if len(left) >= len(entries) or len(right) >= len(entries):
                        return None
                    return left, right

                def cached_validate(value):
                    if (
                        not isinstance(value, list)
                        or not value
                        or not all(isinstance(item, dict) for item in value)
                    ):
                        raise ValueError('cached timeline is invalid')
                    required = {'outline', 'start_time', 'end_time', 'chunk_index'}
                    for item in value:
                        if not required.issubset(item):
                            raise ValueError('cached timeline fields are missing')
                        if (
                            not isinstance(item['outline'], str)
                            or not item['outline'].strip()
                            or type(item['chunk_index']) is not int
                            or item['chunk_index'] != chunk_index
                            or not isinstance(item['start_time'], str)
                            or not isinstance(item['end_time'], str)
                            or not self._validate_time_format(item['start_time'])
                            or not self._validate_time_format(item['end_time'])
                            or self._timeline_seconds(item['end_time'])
                            <= self._timeline_seconds(item['start_time'])
                        ):
                            raise ValueError('cached timeline fields are invalid')
                    return value

                def _run_srt_slice(
                    entries: List[Dict[str, Any]],
                    *,
                    use_cache: bool,
                    depth: int,
                    slice_label: str,
                ) -> tuple[List[Dict[str, Any]], Optional[dict], bool]:
                    slice_start = entries[0]['start_time']
                    slice_end = entries[-1]['end_time']
                    srt_text = _format_srt_entries(entries)
                    input_data = {"outline": outline_payload, "srt_text": srt_text}
                    shard_key = shard_cache.make_key(
                        engine='legacy_step2',
                        engine_version=1,
                        source=srt_chunk_data,
                        prompt=timeline_prompt,
                        payload=input_data,
                        window={
                            'chunk_index': chunk_index,
                            'depth': depth,
                            'slice_label': slice_label,
                            'content_hash': shard_cache.digest(entries),
                        },
                        route=cache_route,
                        generation=cache_generation,
                    )

                    shard_cached = (
                        shard_cache.load(
                            self.metadata_dir,
                            shard_key,
                            validate=cached_validate,
                        )
                        if use_shard_cache
                        else None
                    )
                    if shard_cached is not None:
                        chunk_report["source"] = "cache"
                        chunk_report["outcome"] = "parsed"
                        return shard_cached, None, True

                    halves = _split_srt_entries(entries) if (not use_cache and depth < 1 and len(srt_text) >= 800) else None
                    can_split = halves is not None
                    attempts = 1 if (use_cache or depth > 0) else MAX_ATTEMPTS
                    slice_failure: Optional[dict] = None

                    def _split_and_merge() -> tuple[List[Dict[str, Any]], Optional[dict], bool]:
                        assert halves is not None
                        left_items, left_fail, left_complete = _run_srt_slice(
                            halves[0], use_cache=False, depth=depth + 1, slice_label=f"{slice_label}_a"
                        )
                        right_items, right_fail, right_complete = _run_srt_slice(
                            halves[1], use_cache=False, depth=depth + 1, slice_label=f"{slice_label}_b"
                        )
                        merged: List[Dict[str, Any]] = []
                        seen_keys: set[tuple[str, str, str]] = set()
                        for entry in left_items + right_items:
                            key = (
                                str(entry.get("outline") or ""),
                                str(entry.get("start_time") or ""),
                                str(entry.get("end_time") or ""),
                            )
                            if key not in seen_keys:
                                seen_keys.add(key)
                                merged.append(entry)
                        if merged:
                            return merged, None, left_complete and right_complete
                        return [], (left_fail or right_fail), False

                    for retry_count in range(attempts):
                        checkpoint()
                        raw_response = ""
                        try:
                            chunk_report["attempts"] += 1
                            if use_cache:
                                raw_response = llm_cache_path.read_text(encoding='utf-8')
                            else:
                                llm_usage.set_last_finish_reason(None)
                                try:
                                    with fail_fast_on_timeout(can_split), single_attempt_cap(depth > 0):
                                        raw_response = call(timeline_prompt, input_data)
                                except stop_errors:
                                    raise
                                except Exception as call_error:
                                    if can_split and is_splittable_chunk_error(call_error):
                                        logger.warning(
                                            "블록 %s 타임라인 추출이 시간 초과 또는 길이 초과를 일으켜(%d건/%d자) 반으로 나눠 재시도합니다",
                                            chunk_index, len(entries), len(srt_text),
                                        )
                                        merged, split_fail, complete = _split_and_merge()
                                        if merged:
                                            return merged, None, complete
                                        if split_fail:
                                            return [], split_fail, False
                                    # The client already retries transport failures. Do not
                                    # multiply its request budget by the JSON repair loop.
                                    from backend.core.llm_retry import studio_code_for
                                    from backend.core.upstream_errors import http_error_parts
                                    info = classify_exception(call_error)
                                    status, _body = http_error_parts(call_error)
                                    if status is None:
                                        status = http_status_of(call_error)
                                    slice_failure = {
                                        "outcome": "call_failed",
                                        "error_code": studio_code_for(info.error_type, status),
                                        "upstream_error_type": info.error_type.value,
                                    }
                                    if status is not None:
                                        slice_failure["http_status"] = status
                                    logger.error("블록 %s 모델 호출 실패: %s", chunk_index, sanitize_exception_text(call_error))
                                    break
                                if raw_response:
                                    cache_file = self.llm_raw_output_dir / f"chunk_{slice_label}_attempt_{retry_count}.txt"
                                    cache_file.write_text(raw_response, encoding='utf-8')
                            if not raw_response:
                                if (
                                    not use_cache
                                    and can_split
                                    and llm_usage.last_finish_reason() in _TRUNCATED_FINISH_REASONS
                                ):
                                    logger.warning(
                                        "블록 %s 타임라인이 빈 잘림 응답을 반환해(%d건/%d자) 반으로 나눠 재시도합니다",
                                        chunk_index, len(entries), len(srt_text),
                                    )
                                    merged, split_fail, complete = _split_and_merge()
                                    if merged:
                                        return merged, None, complete
                                    if split_fail:
                                        return [], split_fail, False
                                chunk_report["outcome"] = "empty_response"
                                logger.warning("블록 %s 응답이 비어 있어 건너뜁니다", chunk_index)
                                break
                            with parse_lock:  # the parser reports through instance state
                                parsed_items = self._parse_and_validate_response(
                                    raw_response, slice_start, slice_end, chunk_index
                                )
                                chunk_report.update(self._last_parse_diagnostics)
                            if parsed_items:
                                if use_shard_cache:
                                    shard_cache.store(
                                        self.metadata_dir,
                                        shard_key,
                                        parsed_items,
                                        validate=cached_validate,
                                    )
                                return parsed_items, None, True
                            if (
                                not use_cache
                                and can_split
                                and llm_usage.last_finish_reason() in _TRUNCATED_FINISH_REASONS
                            ):
                                logger.warning(
                                    "블록 %s 타임라인 출력이 잘려(%d건/%d자) 반으로 나눠 재시도합니다",
                                    chunk_index, len(entries), len(srt_text),
                                )
                                merged, split_fail, complete = _split_and_merge()
                                if merged:
                                    return merged, None, complete
                                if split_fail:
                                    return [], split_fail, False
                                break
                            input_data['additional_instruction'] = (
                                "유효한 JSON 배열만 반환하고 영문 큰따옴표를 사용하세요. 시작·종료 시간은 현재 자막 블록의 것을 인용해야 하며 종료는 시작보다 늦어야 합니다."
                            )
                        except stop_errors:
                            raise
                        except Exception as parse_error:
                            chunk_report["outcome"] = "chunk_error"
                            logger.error("블록 %s %s번째 파싱 실패: %s", chunk_index, retry_count + 1, sanitize_exception_text(parse_error))
                        if retry_count == attempts - 1:
                            self._save_debug_response(raw_response, chunk_index, "final_parse_failure")
                            logger.warning("블록 %s에 유효한 타임라인이 없습니다%s", chunk_index, "(캐시 무효)" if use_cache else "")
                    return [], slice_failure, False

                root_input = {
                    "outline": outline_payload,
                    "srt_text": _format_srt_entries(srt_chunk_data),
                }
                root_shard_key = shard_cache.make_key(
                    engine='legacy_step2',
                    engine_version=1,
                    source=srt_chunk_data,
                    prompt=timeline_prompt,
                    payload=root_input,
                    window={
                        'chunk_index': chunk_index,
                        'depth': 0,
                        'slice_label': str(chunk_index),
                        'content_hash': shard_cache.digest(srt_chunk_data),
                    },
                    route=cache_route,
                    generation=cache_generation,
                )
                parsed_items, failure_info, complete = _run_srt_slice(
                    srt_chunk_data, use_cache=cached, depth=0, slice_label=str(chunk_index)
                )
                if parsed_items:
                    from backend.core.job_budget import touch_clip_job_progress
                    touch_clip_job_progress()
                    chunk_report["outcome"] = "parsed"
                    parsed = parsed_items
                    if use_shard_cache and complete:
                        shard_cache.store(
                            self.metadata_dir,
                            root_shard_key,
                            parsed_items,
                            validate=cached_validate,
                        )
                    try:
                        chunk_output_path.write_text(
                            json.dumps(parsed_items, ensure_ascii=False, indent=2), encoding='utf-8'
                        )
                    except Exception as write_error:
                        logger.warning("블록 %s 진단 결과 쓰기 실패: %s", chunk_index, sanitize_exception_text(write_error))
                elif failure_info:
                    chunk_report.update(failure_info)

            except stop_errors:
                raise
            except Exception as e:
                chunk_report["outcome"] = "chunk_error"
                logger.error(f"  > 블록 {chunk_index} 처리 중 오류: {sanitize_exception_text(e)}")
                return chunk_report, srt_entries, parsed
            return chunk_report, srt_entries, parsed

        for chunk_report, srt_entries, parsed in map_chunks(timeline_chunk, outlines_by_chunk.items()):
            self.extraction_report["chunks"].append(chunk_report)
            current_srt_entries.extend(srt_entries)
            all_timeline_data.extend(parsed)
        
        logger.info("이번에 %s개 주제를 성공적으로 추출했습니다.", len(all_timeline_data))
        self.extraction_report["parsed"] = len(all_timeline_data)

        # 최종 정렬: 모든 결과를 반환하기 전에 시작 시간 기준으로 전역 정렬
        if all_timeline_data:
            logger.info("시작 시간 기준으로 모든 주제를 최종 정렬합니다...")
            try:
                # text_processor로 시간 문자열을 초로 변환해 올바르게 정렬
                all_timeline_data.sort(key=lambda x: self.text_processor.time_to_seconds(x['start_time']))
                logger.info("정렬 완료.")
                
                # 모든 클립에 시간 순서대로 고정 ID 부여
                logger.info("모든 클립에 시간 순서대로 고정 ID를 부여합니다...")
                for i, timeline_item in enumerate(all_timeline_data):
                    timeline_item['id'] = str(i + 1)
                logger.info(f"{len(all_timeline_data)}개 클립에 고정 ID를 부여했습니다(1-{len(all_timeline_data)})")
                
            except Exception as e:
                logger.error(f"최종 결과 정렬 중 오류: {sanitize_exception_text(e)}. 정렬되지 않은 결과를 반환합니다.")

        # 5. 프로그램 보정: 자막 경계 정렬 / 길이 상·하한 / 중복 병합(docs/QUALITY_AND_PUBLISH_PLAN.md 라인 1-B)
        if all_timeline_data:
            try:
                from .quality import SHORT_MIN_CLIP_SEC, profile_from_srt, refine_timeline
                import dataclasses
                srt_entries = sorted(current_srt_entries, key=lambda cue: to_seconds(cue["start_time"]))
                effective_profile = profile or profile_from_srt(srt_entries)
                refined, report = refine_timeline(all_timeline_data, srt_entries, effective_profile)
                if not refined and (len(all_timeline_data) >= 2 or profile is None) and effective_profile.min_clip_sec > SHORT_MIN_CLIP_SEC:
                    relaxed = dataclasses.replace(effective_profile, min_clip_sec=SHORT_MIN_CLIP_SEC)
                    refined, report = refine_timeline(all_timeline_data, srt_entries, relaxed)
                    if refined:
                        report["relaxed_min_clip_sec"] = SHORT_MIN_CLIP_SEC
                        logger.info(
                            "타임라인 보정에서 최소 길이를 %ss → %ss로 완화, %d개 구간 유지",
                            effective_profile.min_clip_sec, SHORT_MIN_CLIP_SEC, len(refined),
                        )
                save_report({"step2": report}, self.metadata_dir)
                self.extraction_report["minimum_seconds"] = report["profile"]["min_clip_sec"]
                self.extraction_report["total_seconds"] = report["profile"]["total_sec"]
                self.extraction_report["filtered"] = len(report["dropped"])
                logger.info(
                    f"타임라인 보정: {report['input']} → {report['output']}개 구간, "
                    f"병합 {len(report['merged'])}, 폐기 {len(report['dropped'])}, "
                    f"연장 {report['extended']}, 절단 {report['trimmed']}, "
                    f"스냅 오프셋 p90={report.get('snap_offset_p90', 0)}s"
                )
                all_timeline_data = refined
            except Exception as e:  # noqa: BLE001
                logger.error("타임라인 보정 실패: %s", sanitize_exception_text(e))
                self.extraction_report["refinement_failed"] = True
                save_report({"step2_extraction": self.extraction_report}, self.metadata_dir)
                raise PipelineFailure("ANALYZE", "타임라인 자막 경계 보정에 실패해 이번에는 검증되지 않은 구간을 내보내지 않음.",
                                      "원본 소재는 보존됨. 원인 파악을 위해 실패 단계 피드백을 보내 주세요.", code="unexpected") from e

        self.extraction_report["output"] = len(all_timeline_data)
        save_report({"step2_extraction": self.extraction_report}, self.metadata_dir)
        return all_timeline_data

    def _stamp_weak_local_timeline(self) -> None:
        """Record only a boolean. Model id and base URL stay off the shared report."""
        from backend.core.weak_local_timeline import note_weak_local_timeline

        getter = getattr(self.llm_client, "get_current_provider_info", None)
        info = None
        if callable(getter):
            try:
                info = getter()
            except Exception:  # noqa: BLE001 - identity must not turn a timeline run into an unexpected failure
                info = None
        note_weak_local_timeline(self.extraction_report, info)
        
    def _parse_and_validate_response(self, response: str, chunk_start: str, chunk_end: str, chunk_index: int) -> List[Dict]:
        """LLM의 일괄 응답을 파싱하고 검증하며 시간을 조정합니다(강화 버전)"""
        validated_items = []
        reasons = Counter()
        self._last_parse_diagnostics = {"outcome": "invalid_response", "rejected": reasons}
        
        # 디버깅용으로 원본 응답 저장
        self._save_debug_response(response, chunk_index, "original_response")
        
        try:
            # JSON 파싱 시도
            parsed_response = self.llm_client.parse_json_response(response)
            # Compatible endpoints sometimes retain the input envelope or omit
            # the array around one topic. Accept only unambiguous known shapes.
            if isinstance(parsed_response, dict):
                arrays = [
                    parsed_response[key]
                    for key in ("timeline", "timelines", "outline", "clips", "segments", "topics", "items", "results", "highlights", "data")
                    if isinstance(parsed_response.get(key), list)
                ]
                if len(arrays) == 1:
                    parsed_response = arrays[0]
                elif not arrays and (
                    (
                        any(k in parsed_response for k in ("start_time", "start", "begin_time", "begin", "from"))
                        and any(k in parsed_response for k in ("end_time", "end", "finish_time", "to"))
                    )
                    or any(k in parsed_response for k in ("time_range", "timestamps", "time"))
                ):
                    parsed_response = [parsed_response]
            
            if not isinstance(parsed_response, list):
                reasons["invalid_container"] += 1
                logger.warning(f"  > 블록 {chunk_index} LLM이 반환한 것이 리스트가 아닙니다")
                self._save_debug_response(f"유형: {type(parsed_response)}, 내용: {parsed_response}", chunk_index, "not_list")
                return []
            self._last_parse_diagnostics["outcome"] = "no_valid_ranges"
            if not parsed_response:
                reasons["empty_array"] += 1
            
            for raw_item in parsed_response:
                if not isinstance(raw_item, dict):
                    reasons["non_object"] += 1
                    continue
                timeline_item = dict(raw_item)
                # Some models preserve the input title or use common alias keys.
                if 'outline' not in timeline_item:
                    for alias in ('title', 'topic', 'name', 'summary'):
                        if isinstance(timeline_item.get(alias), str) and timeline_item[alias].strip():
                            timeline_item['outline'] = timeline_item[alias]
                            break
                if 'start_time' not in timeline_item:
                    for alias in ('start', 'begin_time', 'begin', 'from'):
                        if alias in timeline_item and timeline_item[alias] is not None:
                            timeline_item['start_time'] = timeline_item[alias]
                            break
                if 'end_time' not in timeline_item:
                    for alias in ('end', 'finish_time', 'to'):
                        if alias in timeline_item and timeline_item[alias] is not None:
                            timeline_item['end_time'] = timeline_item[alias]
                            break
                if ('start_time' not in timeline_item or 'end_time' not in timeline_item):
                    span = timeline_item.get('time_range') or timeline_item.get('timestamps') or timeline_item.get('time')
                    if isinstance(span, (list, tuple)) and len(span) == 2:
                        timeline_item.setdefault('start_time', span[0])
                        timeline_item.setdefault('end_time', span[1])
                    elif isinstance(span, str):
                        parts = re.split(r'\s*(?:-->|->|~|—|–|-)\s*', span.strip(), maxsplit=1)
                        if len(parts) == 2:
                            timeline_item.setdefault('start_time', parts[0])
                            timeline_item.setdefault('end_time', parts[1])
                if 'outline' not in timeline_item or 'start_time' not in timeline_item or 'end_time' not in timeline_item:
                    reasons["missing_fields"] += 1
                    logger.warning("  > LLM이 반환한 JSON 객체 형식이 올바르지 않습니다")
                    continue
                
                # chunk_index를 객체에 다시 넣어 이후 단계에서 쓸 수 있게 합니다
                timeline_item['chunk_index'] = chunk_index
                
                # 시간 범위 검증 및 조정
                try:
                    # 시간 형식 검증
                    if not self._validate_time_format(timeline_item['start_time']):
                        reasons["invalid_time"] += 1
                        logger.warning("  > 주제 시작 시간 형식이 올바르지 않습니다")
                        continue
                    
                    if not self._validate_time_format(timeline_item['end_time']):
                        reasons["invalid_time"] += 1
                        logger.warning("  > 주제 종료 시간 형식이 올바르지 않습니다")
                        continue
                    
                    start_sec = self._timeline_seconds(timeline_item['start_time'])
                    end_sec = self._timeline_seconds(timeline_item['end_time'])
                    chunk_start_sec = to_seconds(chunk_start)
                    chunk_end_sec = to_seconds(chunk_end)
                    start_sec = max(start_sec, chunk_start_sec)
                    end_sec = min(end_sec, chunk_end_sec)
                    if end_sec <= start_sec:
                        reasons["outside_chunk_or_reversed"] += 1
                        logger.warning("  > 시간 구간이 역순이거나 현재 자막 블록 안에 없어 건너뜁니다")
                        continue
                    # Normalize before downstream sorting: .5 means half a second,
                    # not five milliseconds, and MM:SS must gain the hours field.
                    timeline_item['start_time'] = to_srt_time(start_sec)
                    timeline_item['end_time'] = to_srt_time(end_sec)

                    logger.info("  > 위치 확인 성공 response_length=%s", len(response))
                    validated_items.append(timeline_item)
                except Exception as e:
                    reasons["invalid_time"] += 1
                    logger.error(f"  > 개별 타임스탬프 검증 중 오류: {sanitize_exception_text(e)}")
                    continue
            
            return validated_items

        except Exception as e:
            reasons["malformed_json"] += 1
            logger.error(f"  > 블록 {chunk_index} LLM 응답 파싱 중 오류: {sanitize_exception_text(e)}")
            # 상세 오류 정보 저장
            error_info = {
                "error": sanitize_exception_text(e),
                "error_type": type(e).__name__,
                "response_length": len(response),
                "chunk_index": chunk_index,
                "chunk_start": chunk_start,
                "chunk_end": chunk_end
            }
            import json
            self._save_debug_response(json.dumps(error_info, indent=2, ensure_ascii=False), chunk_index, "parse_error")
            return []

    @staticmethod
    def _timeline_seconds(value: Any) -> float:
        if isinstance(value, bool):
            raise ValueError("boolean is not a timestamp")
        if isinstance(value, (int, float)):
            result = float(value)
        elif isinstance(value, str):
            value = value.strip()
            if value.endswith(('s', 'S')) and re.fullmatch(r'\d+(?:[.,]\d+)?[sS]', value):
                value = value[:-1]
            # Normalize fractional precision beyond 3 digits (e.g. 00:01:23.456789 -> 00:01:23.456).
            value = re.sub(r'([,.]\d{3})\d+$', r'\1', value)
            if re.fullmatch(r'\d+(?:[.,]\d{1,3})?', value):
                result = float(value.replace(',', '.'))
            elif re.fullmatch(r'\d+:[0-5]\d(?:[,.]\d{1,3})?', value):
                result = to_seconds(value)
            elif re.fullmatch(r'\d+:[0-5]\d:[0-5]\d(?:[,.]\d{1,3})?', value):
                result = to_seconds(value)
            else:
                raise ValueError("invalid timestamp")
        else:
            raise ValueError("invalid timestamp type")
        if not math.isfinite(result) or result < 0:
            raise ValueError("invalid timestamp range")
        return result

    def _validate_time_format(self, time_str: Any) -> bool:
        try:
            self._timeline_seconds(time_str)
            return True
        except (ValueError, TypeError):
            return False


    def _save_debug_response(self, response: str, chunk_index: int, error_type: str) -> None:
        """응답 길이만 저장하며, 디버그 로그에 모델 본문을 넣어서는 안 됩니다."""
        try:
            debug_dir = self.metadata_dir / "debug_responses"
            debug_dir.mkdir(parents=True, exist_ok=True)
            debug_file = debug_dir / f"chunk_{chunk_index}_{error_type}.txt"
            with open(debug_file, 'w', encoding='utf-8') as f:
                f.write(f"response_length={len(response)}\n")
            logger.info("디버그 응답을 저장했습니다 length=%s", len(response))
        except Exception as e:
            logger.error(f"디버그 응답 저장 실패: {sanitize_exception_text(e)}")

    def save_timeline(self, timeline_data: List[Dict], output_path: Optional[Path] = None) -> Path:
        """
        시간 구간 데이터를 저장합니다
        """
        if output_path is None:
            output_path = METADATA_DIR / "step2_timeline.json"
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(timeline_data, f, ensure_ascii=False, indent=2)
            
        logger.info("시간 데이터를 저장했습니다")
        return output_path


def run_step2_timeline(outline_path: Path, metadata_dir: Path = None, output_path: Optional[Path] = None, prompt_files: Dict = None) -> List[Dict]:
    """
    Step 2 실행: 시간 지점 추출
    """
    if metadata_dir is None:
        metadata_dir = METADATA_DIR
        
    extractor = TimelineExtractor(metadata_dir, prompt_files)
    
    # 개요 로드
    with open(outline_path, 'r', encoding='utf-8') as f:
        outlines = json.load(f)

    from backend.core.result_retry import MAX_ATTEMPTS, classify_for_retry

    if output_path is None:
        output_path = metadata_dir / "step2_timeline.json"

    last_failure = None
    chunk_budgets = {}
    for attempt in range(MAX_ATTEMPTS):
        timeline_data = extractor.extract_timeline(
            outlines,
            chunk_budgets=chunk_budgets,
            use_shard_cache=attempt == 0,
        )
        extractor.save_timeline(timeline_data, output_path)
        if timeline_data:
            return timeline_data
        last_failure = timeline_failure_from_report(len(outlines), extractor.extraction_report)
        kind, retryable = classify_for_retry(last_failure)
        # invalid_response already used its budget in the per-chunk JSON loop.
        if kind != "timeline_empty" or not retryable or attempt >= MAX_ATTEMPTS - 1:
            raise last_failure
        for cached in extractor.llm_raw_output_dir.glob("chunk_*.txt"):
            cached.unlink(missing_ok=True)
    raise last_failure
