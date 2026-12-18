"""
Step 6: 영상 생성 - 클러스터링 결과를 바탕으로 최종 영상 클립을 생성합니다
"""
import json
import logging
import re
from typing import List, Dict, Any, Optional
from pathlib import Path

# 의존성 가져오기
from ..utils.video_processor import VideoProcessor
from ..core.shared_config import METADATA_DIR, CLIPS_DIR, COLLECTIONS_DIR

logger = logging.getLogger(__name__)

class VideoGenerator:
    """영상 생성기"""
    
    def __init__(self, clips_dir: Optional[str] = None, collections_dir: Optional[str] = None, metadata_dir: Optional[str] = None):
        # 프로젝트 내 전용 디렉터리를 강제로 사용하며, 전역 디렉터리를 폴백으로 쓰지 않습니다
        if not clips_dir:
            raise ValueError("clips_dir 매개변수는 필수이며 전역 경로를 사용할 수 없습니다")
        if not collections_dir:
            raise ValueError("collections_dir 매개변수는 필수이며 전역 경로를 사용할 수 없습니다")
        
        self.clips_dir = Path(clips_dir)
        self.collections_dir = Path(collections_dir)
        self.metadata_dir = Path(metadata_dir) if metadata_dir else METADATA_DIR
        
        # 디렉터리가 존재하는지 확인
        self.clips_dir.mkdir(parents=True, exist_ok=True)
        self.collections_dir.mkdir(parents=True, exist_ok=True)
        
        # VideoProcessor 인스턴스를 만들고 프로젝트 내 경로를 강제로 사용
        self.video_processor = VideoProcessor(clips_dir=str(self.clips_dir), collections_dir=str(self.collections_dir))
    
    def generate_clips(self, clips_with_titles: List[Dict], input_video: Path) -> List[Path]:
        """
        클립 영상을 생성합니다
        
        Args:
            clips_with_titles: 제목이 붙은 클립 데이터
            input_video: 입력 영상 경로
            
        Returns:
            생성된 클립 영상 경로 리스트
        """
        logger.info("클립 영상 생성을 시작합니다...")
        
        # 클립 데이터 준비
        clips_data = []
        for clip in clips_with_titles:
            clips_data.append({
                'id': clip['id'],
                'title': clip.get('generated_title', f"片段_{clip['id']}"),
                'start_time': clip['start_time'],
                'end_time': clip['end_time']
            })
        
        # 클립 일괄 생성
        successful_clips = self.video_processor.batch_extract_clips(input_video, clips_data)
        
        logger.info(f"클립 영상 생성 완료, 총 {len(successful_clips)}개 클립")
        return successful_clips
    
    def generate_collections(self, collections_data: List[Dict]) -> List[Dict]:
        """
        컬렉션 영상을 생성합니다
        
        Args:
            collections_data: 컬렉션 데이터
            
        Returns:
            생성된 컬렉션 정보 리스트(영상 경로와 썸네일 경로 포함)
        """
        logger.info("컬렉션 영상 생성을 시작합니다...")
        
        # 컬렉션 영상과 썸네일 생성
        successful_collections = self.video_processor.create_collections_from_metadata(collections_data)
        
        logger.info(f"컬렉션 영상 생성 완료, 총 {len(successful_collections)}개 컬렉션")
        return successful_collections
    
    def save_clip_metadata(self, clips_with_titles: List[Dict], output_path: Optional[Path] = None) -> Path:
        """
        최종 클립 메타데이터를 clips_metadata.json에 저장합니다
        
        Args:
            clips_with_titles: 제목이 붙은 클립 데이터(step4에서 옴)
            output_path: 출력 경로, 기본값은 clips_metadata.json
            
        Returns:
            저장된 파일 경로
            
        Note:
            이 메서드가 저장하는 것은 영상 생성 후의 전체 정보를 담은 최종 클립 메타데이터입니다.
            step4의 step4_titles.json과 달리, 여기서는 프런트엔드에 표시할 최종 데이터를 저장합니다.
        """
        if output_path is None:
            output_path = self.metadata_dir / "clips_metadata.json"
        
        # 디렉터리가 존재하는지 확인
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 데이터 저장
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(clips_with_titles, f, ensure_ascii=False, indent=2)
        
        logger.info(f"클립 메타데이터를 저장했습니다: {output_path}")
        return output_path
    
    def save_collection_metadata(self, collections_data: List[Dict], output_path: Optional[Path] = None) -> Path:
        """
        컬렉션 메타데이터를 저장합니다
        
        Args:
            collections_data: 컬렉션 데이터
            output_path: 출력 경로
            
        Returns:
            저장된 파일 경로
        """
        if output_path is None:
            output_path = self.metadata_dir / "collections_metadata.json"
        
        # 디렉터리가 존재하는지 확인
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 데이터 저장
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(collections_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"컬렉션 메타데이터를 저장했습니다: {output_path}")
        return output_path

def run_step6_video(clips_with_titles_path: Path, collections_path: Path, 
                   input_video: Path, output_dir: Optional[Path] = None, 
                   clips_dir: Optional[str] = None, collections_dir: Optional[str] = None, 
                   metadata_dir: Optional[str] = None) -> Dict:
    """
    Step 6 실행: 영상 자르기
    
    Args:
        clips_with_titles_path: 제목이 붙은 클립 파일 경로
        collections_path: 컬렉션 파일 경로
        input_video: 입력 영상 경로
        output_dir: 출력 디렉터리
        
    Returns:
        생성 결과 정보
    """
    # 데이터 로드
    with open(clips_with_titles_path, 'r', encoding='utf-8') as f:
        clips_with_titles = json.load(f)
    
    with open(collections_path, 'r', encoding='utf-8') as f:
        collections_data = json.load(f)
    
    # 영상 생성기 생성
    generator = VideoGenerator(clips_dir=clips_dir, collections_dir=collections_dir, metadata_dir=metadata_dir)
    
    # 클립 영상 생성
    successful_clips = generator.generate_clips(clips_with_titles, input_video)
    
    # 컬렉션 영상 생성
    successful_collections = generator.generate_collections(collections_data)
    
    # 메타데이터를 프로젝트 디렉터리에 저장
    # 참고: clips_metadata.json은 여기서 저장하며, 최종 클립 메타데이터(영상 경로 등 정보 포함)를 담습니다
    # 이는 step4의 step4_titles.json과 다릅니다. step4는 제목이 붙은 클립 데이터만 저장합니다
    if metadata_dir:
        project_metadata_dir = Path(metadata_dir)
        generator.save_clip_metadata(clips_with_titles, project_metadata_dir / "clips_metadata.json")
        generator.save_collection_metadata(collections_data, project_metadata_dir / "collections_metadata.json")
    else:
        generator.save_clip_metadata(clips_with_titles)
        generator.save_collection_metadata(collections_data)
    
    # 결과 정보 반환
    result = {
        'clips_generated': len(successful_clips),
        'collections_generated': len(successful_collections),
        'clip_paths': [str(path) for path in successful_clips],
        'collection_paths': [collection['video_path'] for collection in successful_collections],
        'collection_thumbnails': [collection['thumbnail_path'] for collection in successful_collections if collection['thumbnail_path']],
        'collections_info': successful_collections  # 완전한 컬렉션 정보 포함
    }
    
    logger.info(f"영상 생성 완료: 클립 {result['clips_generated']}개, 컬렉션 {result['collections_generated']}개")
    
    # 결과를 출력 파일에 저장
    if output_dir is not None:
        output_path = output_dir / "step6_video_output.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        logger.info(f"6단계 결과를 저장했습니다: {output_path}")
    
    return result