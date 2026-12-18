"""
영상 처리 도구
"""
import subprocess
import json
import logging
import re
from typing import List, Dict, Optional
from pathlib import Path
from .ffmpeg_utils import get_ffmpeg_path, get_ffprobe_path

# 가져오기 문제 수정
try:
    from ..core.shared_config import CLIPS_DIR, COLLECTIONS_DIR
except ImportError:
    # 상대 가져오기가 실패하면 절대 가져오기를 시도
    import sys
    from pathlib import Path
    backend_path = Path(__file__).parent.parent
    if str(backend_path) not in sys.path:
        sys.path.insert(0, str(backend_path))
    from ..core.shared_config import CLIPS_DIR, COLLECTIONS_DIR

logger = logging.getLogger(__name__)

class VideoProcessor:
    """영상 처리 도구 클래스"""
    
    def __init__(self, clips_dir: Optional[str] = None, collections_dir: Optional[str] = None):
        # 전달받은 프로젝트별 경로를 강제로 사용하며, 전역 경로를 폴백으로 쓰지 않습니다
        if not clips_dir:
            raise ValueError("clips_dir 매개변수는 필수이며 전역 경로를 사용할 수 없습니다")
        if not collections_dir:
            raise ValueError("collections_dir 매개변수는 필수이며 전역 경로를 사용할 수 없습니다")
        
        self.clips_dir = Path(clips_dir)
        self.collections_dir = Path(collections_dir)
    
    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """
        파일 이름을 정리하고 허용되지 않는 문자를 제거하거나 치환합니다
        
        Args:
            filename: 원본 파일 이름
            
        Returns:
            정리된 파일 이름
        """
        # 허용되지 않는 문자 제거 또는 치환
        # Windows와 Unix 시스템 모두에서 허용되지 않는 문자: < > : " | ? * \ /
        # 밑줄로 치환
        sanitized = re.sub(r'[<>:"|?*\\/]', '_', filename)
        
        # 앞뒤 공백과 점 제거
        sanitized = sanitized.strip(' .')
        
        # 파일 이름이 너무 길어지지 않도록 길이 제한
        if len(sanitized) > 100:
            sanitized = sanitized[:100]
        
        # 파일 이름이 비어 있지 않도록 보장
        if not sanitized:
            sanitized = "untitled"
            
        return sanitized
    
    @staticmethod
    def convert_srt_time_to_ffmpeg_time(srt_time: str) -> str:
        """
        SRT 시간 형식을 FFmpeg 시간 형식으로 변환합니다
        
        Args:
            srt_time: SRT 시간 형식 (예: "00:00:06,140" 또는 "00:00:06.140")
            
        Returns:
            FFmpeg 시간 형식 (예: "00:00:06.140")
        """
        # 쉼표를 점으로 치환
        return srt_time.replace(',', '.')
    
    @staticmethod
    def convert_seconds_to_ffmpeg_time(seconds: float) -> str:
        """
        초를 FFmpeg 시간 형식으로 변환합니다
        
        Args:
            seconds: 초
            
        Returns:
            FFmpeg 시간 형식 (예: "00:00:06.140")
        """
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        milliseconds = int((seconds % 1) * 1000)
        
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{milliseconds:03d}"
    
    @staticmethod
    def convert_ffmpeg_time_to_seconds(time_str: str) -> float:
        """
        FFmpeg 시간 형식을 초로 변환합니다
        
        Args:
            time_str: FFmpeg 시간 형식 (예: "00:00:06.140")
            
        Returns:
            초
        """
        try:
            # 밀리초 부분 처리
            if '.' in time_str:
                time_part, ms_part = time_str.split('.')
                milliseconds = int(ms_part)
            else:
                time_part = time_str
                milliseconds = 0
            
            # 시·분·초 파싱
            h, m, s = map(int, time_part.split(':'))
            
            return h * 3600 + m * 60 + s + milliseconds / 1000
        except Exception as e:
            logger.error(f"시간 형식 변환 실패: {time_str}, 오류: {e}")
            return 0.0
    
    @staticmethod
    def build_extract_clip_command(
        ffmpeg_bin: str,
        input_video: Path,
        output_path: Path,
        start_time: str,
        duration: float,
    ) -> List[str]:
        """클립을 앱 내 <video>에서 재생 가능한 H.264 + AAC로 인코딩합니다.

        예전에는 `-c:v copy`를 썼습니다. Bilibili의 `bestvideo[ext=mp4]`는 자주 HEVC인데, Windows
        WebView2 / macOS WKWebView에 시스템 HEVC 디코더가 없으면 화면이 검게 나오고 소리만 나올 수 있습니다.
        스트림 복사는 start time이 0이 아닌 edit list도 남겨서, Chromium 계열 플레이어에서도 똑같이 검은 화면이 됩니다.
        컬렉션 내보내기는 이미 H.264로 변환했지만, 개별 클립은 예전에 그렇지 않았습니다.
        """
        return [
            ffmpeg_bin,
            "-ss", start_time,
            "-i", str(input_video),
            "-t", f"{duration:.3f}",
            "-map", "0:v:0",
            "-map", "0:a:0?",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-avoid_negative_ts", "make_zero",
            "-y",
            str(output_path),
        ]

    @staticmethod
    def extract_clip(input_video: Path, output_path: Path, 
                    start_time: str, end_time: str) -> bool:
        """
        영상에서 지정한 시간 구간의 클립을 추출합니다
        
        Args:
            input_video: 입력 영상 경로
            output_path: 출력 영상 경로
            start_time: 시작 시간 (형식: "00:01:25,140")
            end_time: 종료 시간 (형식: "00:02:53,500")
            
        Returns:
            성공 여부
        """
        try:
            # 출력 디렉터리가 있는지 확인
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # 시간 형식 변환: SRT 형식에서 FFmpeg 형식으로
            ffmpeg_start_time = VideoProcessor.convert_srt_time_to_ffmpeg_time(start_time)
            ffmpeg_end_time = VideoProcessor.convert_srt_time_to_ffmpeg_time(end_time)
            
            # 지속 시간 계산
            start_seconds = VideoProcessor.convert_ffmpeg_time_to_seconds(ffmpeg_start_time)
            end_seconds = VideoProcessor.convert_ffmpeg_time_to_seconds(ffmpeg_end_time)
            duration = end_seconds - start_seconds
            
            # 브라우저가 디코딩할 수 있는 H.264/yuv420p + AAC로 변환하고, moov를 파일 앞쪽에 둡니다.
            ffmpeg_bin = get_ffmpeg_path()
            cmd = VideoProcessor.build_extract_clip_command(
                ffmpeg_bin, input_video, output_path, ffmpeg_start_time, duration,
            )

            # 명령 실행
            from backend.core.subprocess_safe import run_subprocess

            clip_timeout = max(120.0, min(1800.0, float(duration) * 6.0 + 60.0))
            result = run_subprocess(
                cmd, timeout=clip_timeout, capture_output=True, text=True, encoding='utf-8', errors='ignore'
            )
            
            if result.returncode == 0:
                logger.info(f"영상 클립 추출 성공: {output_path} ({ffmpeg_start_time} -> {ffmpeg_end_time}, 길이: {duration:.2f}초)")
                return True
            logger.warning(f"영상 클립 추출이 처음에 실패해 순수 소프트웨어 libx264 폴백을 시도합니다: {result.stderr[-240:]}")
            fallback_cmd = [
                ffmpeg_bin,
                '-err_detect', 'ignore_err',
                '-fflags', '+genpts+discardcorrupt',
                '-ss', ffmpeg_start_time,
                '-i', str(input_video),
                '-t', str(max(0.1, duration)),
                '-c:v', 'libx264',
                '-preset', 'veryfast',
                '-crf', '22',
                '-pix_fmt', 'yuv420p',
                '-c:a', 'aac',
                '-b:a', '128k',
                '-movflags', '+faststart',
                '-y',
                str(output_path),
            ]
            fallback = run_subprocess(
                fallback_cmd, timeout=clip_timeout, capture_output=True, text=True, encoding='utf-8', errors='ignore'
            )
            if fallback.returncode == 0:
                logger.info(f"순수 소프트웨어 libx264 폴백으로 추출 성공: {output_path}")
                return True
            logger.error(f"영상 클립 추출 실패: {fallback.stderr or result.stderr}")
            return False
                
        except Exception as e:
            logger.error(f"영상 처리 예외: {str(e)}")
            return False
    
    @staticmethod
    def create_collection(clips_list: List[Path], output_path: Path) -> bool:
        """
        여러 영상 클립을 이어 붙여 컬렉션을 만듭니다
        
        Args:
            clips_list: 영상 클립 경로 리스트
            output_path: 출력 컬렉션 경로
            
        Returns:
            성공 여부
        """
        try:
            # 입력 매개변수 검증
            if not clips_list:
                logger.error("clips_list가 비어 있어 컬렉션을 만들 수 없습니다")
                return False
            
            # 모든 영상 파일이 존재하는지 검증
            valid_clips = []
            for clip_path in clips_list:
                if not clip_path.exists():
                    logger.warning(f"영상 파일이 없어 건너뜁니다: {clip_path}")
                    continue
                valid_clips.append(clip_path)
            
            if not valid_clips:
                logger.error("유효한 영상 파일이 없어 컬렉션을 만들 수 없습니다")
                return False
            
            # 출력 디렉터리가 있는지 확인
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # concat 파일 생성
            concat_file = output_path.parent / "concat_list.txt"
            
            with open(concat_file, 'w', encoding='utf-8') as f:
                for clip_path in valid_clips:
                    # 절대 경로를 사용하고 작은따옴표를 이스케이프
                    abs_path = clip_path.absolute()
                    escaped_path = str(abs_path).replace("'", "'\"'\"'")
                    f.write(f"file '{escaped_path}'\n")
            
            # concat 파일 내용 검증
            if concat_file.stat().st_size == 0:
                logger.error("concat 파일이 비어 있어 컬렉션을 만들 수 없습니다")
                concat_file.unlink(missing_ok=True)
                return False
            
            # FFmpeg 명령 구성 - 호환성을 위해 H.264 인코딩 사용
            ffmpeg_bin = get_ffmpeg_path()
            cmd = [
                ffmpeg_bin,
                '-f', 'concat',
                '-safe', '0',
                '-i', str(concat_file),
                '-c:v', 'libx264',  # H.264 비디오 인코딩 사용
                '-preset', 'ultrafast',  # 가장 빠른 인코딩 프리셋 사용
                '-crf', '28',  # 인코딩 속도를 높이려고 품질을 약간 낮춤
                '-c:a', 'aac',  # AAC 오디오 인코딩 사용
                '-b:a', '128k',  # 오디오 비트레이트
                '-movflags', '+faststart',  # 네트워크 재생 최적화
                '-y',
                str(output_path)
            ]
            
            logger.info(f"FFmpeg 명령 실행: {' '.join(cmd)}")

            # 명령 실행
            from backend.core.subprocess_safe import run_subprocess

            concat_timeout = max(300.0, min(3600.0, len(valid_clips) * 120.0))
            result = run_subprocess(
                cmd, timeout=concat_timeout, capture_output=True, text=True, encoding='utf-8', errors='ignore'
            )
            
            # 임시 파일 정리
            concat_file.unlink(missing_ok=True)
            
            if result.returncode == 0:
                logger.info(f"컬렉션 생성 성공: {output_path}")
                return True
            else:
                logger.error(f"컬렉션 생성 실패: {result.stderr}")
                logger.error(f"FFmpeg stdout: {result.stdout}")
                return False
                
        except Exception as e:
            logger.error(f"영상 이어 붙이기 예외: {str(e)}")
            return False
    
    @staticmethod
    def extract_thumbnail(video_path: Path, output_path: Path, time_offset: int = 5) -> bool:
        """
        영상에서 썸네일을 추출합니다
        
        Args:
            video_path: 영상 파일 경로
            output_path: 출력 썸네일 경로
            time_offset: 추출 시점(초)
            
        Returns:
            성공 여부
        """
        try:
            # 출력 디렉터리가 있는지 확인
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # FFmpeg 명령 구성
            ffmpeg_bin = get_ffmpeg_path()
            cmd = [
                ffmpeg_bin,
                '-nostdin',
                '-i', str(video_path),
                '-ss', str(time_offset),
                '-vframes', '1',
                '-q:v', '2',  # 고품질
                '-y',  # 출력 파일 덮어쓰기
                str(output_path)
            ]

            # 명령 실행
            from backend.core.subprocess_safe import run_subprocess

            result = run_subprocess(
                cmd, timeout=60.0, capture_output=True, text=True, encoding='utf-8', errors='ignore'
            )
            
            if result.returncode == 0 and output_path.exists():
                logger.info(f"썸네일 추출 성공: {output_path}")
                return True
            else:
                logger.error(f"썸네일 추출 실패: {result.stderr}")
                return False
                
        except Exception as e:
            logger.error(f"썸네일 추출 예외: {str(e)}")
            return False
    
    @staticmethod
    def get_video_info(video_path: Path) -> Dict:
        """
        영상 정보를 가져옵니다
        
        Args:
            video_path: 영상 파일 경로
            
        Returns:
            영상 정보 딕셔너리
        """
        try:
            ffprobe_bin = get_ffprobe_path()
            cmd = [
                ffprobe_bin,
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                '-show_streams',
                str(video_path)
            ]

            from backend.core.subprocess_safe import run_subprocess

            result = run_subprocess(
                cmd, timeout=30.0, capture_output=True, text=True, encoding='utf-8', errors='ignore'
            )
            
            if result.returncode == 0:
                info = json.loads(result.stdout)
                return {
                    'duration': float(info['format']['duration']),
                    'size': int(info['format']['size']),
                    'bitrate': int(info['format']['bit_rate']),
                    'streams': info['streams']
                }
            else:
                logger.error(f"영상 정보 가져오기 실패: {result.stderr}")
                return {}
                
        except Exception as e:
            logger.error(f"영상 정보 가져오기 예외: {str(e)}")
            return {}
    
    def batch_extract_clips(self, input_video: Path, clips_data: List[Dict]) -> List[Path]:
        """
        영상 클립을 일괄 추출합니다
        
        Args:
            input_video: 입력 영상 경로
            clips_data: 클립 데이터 리스트, 각 요소는 id, title, start_time, end_time을 포함
            
        Returns:
            성공적으로 추출된 클립 경로 리스트
        """
        successful_clips = []
        
        for clip_data in clips_data:
            clip_id = clip_data['id']
            title = clip_data.get('title', f"클립_{clip_id}")
            start_time = clip_data['start_time']
            end_time = clip_data['end_time']
            
            # 시간 형식 처리 - 초 단위 숫자라면 SRT 형식으로 변환
            if isinstance(start_time, (int, float)):
                start_time = VideoProcessor.convert_seconds_to_ffmpeg_time(start_time)
            if isinstance(end_time, (int, float)):
                end_time = VideoProcessor.convert_seconds_to_ffmpeg_time(end_time)
            
            # 제목을 파일 이름으로 쓰고, 허용되지 않는 문자는 정리
            # 이후 컬렉션을 이어 붙일 때 찾을 수 있도록 파일 이름에 clip_id 포함
            safe_title = VideoProcessor.sanitize_filename(title)
            output_path = self.clips_dir / f"{clip_id}_{safe_title}.mp4"
            
            logger.info(f"클립 {clip_id} 추출: {start_time} -> {end_time}, 출력: {output_path}")
            
            if VideoProcessor.extract_clip(input_video, output_path, start_time, end_time):
                successful_clips.append(output_path)
                logger.info(f"클립 {clip_id} 추출 성공")
            else:
                logger.error(f"클립 {clip_id} 추출 실패")
        
        return successful_clips
    
    def create_collections_from_metadata(self, collections_data: List[Dict]) -> List[Dict]:
        """
        메타데이터를 바탕으로 컬렉션을 만듭니다
        
        Args:
            collections_data: 컬렉션 데이터 리스트
            
        Returns:
            성공적으로 만들어진 컬렉션 정보 리스트(영상 경로와 썸네일 경로 포함)
        """
        successful_collections = []
        
        for collection_data in collections_data:
            collection_id = collection_data['id']
            collection_title = collection_data.get('collection_title', f'모음_{collection_id}')
            clip_ids = collection_data['clip_ids']
            
            # 클립 경로 리스트 구성
            clips_list = []
            for clip_id in clip_ids:
                # 해당 클립 파일 찾기
                # 새 파일 이름 형식: {clip_id}_{title}.mp4
                clip_path = self.clips_dir / f"{clip_id}_*.mp4"
                found_clips = list(self.clips_dir.glob(f"{clip_id}_*.mp4"))
                
                if found_clips:
                    found_clip = found_clips[0]  # 첫 번째로 일치하는 파일 사용
                    clips_list.append(found_clip)
                    logger.info(f"컬렉션 {collection_id}의 클립 발견: {found_clip.name}")
                else:
                    logger.warning(f"컬렉션 {collection_id}의 클립 {clip_id}을(를) 찾지 못했습니다")
            
            if clips_list:
                # collection_title을 파일 이름으로 쓰고, 허용되지 않는 문자는 정리
                safe_title = VideoProcessor.sanitize_filename(collection_title)
                output_path = self.collections_dir / f"{safe_title}.mp4"
                
                if VideoProcessor.create_collection(clips_list, output_path):
                    # 컬렉션 썸네일 생성
                    thumbnail_path = None
                    try:
                        thumbnail_filename = f"{collection_id}_{safe_title}_thumbnail.jpg"
                        thumbnail_path = self.collections_dir / thumbnail_filename
                        
                        # 영상에서 썸네일 추출(2초 지점의 프레임)
                        thumbnail_success = VideoProcessor.extract_thumbnail(output_path, thumbnail_path, time_offset=2)
                        if thumbnail_success:
                            logger.info(f"컬렉션 {collection_id} 썸네일 생성 성공: {thumbnail_path}")
                        else:
                            logger.warning(f"컬렉션 {collection_id} 썸네일 생성 실패")
                            thumbnail_path = None
                    except Exception as e:
                        logger.error(f"컬렉션 {collection_id} 썸네일 생성 중 오류: {e}")
                        thumbnail_path = None
                    
                    # 영상 경로와 썸네일 경로를 포함한 정보 반환
                    collection_info = {
                        'collection_id': collection_id,
                        'video_path': str(output_path),
                        'thumbnail_path': str(thumbnail_path) if thumbnail_path else None,
                        'title': collection_title
                    }
                    successful_collections.append(collection_info)
                    logger.info(f"컬렉션 {collection_id} 생성 성공: {output_path}")
            else:
                logger.warning(f"컬렉션 {collection_id}에서 유효한 클립 파일을 하나도 찾지 못했습니다")
        
        return successful_collections