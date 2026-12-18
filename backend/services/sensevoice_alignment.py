"""SenseVoice CTC alignment, in milliseconds; never invent subtitle timing.

Adapted from LauraGPT's MIT-licensed timestamp fix for 123mlly/autoclip PR #1.
We require complete CTC alignment instead of its coarse/proportional fallbacks.
"""
import math
import re


def clean(text):
    return re.sub(r"<\|[^|]*\|>", "", text).replace("▁", " ").strip()


def aligned_cues(result, duration_ms, max_chars=42, max_duration_ms=8000):
    """Preserve all source text and real word times, across VAD segments."""
    if not isinstance(result, list) or not result or duration_ms <= 0:
        raise ValueError('SenseVoice가 사용할 수 있는 단어 단위 타임스탬프를 반환하지 않았습니다')
    cues, current = [], []
    previous_end = 0

    def flush():
        if current:
            cues.append({'start': current[0]['start'], 'end': current[-1]['end'],
                         'text': ''.join(w['text'] for w in current).strip(),
                         'words': list(current)})
            current.clear()

    for item in result:
        if not isinstance(item, dict) or not isinstance(item.get('text'), str):
            raise ValueError('SenseVoice가 올바르지 않은 전사 결과를 반환했습니다')
        source = clean(item['text'])
        if not source:
            continue
        words, times = item.get('words'), item.get('timestamp')
        if not isinstance(words, list) or not isinstance(times, list) or not words or len(words) != len(times):
            raise ValueError('SenseVoice의 단어와 타임스탬프가 완전히 짝지어지지 않았습니다. 모델을 다시 준비하거나 Whisper를 사용해 주세요')
        cursor, aligned = 0, []
        for word, time in zip(words, times):
            if not isinstance(word, str) or not clean(word) or not isinstance(time, (list, tuple)) or len(time) != 2:
                raise ValueError('SenseVoice가 올바르지 않은 단어 단위 타임스탬프를 반환했습니다')
            if not all(isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t) for t in time):
                raise ValueError('SenseVoice가 올바르지 않은 단어 단위 타임스탬프를 반환했습니다')
            start, end = (int(t) for t in time)  # FunASR lists are always milliseconds.
            # CTC has a 60ms frame step; only tolerate final-frame rounding.
            if not 0 <= previous_end <= start < end <= duration_ms + 60:
                raise ValueError('SenseVoice 타임스탬프가 거꾸로 가거나, 겹치거나, 오디오 범위를 벗어났습니다')
            end = min(end, duration_ms)
            if end <= start:
                raise ValueError('SenseVoice 타임스탬프가 오디오 범위를 벗어났습니다')
            token = clean(word)
            position = source.find(token, cursor)
            if position < 0 or any(c.isalnum() for c in source[cursor:position]):
                raise ValueError('SenseVoice 원문과 단어 단위 타임스탬프를 완전히 정렬할 수 없습니다')
            stop = position + len(token)
            aligned.append({'text': source[cursor:stop], 'start': start / 1000, 'end': end / 1000})
            cursor, previous_end = stop, end
        if any(c.isalnum() for c in source[cursor:]):
            raise ValueError('SenseVoice 원문과 단어 단위 타임스탬프를 완전히 정렬할 수 없습니다')
        aligned[-1]['text'] += source[cursor:]
        for word in aligned:
            if current and (len(''.join(w['text'] for w in current) + word['text']) > max_chars
                            or (word['end'] - current[0]['start']) * 1000 > max_duration_ms
                            or word['start'] - current[-1]['end'] > 1.2):
                flush()
            if len(word['text'].strip()) > max_chars or (word['end'] - word['start']) * 1000 > max_duration_ms:
                raise ValueError('SenseVoice 단어 타임스탬프가 비정상이어서 읽을 수 있는 자막을 만들 수 없습니다')
            current.append(word)
            if re.search(r'[。！？；!?.;]$', word['text'].strip()):
                flush()
        flush()
    if not cues:
        raise ValueError('SenseVoice가 사용할 수 있는 음성을 인식하지 못했습니다')
    return cues
