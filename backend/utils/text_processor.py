"""
텍스트 처리 도구
"""
import json
import logging
import re
from typing import List, Dict, Any, Optional
from pathlib import Path

# 가져오기 문제 수정
try:
    from ..core.shared_config import CHUNK_SIZE
except ImportError:
    # 상대 가져오기가 실패하면 절대 가져오기를 시도
    import sys
    from pathlib import Path
    backend_path = Path(__file__).parent.parent
    if str(backend_path) not in sys.path:
        sys.path.insert(0, str(backend_path))
    from core.shared_config import CHUNK_SIZE

import pysrt

logger = logging.getLogger(__name__)

class TextProcessor:
    """텍스트 처리 도구 클래스"""
    
    @staticmethod
    def chunk_text(text: str, chunk_size: int = CHUNK_SIZE) -> List[str]:
        """
        긴 텍스트를 지정한 크기로 분할합니다
        
        Args:
            text: 입력 텍스트
            chunk_size: 블록 크기
            
        Returns:
            텍스트 블록 리스트
        """
        if len(text) <= chunk_size:
            return [text]
        
        chunks = []
        current_chunk = ""
        
        # 문단 단위로 분할
        paragraphs = text.split('\n')
        
        for paragraph in paragraphs:
            # 현재 블록에 새 문단을 더해도 제한을 넘지 않으면 추가
            if len(current_chunk) + len(paragraph) + 1 <= chunk_size:
                current_chunk += paragraph + '\n'
            else:
                # 현재 블록이 비어 있지 않으면 저장
                if current_chunk.strip():
                    chunks.append(current_chunk.strip())
                
                # 문단 하나만으로도 제한을 넘으면 더 분할해야 함
                if len(paragraph) > chunk_size:
                    # 문장 단위로 분할
                    sentences = re.split(r'[。！？]', paragraph)
                    temp_chunk = ""
                    for sentence in sentences:
                        if len(temp_chunk) + len(sentence) + 1 <= chunk_size:
                            temp_chunk += sentence + "。"
                        else:
                            if temp_chunk:
                                chunks.append(temp_chunk.strip())
                            temp_chunk = sentence + "。"
                    current_chunk = temp_chunk
                else:
                    current_chunk = paragraph + '\n'
        
        # 마지막 블록 추가
        if current_chunk.strip():
            chunks.append(current_chunk.strip())
        
        return chunks
    
    @staticmethod
    def limit_srt_chunk_size(chunks: List[Dict], max_chars: int) -> List[Dict]:
        """설정에 따라 모델 입력 글자 수를 제한합니다. 완전한 자막 cue와 절대 타임라인은 유지합니다."""
        result = []
        for chunk in chunks:
            entries, length = [], 0
            def append_group():
                result.append({"chunk_index": len(result),
                               "text": " ".join(entry["text"] for entry in entries),
                               "start_time": entries[0]["start_time"],
                               "end_time": entries[-1]["end_time"], "srt_entries": list(entries)})
            for entry in chunk["srt_entries"]:
                size = len(entry["text"]) + (1 if entries else 0)
                if entries and length + size > max_chars:
                    append_group()
                    entries, length = [], 0
                    size = len(entry["text"])
                entries.append(entry)
                length += size
            if entries:
                append_group()
        return result

    def chunk_srt_data(self, srt_data: List[Dict], interval_minutes: int = 30, pause_threshold_ms: int = 1000) -> List[Dict]:
        """
        멈춤 시간을 기준으로 SRT 데이터를 대략 같은 시간 길이의 블록으로 나눕니다.
        이렇게 하면 대화 중간에서 끊기는 것을 피할 수 있습니다.

        Args:
            srt_data: SRT 데이터 리스트
            interval_minutes: 각 블록의 목표 시간 길이(분)
            pause_threshold_ms: 멈춤으로 인식하는 최소 밀리초

        Returns:
            구조화된 블록 리스트. 안의 srt_entries에는 임시 처리 필드가 포함되지 않습니다.
        """
        if not srt_data:
            return []

        # 원본 데이터를 수정하지 않고 초 단위 값을 가진 새 리스트 생성
        srt_data_with_seconds = []
        for sub in srt_data:
            entry = sub.copy()
            entry['start_seconds'] = self.time_to_seconds(sub['start_time'])
            entry['end_seconds'] = self.time_to_seconds(sub['end_time'])
            srt_data_with_seconds.append(entry)

        interval_seconds = interval_minutes * 60
        chunks = []
        current_chunk_start_index = 0
        chunk_index = 0
        
        last_cut_time = 0
        
        while current_chunk_start_index < len(srt_data_with_seconds):
            target_cut_time = last_cut_time + interval_seconds
            
            # 목표 시간에 가까운 최적의 분할 지점 찾기
            best_cut_index = -1
            
            # 현재 블록 시작 이후 목표 시간의 90%~110% 범위에서 멈춤 하나 찾기
            search_start_index = current_chunk_start_index
            while search_start_index < len(srt_data_with_seconds) and srt_data_with_seconds[search_start_index]['start_seconds'] < target_cut_time * 0.9:
                search_start_index += 1

            # 탐색 시작점부터 임계값을 넘는 멈춤 찾기
            for i in range(search_start_index, len(srt_data_with_seconds) - 1):
                current_sub = srt_data_with_seconds[i]
                next_sub = srt_data_with_seconds[i+1]
                
                # 이미 목표 시간의 110%를 넘었다면 탐색 중지
                if current_sub['start_seconds'] > target_cut_time * 1.1:
                    break
                
                # 두 자막 항목 사이의 멈춤 시간 계산
                pause = next_sub['start_seconds'] - current_sub['end_seconds']
                if pause * 1000 >= pause_threshold_ms:
                    best_cut_index = i + 1  # 멈춤 뒤에서 분할
                    break
            
            # 적절한 멈춤 지점을 찾지 못하면 목표 시간 지점에서 강제로 분할
            if best_cut_index == -1:
                # 목표 시간에 가장 가까운 자막 항목 찾기
                i = current_chunk_start_index
                while i < len(srt_data_with_seconds) and srt_data_with_seconds[i]['start_seconds'] < target_cut_time:
                    i += 1
                best_cut_index = i if i < len(srt_data_with_seconds) else len(srt_data_with_seconds)

            # 분할 지점이 유효하지 않거나 너무 작으면 나머지 전부를 한 블록으로 처리
            if best_cut_index <= current_chunk_start_index:
                 best_cut_index = len(srt_data_with_seconds)

            # 블록 생성
            chunk_entries_with_seconds = srt_data_with_seconds[current_chunk_start_index:best_cut_index]
            if not chunk_entries_with_seconds:
                break

            # 임시 필드를 제거해 깨끗한 srt_entries 얻기
            chunk_entries = []
            for entry in chunk_entries_with_seconds:
                clean_entry = entry.copy()
                del clean_entry['start_seconds']
                del clean_entry['end_seconds']
                chunk_entries.append(clean_entry)
            
            start_time = chunk_entries[0]['start_time']
            end_time = chunk_entries[-1]['end_time']
            text = " ".join([entry['text'] for entry in chunk_entries])
            
            chunks.append({
                "chunk_index": chunk_index,
                "text": text,
                "start_time": start_time,
                "end_time": end_time,
                "srt_entries": chunk_entries
            })
            
            chunk_index += 1
            last_cut_time = chunk_entries_with_seconds[-1]['end_seconds']
            current_chunk_start_index = best_cut_index
            
        return chunks

    @staticmethod
    def has_usable_srt(path: Path | None) -> bool:
        """A file is usable only with a parsed, nonempty cue and a positive time span."""
        if path is None or not Path(path).is_file():
            return False
        for cue in TextProcessor.parse_srt(Path(path)):
            start = pysrt.SubRipTime.from_string(cue['start_time']).ordinal
            end = pysrt.SubRipTime.from_string(cue['end_time']).ordinal
            if cue['text'].strip() and 0 <= start < end:
                return True
        return False

    @staticmethod
    def parse_srt(srt_path: Path) -> List[Dict]:
        """
        SRT 자막 파일을 파싱합니다
        
        Args:
            srt_path: SRT 파일 경로
            
        Returns:
            자막 데이터 리스트, 각 요소는 타임스탬프와 텍스트를 포함
        """
        if not srt_path.exists():
            logger.error(f"SRT 파일이 없습니다: {srt_path}")
            return []
        
        if srt_path.stat().st_size == 0:
            logger.warning(f"SRT 파일이 비어 있습니다: {srt_path}")
            return []

        try:
            # Let pysrt detect a byte order mark before falling back to UTF-8, then common legacy encodings.
            try:
                subs = pysrt.open(str(srt_path))
            except UnicodeDecodeError:
                subs = None
                for enc in ("gb18030", "cp1252", "latin-1"):
                    try:
                        subs = pysrt.open(str(srt_path), encoding=enc)
                        break
                    except UnicodeDecodeError:
                        continue
                if subs is None:
                    raise

            from backend.services.studio.bilingual_srt import split_bilingual_srt_cues

            subtitles = []
            for sub, (primary, secondary) in zip(subs, split_bilingual_srt_cues([sub.text for sub in subs])):
                entry = {
                    'start_time': str(sub.start),
                    'end_time': str(sub.end),
                    'text': primary,
                    'index': sub.index
                }
                if secondary:
                    entry['source_text'] = secondary
                subtitles.append(entry)

            if not subtitles:
                logger.warning(f"SRT 파일은 열었지만 자막 내용을 하나도 파싱하지 못했습니다: {srt_path}")
            
            return subtitles
        except Exception as e:
            logger.warning("pysrt로 SRT 파일 '%s' 파싱에 실패해 빈 리스트를 반환합니다: %s", srt_path, type(e).__name__)
            return []
    
    @staticmethod
    def extract_text_by_time_range(text: str, srt_data: List[Dict], 
                                  start_time: str, end_time: str) -> str:
        """
        시간 범위에 따라 텍스트에서 해당 내용을 추출합니다
        
        Args:
            text: 전체 텍스트
            srt_data: SRT 자막 데이터
            start_time: 시작 시간 (형식: "00:01:25")
            end_time: 종료 시간 (형식: "00:02:53")
            
        Returns:
            해당 시간 범위의 텍스트 내용
        """
        # 시간 범위 안의 자막 찾기
        target_subtitles = []
        
        for sub in srt_data:
            sub_start = sub['start_time']
            sub_end = sub['end_time']
            
            # 시간 겹침 확인
            if (sub_start <= end_time and sub_end >= start_time):
                target_subtitles.append(sub)
        
        # 해당 텍스트 추출
        extracted_text = ""
        for sub in target_subtitles:
            extracted_text += sub['text'] + " "
        
        return extracted_text.strip()
    
    @staticmethod
    def time_to_seconds(time_str: str) -> float:
        """
        SRT 시간 문자열(HH:MM:SS,mmm)을 초로 변환합니다
        
        Args:
            time_str: 시간 문자열
            
        Returns:
            초
        """
        time_str = time_str.replace(',', '.')
        parts = time_str.split(':')
        
        if len(parts) == 3:
            h = int(parts[0])
            m = int(parts[1])
            s_parts = parts[2].split('.')
            s = int(s_parts[0])
            ms = int(s_parts[1]) if len(s_parts) > 1 else 0
            return h * 3600 + m * 60 + s + ms / 1000.0
        
        raise ValueError(f"잘못된 시간 형식: {time_str}")
    
    @staticmethod
    def seconds_to_time(seconds: float) -> str:
        """
        초를 시간 문자열로 변환합니다
        
        Args:
            seconds: 초
            
        Returns:
            시간 문자열 (형식: "00:01:25")
        """
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
