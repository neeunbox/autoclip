"""
Step 3: 콘텐츠 점수 매기기 - 각 주제의 품질 점수를 매겨 고품질 콘텐츠를 선별합니다
"""
import json
import math
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
from collections import defaultdict
from .scoring_backend import ScoringBackend, LLMScoringBackend

# 의존성 가져오기
from ..utils.llm_client import LLMClient
from ..utils.text_processor import TextProcessor
from ..core.shared_config import PROMPT_FILES, METADATA_DIR, MIN_SCORE_THRESHOLD
from backend.core.failure_logging import failure_logger, chunk_failure_context

logger = failure_logger(__name__)

# CLI `--min-score` 같은 명시적 오버라이드: 우선순위가 가장 높습니다. None = 설정 페이지에 저장된 값을 쓰고, 없으면 MIN_SCORE_THRESHOLD로 폴백
MIN_SCORE_OVERRIDE: Optional[float] = None


def resolve_min_score_threshold() -> float:
    """명시적 오버라이드 > 설정 페이지의 「최소 점수 기준」(settings.json, 핫 리로드) > 코드 기본값 0.7.
    설정 페이지의 그 값은 예전에는 API 프로세스의 메모리만 바꿨고, 파이프라인은 한 번도 읽지 않았습니다."""
    if MIN_SCORE_OVERRIDE is not None:
        return float(MIN_SCORE_OVERRIDE)
    try:
        from ..core.llm_manager import get_llm_manager
        value = get_llm_manager().get_processing_setting("min_score_threshold")
        if value is not None:
            value = float(value)
            if 0.0 < value <= 1.0:
                return value
            logger.warning(f"설정 페이지의 최소 점수 임계값 {value}이(가) (0, 1] 범위를 벗어나 기본값 {MIN_SCORE_THRESHOLD}을(를) 사용합니다")
    except Exception as e:  # noqa: BLE001
        logger.debug("설정 페이지의 점수 임계값 읽기 실패, 기본값 사용: %s message_length=%s", type(e).__name__, len(str(e)))
    return float(MIN_SCORE_THRESHOLD)

class ClipScorer:
    """콘텐츠 평가기"""
    
    def __init__(self, prompt_files: Dict = None, metadata_dir: Path = None,
                 scoring_backend: Optional[ScoringBackend] = None):
        self.text_processor = TextProcessor()
        self.metadata_dir = Path(metadata_dir) if metadata_dir else None
        
        # 프롬프트 로드
        prompt_files_to_use = prompt_files if prompt_files is not None else PROMPT_FILES
        with open(prompt_files_to_use['recommendation'], 'r', encoding='utf-8') as f:
            self.recommendation_prompt = f.read()

        self.scoring_backend = scoring_backend if scoring_backend is not None else LLMScoringBackend(LLMClient(), self.recommendation_prompt)

        from .quality import load_srt_chunks
        self._srt_entries = load_srt_chunks(self.metadata_dir) if self.metadata_dir else []
    
    def score_clips(self, timeline_data: List[Dict]) -> List[Dict]:
        """
        클립 점수 매기기 (새 버전: 블록 단위 일괄 처리, LLM으로 종합 평가)
        """
        if not timeline_data:
            logger.warning("타임라인 데이터가 비어 있어 점수를 매길 수 없습니다")
            return []
            
        logger.info(f"{len(timeline_data)}개 클립의 일괄 점수 매기기를 시작합니다...")
        
        # 1. chunk_index 기준으로 모든 timeline 데이터를 그룹화
        timeline_by_chunk = defaultdict(list)
        for item in timeline_data:
            chunk_index = item.get('chunk_index')
            if chunk_index is not None:
                timeline_by_chunk[chunk_index].append(item)
            else:
                logger.warning("  > 주제에 chunk_index가 없어 건너뜁니다 outline_length=%s", len(str(item.get('outline', ''))))
        
        all_scored_clips = []
        from . import shard_cache

        metadata_dir = getattr(self, 'metadata_dir', None)
        scoring_backend = getattr(self, 'scoring_backend', None)
        builtin_backend = type(scoring_backend) is LLMScoringBackend
        cache_prompt = (
            scoring_backend.prompt
            if builtin_backend
            else getattr(self, 'recommendation_prompt', '')
        )
        score_call = None
        backend_client = getattr(scoring_backend, 'client', None)
        backend_call = getattr(backend_client, 'call_with_retry', None)
        if builtin_backend and callable(backend_call):
            score_call, cache_route = shard_cache.pin_call_route(backend_call)
        else:
            cache_route = shard_cache.route_identity()
        backend_identity = getattr(scoring_backend, 'shard_cache_identity', None)
        cache_enabled = metadata_dir is not None and (
            type(scoring_backend) is LLMScoringBackend
            or callable(backend_identity)
        )
        backend_key = None
        if cache_enabled and callable(backend_identity):
            try:
                backend_key = backend_identity()
            except Exception as error:  # noqa: BLE001 - unstable identity disables only shard caching
                logger.warning(
                    "점수 백엔드의 캐시 식별자를 사용할 수 없어 조각 캐시를 건너뜁니다: %s",
                    type(error).__name__,
                )
                cache_enabled = False
        # 2. 각 블록마다 독립적으로 점수 매기기(병렬, 결과는 블록 순서대로)
        @chunk_failure_context("step3_scoring")
        def score_chunk(item):
            chunk_index, chunk_items = item
            logger.info(f"블록 {chunk_index} 처리, {len(chunk_items)}개 주제 포함...")
            try:
                cache_generation = (
                    shard_cache.generation(metadata_dir)
                    if metadata_dir is not None
                    else None
                )
                logical_key = None
                if cache_enabled:
                    logical_key = shard_cache.make_key(
                        engine='legacy_step3',
                        engine_version=1,
                        source={
                            'timeline': timeline_data,
                            'srt': self._srt_entries,
                            'backend': backend_key,
                        },
                        prompt=cache_prompt,
                        payload=chunk_items,
                        window={
                            'chunk_index': chunk_index,
                            'content_hash': shard_cache.digest(chunk_items),
                        },
                        route=cache_route,
                        generation=cache_generation,
                    )

                def cached_validate(value):
                    if (
                        not isinstance(value, list)
                        or len(value) != len(chunk_items)
                        or not all(isinstance(row, dict) for row in value)
                    ):
                        raise ValueError('cached scoring batch is invalid')
                    expected = {
                        str(clip.get('id')): clip
                        for clip in chunk_items
                        if clip.get('id') is not None
                    }
                    if len(expected) != len(chunk_items):
                        raise ValueError('cached scoring clip identity is missing')
                    seen = set()
                    for row in value:
                        clip_id = str(row.get('id'))
                        original = expected.get(clip_id)
                        score = row.get('final_score')
                        if (
                            original is None
                            or clip_id in seen
                            or row.get('outline') != original.get('outline')
                            or row.get('start_time') != original.get('start_time')
                            or row.get('end_time') != original.get('end_time')
                            or isinstance(score, bool)
                            or not isinstance(score, (int, float))
                            or not math.isfinite(float(score))
                            or not 0.0 <= float(score) <= 1.0
                            or not isinstance(row.get('recommend_reason'), str)
                            or row.get('score_source') not in {'llm', 'backend'}
                        ):
                            raise ValueError('cached scoring fields are invalid')
                        seen.add(clip_id)
                    if seen != set(expected):
                        raise ValueError('cached scoring batch is incomplete')
                    return value

                cached = (
                    shard_cache.load(metadata_dir, logical_key, validate=cached_validate)
                    if logical_key is not None
                    else None
                )
                if cached is not None:
                    return cached
                scored_chunk_items = self._get_llm_evaluation(chunk_items, call=score_call)
                if not scored_chunk_items:
                    logger.warning(f"블록 {chunk_index}의 LLM 평가 반환이 비어 있어 건너뜁니다.")
                if scored_chunk_items and logical_key is not None and not any(
                    row.get('score_source') == 'fallback' for row in scored_chunk_items
                ):
                    shard_cache.store(
                        metadata_dir,
                        logical_key,
                        scored_chunk_items,
                        validate=cached_validate,
                    )
                return scored_chunk_items or []
            except Exception as e:
                logger.error("점수 블록 처리 실패: %s message_length=%s", type(e).__name__, len(str(e)))
                return []

        from .concurrency import map_chunks
        for scored_chunk_items in map_chunks(score_chunk, timeline_by_chunk.items()):
            all_scored_clips.extend(scored_chunk_items)

        # 4. 최종 점수 기준으로 모든 결과 정렬
        if all_scored_clips:
            all_scored_clips.sort(key=lambda x: x.get('final_score', 0), reverse=True)
            # Step 2가 부여한 고정 ID를 유지하고 다시 부여하지 않습니다
            logger.info("점수순 정렬 완료, 기존 고정 ID는 그대로 유지")
            
            # 마지막으로 ID순으로 정렬해 시간 순서의 일관성을 보장합니다
            all_scored_clips.sort(key=lambda x: int(x.get('id', 0)))
            logger.info("ID순 정렬 완료, 시간 순서 유지")
                
        logger.info("모든 클립의 점수 매기기 완료")
        return all_scored_clips
    
    def _excerpt(self, clip: Dict) -> str:
        if not self._srt_entries:
            return ""
        from .quality import excerpt_between, to_seconds
        try:
            return excerpt_between(self._srt_entries, to_seconds(clip["start_time"]), to_seconds(clip["end_time"]))
        except (KeyError, ValueError, TypeError):
            return ""

    def _get_llm_evaluation(self, clips: List[Dict], *, call=None) -> List[Dict]:
        """
        LLM으로 일괄 평가하여 각 clip에 final_score와 recommend_reason을 추가합니다.
        개수가 맞지 않으면 outline 기준으로 맞추고, 더 이상 블록 전체를 버리지 않습니다(#11).
        """
        from .quality import align_scores

        try:
            input_for_llm = [
                {
                    "id": clip.get('id'),
                    "outline": clip.get('outline'),
                    "content": clip.get('content'),
                    "start_time": clip.get('start_time'),
                    "end_time": clip.get('end_time'),
                    "transcript": self._excerpt(clip),
                } for clip in clips
            ]

            if type(self.scoring_backend) is LLMScoringBackend and call is not None:
                raw = call(self.scoring_backend.prompt, input_for_llm)
                parsed_list = self.scoring_backend.client.parse_json_response(raw)
            else:
                parsed_list = self.scoring_backend.score(input_for_llm)
            source = "llm" if isinstance(self.scoring_backend, LLMScoringBackend) else "backend"
            scored, stats = align_scores(clips, parsed_list, score_source=source)
            logger.info(f"  > 점수 정렬: 매칭 {stats['matched']}, 폴백 {stats['fallback']}")
            return scored

        except Exception as e:
            logger.error("LLM 일괄 평가 실패: %s message_length=%s", type(e).__name__, len(str(e)))
            scored, _ = align_scores(clips, [])
            return scored

    def save_scores(self, scored_clips: List[Dict], output_path: Path):
        """점수 결과 저장"""
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(scored_clips, f, ensure_ascii=False, indent=2)
        logger.info("점수 결과를 저장했습니다 count=%s", len(scored_clips))

def run_step3_scoring(timeline_path: Path, metadata_dir: Path = None, output_path: Optional[Path] = None, prompt_files: Dict = None,
                      scoring_backend: Optional[ScoringBackend] = None) -> List[Dict]:
    """
    Step 3 실행: 콘텐츠 점수 매기기 및 선별
    
    Args:
        timeline_path: 타임라인 파일 경로
        output_path: 출력 파일 경로
        prompt_files: 사용자 정의 프롬프트 파일
        
    Returns:
        고득점 클립 리스트
    """
    # 타임라인 데이터 로드
    with open(timeline_path, 'r', encoding='utf-8') as f:
        timeline_data = json.load(f)
    
    if metadata_dir is None:
        metadata_dir = METADATA_DIR

    from .quality import load_profile, select_clips, save_report

    scorer = ClipScorer(prompt_files, metadata_dir=metadata_dir, scoring_backend=scoring_backend)
    scored_clips = scorer.score_clips(timeline_data)

    profile = load_profile(metadata_dir)
    threshold = resolve_min_score_threshold()
    high_score_clips, select_info = select_clips(scored_clips, threshold, profile)
    select_info["threshold"] = threshold
    save_report({"step3": select_info}, metadata_dir)
    logger.info(
        f"점수 선별: 후보 {select_info['candidates']} → 유지 {select_info['selected']}"
        f"(임계값 {threshold}, 폴백 보충 {select_info['fallback_selected']})"
    )

    all_scored_path = metadata_dir / "step3_all_scored.json"
    scorer.save_scores(scored_clips, all_scored_path)

    if output_path is None:
        output_path = metadata_dir / "step3_high_score_clips.json"
    scorer.save_scores(high_score_clips, output_path)

    return high_score_clips
