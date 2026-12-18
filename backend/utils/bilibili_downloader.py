#!/usr/bin/env python3
"""
Bilibili 영상 다운로더 - yt-dlp 기반으로 Bilibili 영상과 자막을 다운로드
자동 클립 도구 프로젝트에 통합
"""

import os
import re
import asyncio
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Callable
from datetime import datetime
import yt_dlp

from .ffmpeg_utils import ytdlp_ffmpeg_options

try:
    from .error_handler import FileIOError, ValidationError, ProcessingError
except ImportError:
    # 단독 실행 시의 가져오기
    import sys
    sys.path.append(str(Path(__file__).parent.parent))
    from ..utils.error_handler import FileIOError, ValidationError, ProcessingError

logger = logging.getLogger(__name__)

class BilibiliVideoInfo:
    """Bilibili 영상 정보 클래스"""
    def __init__(self, info_dict: Dict[str, Any]):
        self.bvid = info_dict.get('id', '')
        self.title = info_dict.get('title', 'unknown_video')
        self.duration = info_dict.get('duration', 0)
        self.uploader = info_dict.get('uploader', 'unknown')
        self.description = info_dict.get('description', '')
        self.thumbnail_url = info_dict.get('thumbnail', '')
        self.view_count = info_dict.get('view_count', 0)
        self.upload_date = info_dict.get('upload_date', '')
        self.webpage_url = info_dict.get('webpage_url', '')
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리 형식으로 변환"""
        return {
            'bvid': self.bvid,
            'title': self.title,
            'duration': self.duration,
            'uploader': self.uploader,
            'description': self.description,
            'thumbnail_url': self.thumbnail_url,
            'view_count': self.view_count,
            'upload_date': self.upload_date,
            'webpage_url': self.webpage_url
        }

class BilibiliDownloader:
    """Bilibili 영상 다운로더"""
    
    def __init__(self, download_dir: Optional[Path] = None, browser: Optional[str] = None):
        """
        다운로더를 초기화합니다
        
        Args:
            download_dir: 다운로드 디렉터리, 기본값은 현재 디렉터리
            browser: 브라우저 종류, cookies를 가져오는 데 사용
        """
        self.download_dir = download_dir or Path.cwd()
        self.browser = browser
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
    def validate_bilibili_url(self, url: str) -> bool:
        """
        Bilibili 영상 링크 형식을 검증합니다
        
        Args:
            url: 영상 링크
            
        Returns:
            유효한 Bilibili 링크인지 여부
        """
        bilibili_patterns = [
            r'https?://www\.bilibili\.com/video/[Bb][Vv][0-9A-Za-z]+',
            r'https?://bilibili\.com/video/[Bb][Vv][0-9A-Za-z]+',
            r'https?://b23\.tv/[0-9A-Za-z]+',
            r'https?://www\.bilibili\.com/video/av\d+',
            r'https?://bilibili\.com/video/av\d+'
        ]
        
        return any(re.match(pattern, url) for pattern in bilibili_patterns)
    
    async def get_video_info(self, url: str) -> BilibiliVideoInfo:
        """
        영상 정보를 가져옵니다(다운로드하지 않음)
        
        Args:
            url: 영상 링크
            
        Returns:
            영상 정보 객체
        """
        if not self.validate_bilibili_url(url):
            raise ValidationError(f"유효하지 않은 Bilibili 영상 링크: {url}")
        
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
        }
        
        if self.browser:
            ydl_opts['cookiesfrombrowser'] = (self.browser.lower(),)
        
        try:
            loop = asyncio.get_event_loop()
            info_dict = await loop.run_in_executor(
                None, 
                self._extract_info_sync, 
                url, 
                ydl_opts
            )
            return BilibiliVideoInfo(info_dict)
        except Exception as e:
            raise ProcessingError(f"영상 정보 가져오기 실패: {str(e)}")
    
    def _extract_info_sync(self, url: str, ydl_opts: Dict[str, Any]) -> Dict[str, Any]:
        """동기 방식으로 영상 정보를 추출합니다"""
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(url, download=False)
    
    async def download_video_and_subtitle(
        self, 
        url: str, 
        progress_callback: Optional[Callable[[str, float], None]] = None
    ) -> Dict[str, str]:
        """
        영상과 자막 파일을 다운로드합니다
        
        Args:
            url: 영상 링크
            progress_callback: 진행 콜백 함수, 매개변수는 (상태 정보, 진행률 %)
            
        Returns:
            video_path와 subtitle_path를 담은 딕셔너리
        """
        if not self.validate_bilibili_url(url):
            raise ValidationError(f"유효하지 않은 Bilibili 영상 링크: {url}")
        
        # 영상 정보 가져오기
        video_info = await self.get_video_info(url)
        
        # 파일 이름 정리, 특수 문자 제거
        safe_title = self._sanitize_filename(video_info.title)
        
        # 다운로드 옵션 설정 - 자막 다운로드 전략 개선
        ydl_opts = {
            'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
            'merge_output_format': 'mp4',
            **ytdlp_ffmpeg_options(),
            'writesubtitles': True,
            'writeautomaticsub': True,  # 자동 생성 자막도 함께 다운로드 시도
            'subtitleslangs': ['ai-zh', 'zh-Hans', 'zh-CN', 'zh', 'en'],  # 여러 자막 언어, 간체 중국어 우선
            'subtitlesformat': 'srt',  # SRT 형식 강제
            'outtmpl': str(self.download_dir / f'{safe_title}.%(ext)s'),
            'noplaylist': True,
            'quiet': True,
            'progress': True,
            'no_warnings': False,  # 디버깅을 위해 경고 정보 표시
        }
        
        if self.browser:
            ydl_opts['cookiesfrombrowser'] = (self.browser.lower(),)
        
        # 진행 훅 추가
        if progress_callback:
            ydl_opts['progress_hooks'] = [self._create_progress_hook(progress_callback)]
        
        try:
            if progress_callback:
                progress_callback("영상과 자막 다운로드를 시작합니다...", 0)
            
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                self._download_sync,
                url,
                ydl_opts
            )
            
            # 다운로드된 파일 찾기
            video_path = self._find_downloaded_video(safe_title)
            subtitle_path = self._find_downloaded_subtitle(safe_title)
            
            # 첫 시도에서 자막을 찾지 못하면 다른 자막 획득 전략을 시도
            if not subtitle_path:
                logger.info("첫 번째 자막 다운로드가 실패해 대체 전략을 시도합니다...")
                subtitle_path = await self._try_alternative_subtitle_strategies(url, safe_title)
            
            if progress_callback:
                progress_callback("다운로드 완료", 100)
            
            result = {
                'video_path': str(video_path) if video_path else '',
                'subtitle_path': str(subtitle_path) if subtitle_path else '',
                'video_info': video_info.to_dict()
            }
            
            logger.info(f"다운로드 완료: {video_info.title}")
            return result
            
        except Exception as e:
            error_msg = f"다운로드 실패: {str(e)}"
            if progress_callback:
                progress_callback(error_msg, 0)
            raise ProcessingError(error_msg)
    
    async def _try_alternative_subtitle_strategies(self, url: str, safe_title: str) -> Optional[Path]:
        """여러 가지 자막 획득 전략을 시도합니다"""
        strategies = [
            self._try_download_with_different_langs,
            self._try_download_without_cookies,
            self._try_extract_from_video_metadata
        ]
        
        for strategy in strategies:
            try:
                subtitle_path = await strategy(url, safe_title)
                if subtitle_path:
                    logger.info(f"대체 자막 전략 성공: {strategy.__name__}")
                    return subtitle_path
            except Exception as e:
                logger.warning(f"대체 자막 전략 실패 {strategy.__name__}: {e}")
                continue
        
        logger.warning("모든 자막 획득 전략이 실패했습니다")
        return None
    
    async def _try_download_with_different_langs(self, url: str, safe_title: str) -> Optional[Path]:
        """다른 언어의 자막 다운로드를 시도합니다"""
        logger.info("다른 언어의 자막 다운로드를 시도합니다...")
        
        # 다양한 자막 언어 조합 시도
        lang_combinations = [
            ['zh-Hans', 'zh-CN', 'zh'],  # 간체 중국어
            ['en', 'en-US'],    # 영어
            ['ai-zh'],          # AI 중국어 자막
            ['auto']            # 자동 감지
        ]
        
        for langs in lang_combinations:
            try:
                ydl_opts = {
                    'skip_download': True,  # 자막만 다운로드하고 영상은 다운로드하지 않음
                    'writesubtitles': True,
                    'writeautomaticsub': True,
                    'subtitleslangs': langs,
                    'subtitlesformat': 'srt',
                    **ytdlp_ffmpeg_options(),
                    'outtmpl': str(self.download_dir / f'{safe_title}_sub.%(ext)s'),
                    'noplaylist': True,
                    'quiet': True,
                }
                
                if self.browser:
                    ydl_opts['cookiesfrombrowser'] = (self.browser.lower(),)
                
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self._download_sync, url, ydl_opts)
                
                # 자막 파일 찾기
                subtitle_path = self._find_downloaded_subtitle(safe_title + "_sub")
                if subtitle_path:
                    return subtitle_path
                    
            except Exception as e:
                logger.debug(f"언어 {langs} 시도 실패: {e}")
                continue
        
        return None
    
    async def _try_download_without_cookies(self, url: str, safe_title: str) -> Optional[Path]:
        """cookies 없이 자막 다운로드를 시도합니다(일부 공개 자막은 로그인이 필요 없을 수 있음)"""
        logger.info("cookies 없이 자막 다운로드를 시도합니다...")
        
        try:
            ydl_opts = {
                'skip_download': True,  # 자막만 다운로드하고 영상은 다운로드하지 않음
                'writesubtitles': True,
                'writeautomaticsub': True,
                'subtitleslangs': ['zh-Hans', 'zh-CN', 'zh', 'en'],
                'subtitlesformat': 'srt',
                **ytdlp_ffmpeg_options(),
                'outtmpl': str(self.download_dir / f'{safe_title}_nocookie.%(ext)s'),
                'noplaylist': True,
                'quiet': True,
            }
            
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._download_sync, url, ydl_opts)
            
            subtitle_path = self._find_downloaded_subtitle(safe_title + "_nocookie")
            return subtitle_path
            
        except Exception as e:
            logger.debug(f"cookies 없이 다운로드 실패: {e}")
            return None
    
    async def _try_extract_from_video_metadata(self, url: str, safe_title: str) -> Optional[Path]:
        """영상 메타데이터에서 자막 정보 추출을 시도합니다"""
        logger.info("영상 메타데이터에서 자막 정보 추출을 시도합니다...")
        
        try:
            # 영상 상세 정보 가져오기
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
            }
            
            if self.browser:
                ydl_opts['cookiesfrombrowser'] = (self.browser.lower(),)
            
            loop = asyncio.get_event_loop()
            info_dict = await loop.run_in_executor(None, self._extract_info_sync, url, ydl_opts)
            
            # 자막 정보가 있는지 확인
            subtitles = info_dict.get('subtitles', {})
            auto_subtitles = info_dict.get('automatic_captions', {})
            
            if subtitles or auto_subtitles:
                logger.info(f"자막 정보 발견: {list(subtitles.keys()) + list(auto_subtitles.keys())}")
                # 여기서 자막 정보를 더 처리할 수 있습니다
                return None  # 일단 None 반환, 이후 확장 가능
            
            return None
            
        except Exception as e:
            logger.debug(f"영상 메타데이터 추출 실패: {e}")
            return None
    
    def _download_sync(self, url: str, ydl_opts: Dict[str, Any]):
        """동기 방식으로 다운로드"""
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
    
    def _create_progress_hook(self, progress_callback: Callable[[str, float], None]):
        """진행 콜백 훅을 만듭니다"""
        def progress_hook(d):
            if d['status'] == 'downloading':
                if 'total_bytes' in d and d['total_bytes']:
                    progress = (d['downloaded_bytes'] / d['total_bytes']) * 100
                elif '_percent_str' in d:
                    # 퍼센트 문자열에서 숫자 추출
                    percent_str = d['_percent_str'].strip().rstrip('%')
                    try:
                        progress = float(percent_str)
                    except ValueError:
                        progress = 0
                else:
                    progress = 0
                
                speed = d.get('_speed_str', '')
                eta = d.get('_eta_str', '')
                status = f"다운로드 중... {speed} ETA: {eta}"
                progress_callback(status, progress)
            elif d['status'] == 'finished':
                progress_callback("다운로드 완료, 처리 중...", 95)
        
        return progress_hook
    
    def _sanitize_filename(self, filename: str) -> str:
        """파일 이름을 정리하고 안전하지 않은 문자를 제거합니다"""
        # 안전하지 않은 문자 제거 또는 치환
        unsafe_chars = '<>:"/\\|?*'
        for char in unsafe_chars:
            filename = filename.replace(char, '_')
        
        # 파일 이름 길이 제한
        if len(filename) > 100:
            filename = filename[:100]
        
        return filename.strip()
    
    def _find_downloaded_video(self, title: str) -> Optional[Path]:
        """다운로드된 영상 파일을 찾습니다"""
        possible_extensions = ['.mp4', '.mkv', '.webm', '.flv']
        
        for ext in possible_extensions:
            video_path = self.download_dir / f"{title}{ext}"
            if video_path.exists():
                return video_path
        
        # 정확히 일치하지 않으면 유사 일치를 시도
        for file_path in self.download_dir.glob(f"{title}*"):
            if file_path.suffix.lower() in possible_extensions:
                return file_path
        
        return None
    
    @staticmethod
    def _subtitle_priority(path: Path, title: str) -> tuple[int, str]:
        """Rank candidate .srt tracks so Simplified Chinese (ai-zh / zh-Hans / zh-CN / zh) beats zh-Hant/zh-HK/zh-TW."""
        stem = path.stem
        suffix = stem[len(title):] if stem.startswith(title) else stem
        lang = suffix.lstrip('._- ').lower()
        if lang in ('ai-zh', 'zh-hans', 'zh-cn', 'zh-sg') or lang.startswith(('zh-hans-', 'zh-cn-')):
            return (0, path.name)
        if lang == 'zh':
            return (1, path.name)
        if lang.startswith('zh-') and not any(tok in lang for tok in ('hant', 'tw', 'hk', 'mo')):
            return (2, path.name)
        if lang.startswith(('zh-hant', 'zh-tw', 'zh-hk', 'zh-mo')):
            return (3, path.name)
        if lang == 'en' or lang.startswith('en-'):
            return (4, path.name)
        return (5, path.name)

    def _find_downloaded_subtitle(self, title: str) -> Optional[Path]:
        """다운로드된 자막 파일을 찾습니다 - 간체 중국어 우선, 번체 자막을 잘못 고르지 않도록 함"""
        logger.info(f"자막 파일을 찾는 중, 제목: {title}")
        
        # 먼저 AI 자막 파일 확인
        ai_subtitle_path = self.download_dir / f"{title}.ai-zh.srt"
        if ai_subtitle_path.exists():
            # 표준 형식으로 이름 변경
            standard_path = self.download_dir / f"{title}.srt"
            if not standard_path.exists():
                ai_subtitle_path.rename(standard_path)
                logger.info(f"AI 자막 파일 이름 변경: {title}.ai-zh.srt -> {title}.srt")
                return standard_path
            return ai_subtitle_path
        
        # 이미 표준 형식인지 확인
        standard_path = self.download_dir / f"{title}.srt"
        if standard_path.exists():
            logger.info(f"표준 자막 파일 발견: {title}.srt")
            return standard_path
        
        # 자막 파일을 유사 일치로 찾아 언어 우선순위로 정렬(간체 중국어가 번체보다 우선)
        candidates = list(self.download_dir.glob(f"{title}*.srt"))
        if candidates:
            best = min(candidates, key=lambda p: self._subtitle_priority(p, title))
            logger.info(f"자막 파일 발견: {best.name}")
            return best
        
        logger.warning(f"자막 파일을 찾지 못함, 제목: {title}")
        return None
    
    def _convert_vtt_to_srt(self, vtt_path: Path, srt_path: Path):
        """VTT 자막 파일을 SRT 형식으로 변환합니다"""
        try:
            with open(vtt_path, 'r', encoding='utf-8') as vtt_file:
                vtt_content = vtt_file.read()
            
            # 간단한 VTT → SRT 변환
            lines = vtt_content.split('\n')
            srt_lines = []
            subtitle_count = 1
            
            i = 0
            while i < len(lines):
                line = lines[i].strip()
                
                # VTT 헤더 정보 건너뛰기
                if line.startswith('WEBVTT') or line.startswith('NOTE') or not line:
                    i += 1
                    continue
                
                # 타임스탬프 줄 찾기
                if '-->' in line:
                    # 시간 형식 변환 (VTT는 점, SRT는 쉼표 사용)
                    time_line = line.replace('.', ',')
                    srt_lines.append(str(subtitle_count))
                    srt_lines.append(time_line)
                    
                    # 자막 텍스트 가져오기
                    i += 1
                    subtitle_text = []
                    while i < len(lines) and lines[i].strip():
                        subtitle_text.append(lines[i].strip())
                        i += 1
                    
                    srt_lines.extend(subtitle_text)
                    srt_lines.append('')  # 빈 줄로 구분
                    subtitle_count += 1
                
                i += 1
            
            # SRT 파일 쓰기
            with open(srt_path, 'w', encoding='utf-8') as srt_file:
                srt_file.write('\n'.join(srt_lines))
                
        except Exception as e:
            logger.error(f"VTT → SRT 변환 실패: {e}")
            raise
    
    def cleanup_temp_files(self, title: str):
        """임시 파일을 정리합니다"""
        try:
            # 생성됐을 수 있는 임시 파일 정리
            for pattern in [f"{title}*.part", f"{title}*.tmp", f"{title}*.ytdl"]:
                for temp_file in self.download_dir.glob(pattern):
                    temp_file.unlink(missing_ok=True)
        except Exception as e:
            logger.warning(f"임시 파일 정리 실패: {e}")

# 편의 함수
async def download_bilibili_video(
    url: str, 
    download_dir: Optional[Path] = None,
    browser: Optional[str] = None,
    progress_callback: Optional[Callable[[str, float], None]] = None
) -> Dict[str, str]:
    """
    편의용 Bilibili 영상 다운로드 함수
    
    Args:
        url: Bilibili 영상 링크
        download_dir: 다운로드 디렉터리
        browser: 브라우저 종류
        progress_callback: 진행 콜백 함수
        
    Returns:
        video_path와 subtitle_path를 담은 딕셔너리
    """
    downloader = BilibiliDownloader(download_dir, browser)
    return await downloader.download_video_and_subtitle(url, progress_callback)

async def get_bilibili_video_info(url: str, browser: Optional[str] = None) -> BilibiliVideoInfo:
    """
    편의용 Bilibili 영상 정보 가져오기 함수
    
    Args:
        url: Bilibili 영상 링크
        browser: 브라우저 종류
        
    Returns:
        영상 정보 객체
    """
    downloader = BilibiliDownloader(browser=browser)
    return await downloader.get_video_info(url)