"""
Step 4: 제목 생성 - 고품질 콘텐츠에 눈길을 끄는 제목을 생성합니다
"""
import json
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
from collections import defaultdict

# 의존성 가져오기
from ..utils.llm_client import LLMClient
from ..utils.text_processor import TextProcessor
from ..core.shared_config import PROMPT_FILES, METADATA_DIR
from backend.core.failure_logging import failure_logger, chunk_failure_context

logger = failure_logger(__name__)

class TitleGenerator:
    """제목 생성기"""
    
    def __init__(self, metadata_dir: Optional[Path] = None, prompt_files: Dict = None):
        self.llm_client = LLMClient()
        self.text_processor = TextProcessor()
        
        # 프롬프트 로드
        prompt_files_to_use = prompt_files if prompt_files is not None else PROMPT_FILES
        with open(prompt_files_to_use['title'], 'r', encoding='utf-8') as f:
            self.title_prompt = f.read()
        
        # 전달받은 metadata_dir 또는 기본값을 사용
        if metadata_dir is None:
            metadata_dir = METADATA_DIR
        self.metadata_dir = metadata_dir
        self.llm_raw_output_dir = self.metadata_dir / "step4_llm_raw_output"
    
    def generate_titles(self, high_score_clips: List[Dict]) -> List[Dict]:
        """
        고득점 클립의 제목 생성 (새 버전: 블록 단위 일괄 처리, 캐시 추가)
        """
        if not high_score_clips:
            return []
            
        logger.info(f"{len(high_score_clips)}개 고득점 클립의 일괄 제목 생성을 시작합니다...")
        
        self.llm_raw_output_dir.mkdir(parents=True, exist_ok=True)
        from . import shard_cache

        call, cache_route = shard_cache.pin_call_route(self.llm_client.call_with_retry)
        metadata_dir = self.metadata_dir
        source_key = [
            {
                'id': clip.get('id'),
                'chunk_index': clip.get('chunk_index', 0),
                'outline': clip.get('outline'),
                'content': clip.get('content'),
                'recommend_reason': clip.get('recommend_reason'),
            }
            for clip in high_score_clips
        ]
        
        clips_by_chunk = defaultdict(list)
        for clip in high_score_clips:
            clips_by_chunk[clip.get('chunk_index', 0)].append(clip)
            
        all_clips_with_titles = []

        @chunk_failure_context("step4_title")
        def title_chunk(item):
            chunk_index, chunk_clips = item
            logger.info(f"블록 {chunk_index} 처리, {len(chunk_clips)}개 클립 포함...")
            
            try:
                logger.info(f"  > API를 호출해 제목 생성을 시작합니다...")
                input_for_llm = [
                    {
                        "id": clip.get('id'),
                        "title": clip.get('outline'),  # outline 필드를 title로 사용
                        "content": clip.get('content'),
                        "recommend_reason": clip.get('recommend_reason')
                    } for clip in chunk_clips
                ]
                cache_generation = (
                    shard_cache.generation(metadata_dir)
                    if metadata_dir is not None
                    else None
                )
                logical_key = None
                if metadata_dir is not None:
                    logical_key = shard_cache.make_key(
                        engine='legacy_step4',
                        engine_version=1,
                        source=[item for item in source_key if item['chunk_index'] == chunk_index],
                        prompt=self.title_prompt,
                        payload=input_for_llm,
                        window={
                            'chunk_index': chunk_index,
                            'content_hash': shard_cache.digest(input_for_llm),
                        },
                        route=cache_route,
                        generation=cache_generation,
                    )

                expected_ids = [
                    str(clip.get('id'))
                    for clip in chunk_clips
                    if clip.get('id') is not None
                ]

                def cached_validate(value):
                    if not isinstance(value, dict):
                        raise ValueError('cached title map is invalid')
                    if any(
                        not isinstance(value.get(clip_id), str)
                        or not value[clip_id].strip()
                        for clip_id in expected_ids
                    ):
                        raise ValueError('cached title map is incomplete')
                    return value

                cached_titles = (
                    shard_cache.load(metadata_dir, logical_key, validate=cached_validate)
                    if logical_key is not None
                    else None
                )
                raw_response = ''
                if cached_titles is not None:
                    titles_map = cached_titles
                else:
                    raw_response = call(self.title_prompt, input_for_llm)
                
                if raw_response:
                    # 디버그 파일은 캐시로 쓰지 않으며 응답 길이만 남깁니다.
                    llm_cache_path = self.llm_raw_output_dir / f"chunk_{chunk_index}.txt"
                    with open(llm_cache_path, 'w', encoding='utf-8') as f:
                        f.write(f"response_length={len(raw_response)}\n")
                    logger.info("  > LLM 응답 length=%s", len(raw_response))
                    titles_map = self.llm_client.parse_json_response(raw_response)
                    if isinstance(titles_map, dict) and logical_key is not None:
                        shard_cache.store(
                            metadata_dir,
                            logical_key,
                            titles_map,
                            validate=cached_validate,
                        )
                elif cached_titles is None:
                    titles_map = {}
                
                if not isinstance(titles_map, dict):
                    logger.warning("  > LLM이 반환한 제목이 딕셔너리가 아니라서 이 블록을 건너뜁니다 response_length=%s", len(raw_response or ""))
                    # 실패하더라도 원본 클립을 다시 넣어 데이터 손실을 막습니다
                    return chunk_clips

                for clip in chunk_clips:
                    clip_id = clip.get('id')
                    generated_title = titles_map.get(clip_id)
                    if generated_title and isinstance(generated_title, str):
                        clip['generated_title'] = generated_title
                        # 로그에는 제목 길이만 남깁니다.
                        outline = clip.get('outline', {})
                        if isinstance(outline, dict):
                            title = outline.get('title', '제목 없음')
                        else:
                            title = str(outline)
                        logger.info("  > 제목 생성 outline_length=%s title_length=%s", len(title), len(generated_title))
                    else:
                        clip['generated_title'] = clip.get('outline', f"클립_{clip_id}")  # outline을 fallback으로 사용
                        logger.warning("  > 제목을 찾거나 파싱하지 못해 원본 outline을 사용합니다")
                
                return chunk_clips

            except Exception as e:
                logger.error("제목 생성 실패: %s message_length=%s", type(e).__name__, len(str(e)))
                # 오류가 나더라도 원본 데이터를 추가해 손실을 막습니다
                return chunk_clips

        from .concurrency import map_chunks
        for chunk_clips in map_chunks(title_chunk, clips_by_chunk.items()):
            all_clips_with_titles.extend(chunk_clips)
        logger.info("모든 고득점 클립의 제목 생성 완료")
        return all_clips_with_titles
        
    def save_clips_with_titles(self, clips_with_titles: List[Dict], output_path: Path):
        """제목이 붙은 클립 데이터 저장"""
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(clips_with_titles, f, ensure_ascii=False, indent=2)
        logger.info("제목이 붙은 클립 데이터를 저장했습니다 count=%s", len(clips_with_titles))

def run_step4_title(high_score_clips_path: Path, output_path: Optional[Path] = None, metadata_dir: Optional[str] = None, prompt_files: Dict = None) -> List[Dict]:
    """
    Step 4 실행: 제목 생성
    
    Args:
        high_score_clips_path: 고득점 클립 파일 경로
        output_path: 출력 파일 경로, 기본값은 step4_titles.json
        metadata_dir: 메타데이터 디렉터리 경로
        prompt_files: 사용자 정의 프롬프트 파일
        
    Returns:
        제목이 붙은 클립 리스트
        
    Note:
        이 단계는 step4_titles.json 파일만 저장하며, 제목이 붙은 클립 데이터를 포함합니다.
        clips_metadata.json 파일은 step6에서 일괄 저장하여 중복 저장을 피합니다.
    """
    # 고득점 클립 로드
    with open(high_score_clips_path, 'r', encoding='utf-8') as f:
        high_score_clips = json.load(f)
        
    # 제목 생성기 생성
    if metadata_dir is None:
        metadata_dir = METADATA_DIR
    title_generator = TitleGenerator(metadata_dir=Path(metadata_dir), prompt_files=prompt_files)
    
    # 제목 생성
    clips_with_titles = title_generator.generate_titles(high_score_clips)
    
    # 출력 경로 결정
    if metadata_dir is None:
        metadata_dir = METADATA_DIR
    
    if output_path is None:
        output_path = Path(metadata_dir) / "step4_titles.json"
        
    # 제목이 붙은 클립 데이터를 step4_titles.json에 저장
    title_generator.save_clips_with_titles(clips_with_titles, output_path)
    
    # 중요: clips_metadata.json은 step6에서 저장하므로 여기서는 중복 저장하지 않습니다
    # 이렇게 하면 데이터 중복과 저장 로직의 혼란을 피할 수 있습니다
    
    return clips_with_titles
