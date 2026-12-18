"""
영상 썸네일 생성 도구
"""
import subprocess
import logging
from pathlib import Path
from typing import Optional
import base64
from PIL import Image
import io
from .ffmpeg_utils import get_ffmpeg_path, get_ffprobe_path

logger = logging.getLogger(__name__)

class ThumbnailGenerator:
    """영상 썸네일 생성기"""
    
    def __init__(self):
        self.supported_formats = ['.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv']
    
    def generate_thumbnail(self, video_path: Path, output_path: Optional[Path] = None, 
                          time_offset: Optional[float] = None, width: int = 320, height: int = 180) -> Optional[Path]:
        """
        영상 썸네일 생성 - 스마트 프레임 선택 전략 사용
        
        Args:
            video_path: 영상 파일 경로
            output_path: 출력 썸네일 경로, None이면 자동 생성
            time_offset: 추출 시점(초), None이면 최적의 시점을 자동 선택
            width: 썸네일 너비
            height: 썸네일 높이
            
        Returns:
            생성된 썸네일 경로, 실패하면 None 반환
        """
        try:
            if not video_path.exists():
                logger.error(f"영상 파일이 없습니다: {video_path}")
                return None
            
            # 파일 형식 확인
            if video_path.suffix.lower() not in self.supported_formats:
                logger.error(f"지원하지 않는 영상 형식: {video_path.suffix}")
                return None
            
            # 출력 경로 생성
            if output_path is None:
                output_path = video_path.parent / f"{video_path.stem}_thumbnail.jpg"
            
            # 출력 디렉터리가 있는지 확인
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # 스마트하게 시점 선택
            if time_offset is None:
                time_offset = self._get_optimal_thumbnail_time(video_path)
            
            # 영상 커버 사용 여부 확인
            if time_offset == -1.0:
                # 영상 커버 사용
                cover_path = video_path.parent / f"{video_path.stem}_cover.jpg"
                if cover_path.exists():
                    # 커버 파일을 그대로 복사하고 크기 조정
                    ffmpeg_bin = get_ffmpeg_path()
                    cmd = [
                        ffmpeg_bin,
                        '-i', str(cover_path),
                        '-vf', f'scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black',
                        '-q:v', '2',
                        '-y',
                        str(output_path)
                    ]
                    logger.info(f"영상 커버로 썸네일 생성: {cover_path} -> {output_path}")
                else:
                    # 커버가 없으면 기본 시점으로 대체
                    time_offset = 1.0
                    cmd = [
                        get_ffmpeg_path(),
                        '-ss', str(time_offset),
                        '-i', str(video_path),
                        '-vframes', '1',
                        '-vf', f'scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black',
                        '-q:v', '2',
                        '-y',
                        str(output_path)
                    ]
                    logger.info(f"커버가 없어 기본 시점으로 대체: {time_offset}초")
            else:
                # 지정한 시점 사용
                logger.info(f"영상 {video_path.name}의 썸네일 시점 선택: {time_offset}초")
                ffmpeg_bin = get_ffmpeg_path()
                cmd = [
                    ffmpeg_bin,
                    '-ss', str(time_offset),  # 지정한 시간으로 이동
                    '-i', str(video_path),    # 입력 영상
                    '-vframes', '1',          # 한 프레임만 추출
                    '-vf', f'scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black',  # 크기 조정 후 가운데 정렬
                    '-q:v', '2',              # 고품질
                    '-y',                     # 출력 파일 덮어쓰기
                    str(output_path)
                ]
            
            logger.info(f"썸네일 생성: {video_path} -> {output_path}")
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
            
            if result.returncode == 0:
                logger.info(f"썸네일 생성 성공: {output_path}")
                return output_path
            else:
                logger.error(f"썸네일 생성 실패: {result.stderr}")
                return None
                
        except subprocess.TimeoutExpired:
            logger.error(f"썸네일 생성 시간 초과: {video_path}")
            return None
        except Exception as e:
            logger.error(f"썸네일 생성 예외: {e}")
            return None
    
    def _extract_video_cover(self, video_path: Path) -> Optional[Path]:
        """
        영상의 커버 이미지 추출을 시도합니다
        
        Args:
            video_path: 영상 파일 경로
            
        Returns:
            커버 이미지 경로, 없으면 None 반환
        """
        try:
            # Only an attached picture is a cover. A normal video stream must
            # follow the duration-based frame selection below (often not frame 0).
            info = self.get_video_info(video_path) or {}
            cover = next((stream for stream in info.get('streams', [])
                          if stream.get('disposition', {}).get('attached_pic') == 1), None)
            if cover is None or not isinstance(cover.get('index'), int):
                return None
            ffmpeg_bin = get_ffmpeg_path()
            cmd = [
                ffmpeg_bin,
                '-i', str(video_path),
                '-map', f"0:{cover['index']}",
                '-an',  # 오디오 비활성화
                '-vcodec', 'mjpeg',  # Decode video to a real JPEG, never copy H.264/HEVC bytes
                '-f', 'image2',
                '-vframes', '1',
                '-y',
                str(video_path.parent / f"{video_path.stem}_cover.jpg")
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=10)
            if result.returncode == 0:
                cover_path = video_path.parent / f"{video_path.stem}_cover.jpg"
                if cover_path.exists() and cover_path.stat().st_size > 0:
                    with Image.open(cover_path) as image:
                        image.verify()
                    logger.info(f"영상 커버 추출 성공: {cover_path}")
                    return cover_path
            
            return None
            
        except Exception as e:
            logger.debug(f"영상 커버 추출 실패: {e}")
            return None
    
    def _get_optimal_thumbnail_time(self, video_path: Path) -> float:
        """
        최적의 썸네일 시점을 스마트하게 선택합니다
        
        전략:
        1. 영상 커버가 있으면 우선 추출을 시도
        2. 영상이 매우 짧으면(<30초) 중간 위치를 선택
        3. 영상 길이가 중간이면(30초~5분) 10% 위치를 선택
        4. 영상이 매우 길면(>5분) 5% 위치를 선택
        5. 시작과 끝은 보통 검은 화면이나 전환 구간이므로 피함
        
        Args:
            video_path: 영상 파일 경로
            
        Returns:
            최적 시점(초)
        """
        try:
            # 먼저 영상 커버 추출을 시도
            cover_path = self._extract_video_cover(video_path)
            if cover_path:
                logger.info(f"영상 커버를 썸네일로 사용: {cover_path}")
                # 커버 추출에 성공하면 커버를 쓴다는 의미의 특수값을 반환
                return -1.0  # 특수값, 커버 사용을 의미
            
            # 영상 정보 가져오기
            video_info = self.get_video_info(video_path)
            if not video_info:
                logger.warning(f"영상 정보를 가져올 수 없어 기본 시점을 사용: {video_path}")
                return 1.0
            
            # 영상 길이 가져오기
            duration = float(video_info.get('format', {}).get('duration', 0))
            if duration <= 0:
                logger.warning(f"영상 길이가 0이라 기본 시점을 사용: {video_path}")
                return 1.0
            
            logger.info(f"영상 길이: {duration}초")
            
            # 스마트하게 시점 선택
            if duration < 30:
                # 짧은 영상: 중간 위치 선택
                optimal_time = duration * 0.5
            elif duration < 300:  # 5분
                # 중간 길이: 10% 위치를 선택, 시작 부분의 검은 화면 가능성을 피함
                optimal_time = duration * 0.1
            else:
                # 긴 영상: 5% 위치를 선택
                optimal_time = duration * 0.05
            
            # 시점이 합리적인지 확인(최소 1초, 영상 길이를 넘지 않게)
            optimal_time = max(0.0, min(optimal_time, max(0.0, duration - 0.05)))
            
            logger.info(f"영상 {video_path.name}의 최적 시점 선택: {optimal_time}초 (총 길이: {duration}초)")
            return optimal_time
            
        except Exception as e:
            logger.error(f"최적 시점 선택 실패: {e}")
            return 1.0
    
    def generate_thumbnail_base64(self, video_path: Path, time_offset: Optional[float] = None, 
                                 width: int = 320, height: int = 180) -> Optional[str]:
        """
        썸네일을 생성하고 base64 인코딩을 반환합니다
        
        Args:
            video_path: 영상 파일 경로
            time_offset: 추출 시점(초), None이면 최적의 시점을 자동 선택
            width: 썸네일 너비
            height: 썸네일 높이
            
        Returns:
            base64 인코딩된 썸네일 데이터, 실패하면 None 반환
        """
        try:
            # 임시 썸네일 생성
            temp_path = video_path.parent / f"temp_thumbnail_{video_path.stem}.jpg"
            thumbnail_path = self.generate_thumbnail(video_path, temp_path, time_offset, width, height)
            
            if thumbnail_path and thumbnail_path.exists():
                # 이미지를 읽어 base64로 변환
                with open(thumbnail_path, 'rb') as f:
                    image_data = f.read()
                    base64_data = base64.b64encode(image_data).decode('utf-8')
                
                # 임시 파일 정리
                try:
                    temp_path.unlink()
                except:
                    pass
                
                return f"data:image/jpeg;base64,{base64_data}"
            else:
                return None
                
        except Exception as e:
            logger.error(f"base64 썸네일 생성 실패: {e}")
            return None
    
    def get_video_info(self, video_path: Path) -> Optional[dict]:
        """
        영상 정보를 가져옵니다
        
        Args:
            video_path: 영상 파일 경로
            
        Returns:
            영상 정보 딕셔너리, 실패하면 None 반환
        """
        try:
            if not video_path.exists():
                return None
            
            ffprobe_bin = get_ffprobe_path()
            cmd = [
                ffprobe_bin,
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                '-show_streams',
                str(video_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=10)
            
            if result.returncode == 0:
                import json
                return json.loads(result.stdout)
            else:
                logger.error(f"영상 정보 가져오기 실패: {result.stderr}")
                return None
                
        except Exception as e:
            logger.error(f"영상 정보 가져오기 예외: {e}")
            return None

# 편의 함수
def generate_project_thumbnail(project_id: str, video_path: Path) -> Optional[str]:
    """
    프로젝트의 썸네일을 생성합니다
    
    Args:
        project_id: 프로젝트 ID
        video_path: 영상 파일 경로
        
    Returns:
        base64 인코딩된 썸네일 데이터
    """
    generator = ThumbnailGenerator()
    return generator.generate_thumbnail_base64(video_path)

