"""
Step 5: 주제 클러스터링 - 비슷한 콘텐츠를 묶어 컬렉션으로 만듭니다
"""
import json
import re
from typing import List, Dict, Any, Optional
from pathlib import Path

# 의존성 가져오기
from ..utils.llm_client import LLMClient
from ..core.shared_config import PROMPT_FILES, METADATA_DIR, MAX_CLIPS_PER_COLLECTION
from backend.core.failure_logging import failure_logger, clips_failure_context

logger = failure_logger(__name__)

class ClusteringEngine:
    """주제 클러스터링 엔진"""
    
    def __init__(self, metadata_dir: Optional[Path] = None, prompt_files: Dict = None):
        self.llm_client = LLMClient()
        from .settings import processing_int
        self.max_clips = processing_int("max_clips_per_collection", MAX_CLIPS_PER_COLLECTION, 1, 20)
        
        # 프롬프트 로드
        prompt_files_to_use = prompt_files if prompt_files is not None else PROMPT_FILES
        with open(prompt_files_to_use['clustering'], 'r', encoding='utf-8') as f:
            self.clustering_prompt = f.read()
        
        # 전달받은 metadata_dir 또는 기본값을 사용
        if metadata_dir is None:
            metadata_dir = METADATA_DIR
        self.metadata_dir = metadata_dir
    
    @clips_failure_context("step5_clustering")
    def cluster_clips(self, clips_with_titles: List[Dict]) -> List[Dict]:
        """
        클립을 주제별로 클러스터링합니다
        
        Args:
            clips_with_titles: 제목이 붙은 클립 리스트
            
        Returns:
            컬렉션 데이터 리스트
        """
        logger.info("주제 클러스터링을 시작합니다...")
        
        # 클러스터링 데이터 준비
        clips_for_clustering = []
        for clip in clips_with_titles:
            clips_for_clustering.append({
                'id': clip['id'],
                'title': clip.get('generated_title', clip['outline']),
                'summary': clip.get('recommend_reason', ''),
                'score': clip.get('final_score', 0)
            })
        
        # 먼저 키워드 기반 사전 클러스터링 수행
        pre_clusters = self._pre_cluster_by_keywords(clips_for_clustering)
        
        # 완전한 프롬프트 구성
        full_prompt = self.clustering_prompt + "\n\n다음은 영상 클립 목록입니다:\n"
        for i, clip in enumerate(clips_for_clustering, 1):
            full_prompt += f"{i}. 제목: {clip['title']}\n   요약: {clip['summary']}\n   점수: {clip['score']:.2f}\n\n"
        
        # 사전 클러스터링 결과를 참고용으로 추가
        if pre_clusters:
            full_prompt += "\n\n키워드 기반 사전 클러스터링 결과(참고용):\n"
            for theme, clip_ids in pre_clusters.items():
                full_prompt += f"{theme}: {', '.join(clip_ids)}\n"
        
        try:
            # 대형 모델을 호출해 클러스터링
            response = self.llm_client.call_with_retry(full_prompt)
            
            # JSON 응답 파싱
            collections_data = self.llm_client.parse_json_response(response)
            
            # 컬렉션 데이터 검증 및 정리
            validated_collections = self._validate_collections(collections_data, clips_with_titles)
            
            # LLM 클러스터링 결과가 만족스럽지 않으면 사전 클러스터링 결과를 사용
            if not validated_collections:
                logger.warning("LLM 클러스터링 결과가 만족스럽지 않아 사전 클러스터링 결과를 사용합니다")
                validated_collections = self._create_collections_from_pre_clusters(pre_clusters, clips_with_titles)
            
            logger.info(f"주제 클러스터링 완료, 총 {len(validated_collections)}개 컬렉션")
            return validated_collections
            
        except Exception as e:
            logger.error("주제 클러스터링 실패: %s message_length=%s", type(e).__name__, len(str(e)))
            # 사전 클러스터링 결과를 대체안으로 사용
            if pre_clusters:
                logger.info("사전 클러스터링 결과를 대체안으로 사용합니다")
                return self._create_collections_from_pre_clusters(pre_clusters, clips_with_titles)
            # 기본 클러스터링 결과 반환
            return self._create_default_collections(clips_with_titles)
    
    def _pre_cluster_by_keywords(self, clips: List[Dict]) -> Dict[str, List[str]]:
        """
        키워드 기반으로 사전 클러스터링합니다
        
        Args:
            clips: 클립 리스트
            
        Returns:
            사전 클러스터링 결과
        """
        # 주제 키워드 정의
        theme_keywords = {
            '투자·재테크': ['투자', '재테크', '주식', '펀드', '매매', '돈 버는', '수익', '등락', '손절', '개미', '코스피', '코스닥', '배당', '부동산'],
            '직장·성장': ['직장', '업무', '기술', '공부', '외국어', '이직', '역전', '교육', '대학생', '금융 지식'],
            '사회 관찰': ['사회', '현상', '인터넷', '논란', '쓰레기', '분류', '플랫폼', '제도', '스트리머', '업계'],
            '문화 차이': ['문화', '차이', '서양', '일본', '한국', '음식', '언어', '체취', '찜기', '크루즈'],
            '라이브 소통': ['라이브', '소통', '채팅', '팬', '구독자', '후원', '합방', 'pk', '추첨'],
            '감정·관계': ['연애', '감정', '사교', '말 걸기', '인간관계', '심리', '설렘', '권태'],
            '건강 생활': ['건강', '운동', '달리기', '식단', '우유', '생활 방식', '헬스'],
            '창작·플랫폼': ['창작', '플랫폼', '유튜브', '인스타', '촬영', '콘텐츠', '운영', '크리에이터']
        }
        
        pre_clusters = {theme: [] for theme in theme_keywords.keys()}
        
        for clip in clips:
            # 제목과 요약을 합쳐 키워드 매칭
            text = f"{clip['title']} {clip['summary']}".lower()
            
            # 각 주제의 매칭 점수 계산
            theme_scores = {}
            for theme, keywords in theme_keywords.items():
                score = sum(1 for keyword in keywords if keyword in text)
                if score > 0:
                    theme_scores[theme] = score
            
            # 매칭 점수가 가장 높은 주제 선택
            if theme_scores:
                best_theme = max(theme_scores.keys(), key=lambda k: theme_scores[k])
                pre_clusters[best_theme].append(clip['id'])
        
        # 빈 주제 걸러내기
        return {theme: clip_ids for theme, clip_ids in pre_clusters.items() if len(clip_ids) >= 2}
    
    def _create_collections_from_pre_clusters(self, pre_clusters: Dict[str, List[str]], clips_with_titles: List[Dict]) -> List[Dict]:
        """
        사전 클러스터링 결과로 컬렉션을 만듭니다
        
        Args:
            pre_clusters: 사전 클러스터링 결과
            clips_with_titles: 클립 데이터
            
        Returns:
            컬렉션 데이터 리스트
        """
        collections = []
        collection_id = 1
        
        # 주제 제목 매핑
        theme_titles = {
            '투자·재테크': '투자·재테크 인사이트',
            '직장·성장': '직장 성장기', 
            '사회 관찰': '사회 관찰 노트',
            '문화 차이': '문화 차이 이야기',
            '라이브 소통': '라이브 소통 현장',
            '감정·관계': '감정과 관계',
            '건강 생활': '건강한 생활 방식',
            '창작·플랫폼': '창작과 플랫폼 생태'
        }
        
        # 주제 소개 매핑
        theme_summaries = {
            '투자·재테크': '생활 밀착형 사례로 투자 관점을 나누는, 실용적이고 공감되는 모음.',
            '직장·성장': '커리어 발전, 역량 향상, 직장 마인드의 변화를 다룹니다.',
            '사회 관찰': '사회 현상과 온라인 혼란을 이성적으로 짚는, 관점이 뚜렷한 모음.',
            '문화 차이': '음식부터 언어까지, 문화 교류의 재미있는 시각을 보여 줍니다.',
            '라이브 소통': '실제 라이브 방송의 소통 장면과 진행자의 즉흥 반응을 담았습니다.',
            '감정·관계': '연애 심리, 사교의 고민, 감정 공감 주제를 풀어 봅니다.',
            '건강 생활': '운동, 식단, 마음 관리 등 건강 관리 경험을 나눕니다.',
            '창작·플랫폼': '콘텐츠 창작의 어려움과 플랫폼 구조를 분석해 창작자에게 참고가 됩니다.'
        }
        
        for theme, clip_ids in pre_clusters.items():
            # 컬렉션별 클립 개수 제한
            if len(clip_ids) > self.max_clips:
                clip_ids = clip_ids[:self.max_clips]
            
            collections.append({
                'id': str(collection_id),
                'collection_title': theme_titles.get(theme, theme),
                'collection_summary': theme_summaries.get(theme, f'{theme} 관련 하이라이트 클립 모음'),
                'clip_ids': clip_ids
            })
            collection_id += 1
        
        return collections
    
    def _validate_collections(self, collections_data: List[Dict], clips_with_titles: List[Dict]) -> List[Dict]:
        """
        컬렉션 데이터를 검증하고 정리합니다
        
        Args:
            collections_data: 원본 컬렉션 데이터
            clips_with_titles: 클립 데이터
            
        Returns:
            검증된 컬렉션 데이터
        """
        validated_collections = []
        
        for i, collection in enumerate(collections_data):
            try:
                # 필수 필드 검증
                if not all(key in collection for key in ['collection_title', 'collection_summary', 'clips']):
                    logger.warning(f"컬렉션 {i}에 필수 필드가 없어 건너뜁니다")
                    continue
                
                # 클립 리스트 검증
                clip_titles = collection['clips']
                valid_clip_ids = []
                
                for clip_title in clip_titles:
                    # 제목으로 해당 클립 ID 찾기
                    for clip in clips_with_titles:
                        if (clip.get('generated_title', clip['outline']) == clip_title or 
                            clip['outline'] == clip_title):
                            valid_clip_ids.append(clip['id'])
                            break
                
                if len(valid_clip_ids) < 2:
                    logger.warning(f"컬렉션 {i}의 유효한 클립이 2개 미만이라 건너뜁니다")
                    continue
                
                # 컬렉션별 클립 개수 제한
                if len(valid_clip_ids) > self.max_clips:
                    valid_clip_ids = valid_clip_ids[:self.max_clips]
                
                validated_collection = {
                    'id': str(i + 1),
                    'collection_title': collection['collection_title'],
                    'collection_summary': collection['collection_summary'],
                    'clip_ids': valid_clip_ids
                }
                
                validated_collections.append(validated_collection)
                
            except Exception as e:
                logger.error("컬렉션 검증 실패: %s message_length=%s", type(e).__name__, len(str(e)))
                continue
        
        return validated_collections
    
    def _create_default_collections(self, clips_with_titles: List[Dict]) -> List[Dict]:
        """
        기본 컬렉션을 만듭니다(클러스터링이 실패했을 때)
        
        Args:
            clips_with_titles: 클립 데이터
            
        Returns:
            기본 컬렉션 데이터
        """
        logger.info("기본 컬렉션을 만듭니다...")
        
        # 점수별로 그룹화
        high_score = []
        medium_score = []
        
        for clip in clips_with_titles:
            score = clip.get('final_score', 0)
            if score >= 0.8:
                high_score.append(clip)
            elif score >= 0.6:
                medium_score.append(clip)
        
        collections = []
        
        # 고득점 컬렉션 생성
        if len(high_score) >= 2:
            collections.append({
                'id': '1',
                'collection_title': '엄선 고득점 클립',
                'collection_summary': '점수가 가장 높은 하이라이트 클립 모음',
                'clip_ids': [clip['id'] for clip in high_score[:self.max_clips]]
            })
        
        # 중간 점수 컬렉션 생성
        if len(medium_score) >= 2:
            collections.append({
                'id': '2',
                'collection_title': '우수 콘텐츠 추천',
                'collection_summary': '엄선한 우수 콘텐츠 클립',
                'clip_ids': [clip['id'] for clip in medium_score[:self.max_clips]]
            })
        
        return collections
    
    def save_collections(self, collections_data: List[Dict], output_path: Optional[Path] = None) -> Path:
        """
        컬렉션 데이터를 저장합니다
        
        Args:
            collections_data: 컬렉션 데이터
            output_path: 출력 경로
            
        Returns:
            저장된 파일 경로
        """
        if output_path is None:
            output_path = self.metadata_dir / "collections.json"
        
        # 디렉터리가 존재하는지 확인
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 데이터 저장
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(collections_data, f, ensure_ascii=False, indent=2)
        
        logger.info("컬렉션 데이터를 저장했습니다 count=%s", len(collections_data))
        return output_path
    

def run_step5_clustering(clips_with_titles_path: Path, output_path: Optional[Path] = None, metadata_dir: Optional[str] = None, prompt_files: Dict = None) -> List[Dict]:
    """
    Step 5 실행: 주제 클러스터링
    
    Args:
        clips_with_titles_path: 제목이 붙은 클립 파일 경로
        output_path: 출력 파일 경로
        prompt_files: 사용자 정의 프롬프트 파일
        
    Returns:
        컬렉션 데이터
    """
    # 데이터 로드
    with open(clips_with_titles_path, 'r', encoding='utf-8') as f:
        clips_with_titles = json.load(f)
    
    # 클러스터러 생성
    if metadata_dir is None:
        metadata_dir = METADATA_DIR
    clusterer = ClusteringEngine(metadata_dir=Path(metadata_dir), prompt_files=prompt_files)
    
    # 클러스터링 수행
    collections_data = clusterer.cluster_clips(clips_with_titles)
    
    # 결과 저장
    if output_path is None:
        if metadata_dir is None:
            metadata_dir = METADATA_DIR
        output_path = Path(metadata_dir) / "step5_collections.json"
    
    clusterer.save_collections(collections_data, output_path)
    
    return collections_data
