"""One-pass clip finding for fast output: the whole transcript in, finished clips out.

The legacy pipeline (outline → timeline → scoring → titles) was built for small context windows:
the transcript was cut into 5000-character chunks and each chunk went through four calls, with
JSON repair and mechanical length fixes in between (a 20 s range stretched to the 90 s minimum).
Today's models read a two-hour transcript at once, so one call returns complete clips — rows
from the question's start to the end of its answer, with title, reason and score.

Rows go to the model as `id|time|text` lines (no SRT timestamps: ~40 % fewer tokens). Long
videos are split into ~60-minute windows with overlap, analysed in parallel; overlapping picks
across windows are deduplicated. Local models (Ollama, LM Studio, a local/LAN compatible server)
usually run with a much smaller context, so they get ~20-minute / 12K-character windows instead
(RC156 Win QA #14b); cloud windows are unchanged. Every clip is validated, snapped by `refine_timeline` and
selected by `select_clips` exactly like the legacy path, and returned in the legacy
`titled_clips` shape so studio and the clip database are unchanged. Raises `ClipFinderError`
when nothing valid comes back, so the caller can fall back to the legacy steps.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any

from backend.core.failure_attribution import ModelResponseInvalid
from backend.core.job_budget import JobDurationExceeded, clip_job_read_timeout, promote_if_budget_spent
from backend.core.llm_retry import backoff_seconds, classify_for_retry
from backend.core.project_cancellation import JobStopped, ProjectDeleted, ServiceRestarted, checkpoint

from .quality import (
    DurationProfile, SHORT_MIN_CLIP_SEC, profile_from_srt, refine_timeline,
    save_profile, save_report, select_clips, to_seconds, to_srt_time,
)

logger = logging.getLogger(__name__)

WINDOW_SEC = 60 * 60
OVERLAP_SEC = 4 * 60
WINDOW_CHARS = 70_000     # keep one request well inside a 128K-token context
DUPLICATE_OVERLAP = 0.5   # picks sharing more than half of the shorter one are the same moment
CJK = re.compile(r'[\u4e00-\u9fff]')


def short_video_profile(profile: DurationProfile) -> DurationProfile:
    """Clip lengths for short-video platforms.

    The legacy long-video tier (90 s minimum, 2–6 min target) was a podcast-clip rule; padding a
    60 s answer to 90 s drags in the next question. Short sources keep their own tighter tier.
    """
    if profile.tier == 'short':
        return profile
    return dataclasses.replace(profile, min_clip_sec=60, target_clip_sec=(90, 180), max_clip_sec=300)


class ClipFinderError(RuntimeError):
    pass


@dataclasses.dataclass(frozen=True)
class WindowSize:
    seconds: float
    overlap: float
    chars: int
    kind: str


CLOUD_WINDOW = WindowSize(WINDOW_SEC, OVERLAP_SEC, WINDOW_CHARS, 'cloud')
# Local servers often default to a 4–8K context (Ollama num_ctx, LM Studio context length) and
# silently drop the start of a longer prompt. ~12K characters is ~8K tokens of transcript, which
# with the instructions and the answer fits a 16K context; the UI asks local users for >= 16384.
# The overlap keeps the cloud ratio (4 min per 60 min).
LOCAL_WINDOW_SEC = 20 * 60
LOCAL_WINDOW = WindowSize(LOCAL_WINDOW_SEC, OVERLAP_SEC * LOCAL_WINDOW_SEC / WINDOW_SEC, 12_000, 'local')
_MIN_LOCAL_CHARS = 800
_OLLAMA_PROBE_TIMEOUT_SEC = 1.5


def _normalize_ollama_model_name(name: str) -> str:
    """Resolve an omitted Ollama tag to `:latest` (ignoring colons in registry host:port)."""
    cleaned = name.strip().lower()
    if not cleaned:
        return ''
    last_segment = cleaned.rsplit('/', 1)[-1]
    return cleaned if ':' in last_segment else f'{cleaned}:latest'


_OLLAMA_COLD_DEFAULT_CTX = 4_096


def _parse_ollama_num_ctx(parameters: object) -> int | None:
    if not isinstance(parameters, str):
        return None
    for line in parameters.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0].lower() == 'num_ctx' and parts[1].isdigit():
            val = int(parts[1])
            if val > 0:
                return val
    return None


def _parse_ollama_model_info_ctx(model_info: object) -> int | None:
    if not isinstance(model_info, dict):
        return None
    for key, val in model_info.items():
        if isinstance(key, str) and key.endswith('.context_length') and isinstance(val, int) and val > 0:
            return val
    return None


def _local_probe_root(base_url: str) -> str | None:
    from urllib.parse import urlsplit
    try:
        parsed = urlsplit(base_url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            return None
        host = parsed.hostname or ''
        port = parsed.port
    except ValueError:
        return None
    if host.lower() == 'localhost':
        port_part = f':{port}' if port else ''
        return f'{parsed.scheme}://127.0.0.1{port_part}'
    return f'{parsed.scheme}://{parsed.netloc}'


def _safe_url_port(base_url: str) -> int | None:
    from urllib.parse import urlsplit
    try:
        return urlsplit(base_url).port
    except ValueError:
        return None


def _lmstudio_context_length(base_url: str, raw_target: str) -> int:
    """Best-effort read of LM Studio's actively loaded context length via /api/v0/models, else safe 4K default."""
    root = _local_probe_root(base_url) if base_url else None
    if root:
        try:
            import httpx
            resp = httpx.get(f'{root}/api/v0/models', timeout=_OLLAMA_PROBE_TIMEOUT_SEC, trust_env=False)
            if resp.status_code == 200:
                payload = resp.json() or {}
                models = payload.get('data') if isinstance(payload, dict) else None
                if isinstance(models, list):
                    target = raw_target.strip().lower()
                    matched = None
                    for item in models:
                        if not isinstance(item, dict):
                            continue
                        mid = str(item.get('id') or '').strip().lower()
                        if target and mid == target:
                            matched = item
                            break
                        if not target and item.get('state') == 'loaded':
                            matched = item
                            break
                    if matched is not None and matched.get('state') == 'loaded':
                        for key in ('loaded_context_length', 'context_length'):
                            val = matched.get(key)
                            if isinstance(val, int) and val > 0:
                                return val
        except Exception:  # noqa: BLE001 - best-effort local probe
            pass
    return _OLLAMA_COLD_DEFAULT_CTX


def _ollama_context_length(settings: dict[str, Any]) -> int | None:
    """Best-effort read of local Ollama / LM Studio context_length.

    Returns ``_OLLAMA_COLD_DEFAULT_CTX`` (4096) when an Ollama or LM Studio server's
    active context cannot be verified, preventing 12K-char prompts from overflowing a 4K window.
    """
    import os

    preset = str(settings.get('llm_provider_preset') or settings.get('connection_provider') or '').strip().lower()
    base_url = str(settings.get('openai_base_url') or settings.get('base_url') or '').strip()
    raw_target = str(settings.get('model_name') or settings.get('model') or '').strip()
    port = _safe_url_port(base_url) if base_url else None
    is_ollama = preset == 'ollama' or (preset != 'lmstudio' and port == 11434)
    is_lmstudio = preset == 'lmstudio' or (not is_ollama and port == 1234)
    if is_lmstudio:
        return _lmstudio_context_length(base_url, raw_target)
    if not is_ollama:
        return None
    target_model = _normalize_ollama_model_name(raw_target)
    raw_env = os.environ.get('OLLAMA_CONTEXT_LENGTH', '').strip()
    env_ctx = int(raw_env) if raw_env.isdigit() and int(raw_env) > 0 else None
    root = _local_probe_root(base_url) if base_url else None
    if root:
        try:
            import httpx
            resp = httpx.get(f'{root}/api/ps', timeout=_OLLAMA_PROBE_TIMEOUT_SEC, trust_env=False)
            if resp.status_code == 200:
                models = (resp.json() or {}).get('models') or []
                matched = None
                if isinstance(models, list):
                    if target_model:
                        for item in models:
                            if not isinstance(item, dict):
                                continue
                            name = _normalize_ollama_model_name(str(item.get('name') or item.get('model') or ''))
                            if name == target_model:
                                matched = item
                                break
                    elif len(models) == 1 and isinstance(models[0], dict):
                        matched = models[0]
                if matched is not None:
                    ctx = matched.get('context_length')
                    if isinstance(ctx, int) and ctx > 0:
                        return ctx
                # Model is not currently loaded (cold); query /api/show for Modelfile num_ctx
                # or cap at Ollama's cold runtime default when OLLAMA_CONTEXT_LENGTH is unset.
                if raw_target:
                    show = httpx.post(
                        f'{root}/api/show',
                        json={'model': raw_target},
                        timeout=_OLLAMA_PROBE_TIMEOUT_SEC,
                        trust_env=False,
                    )
                    if show.status_code == 200:
                        payload = show.json() or {}
                        param_ctx = _parse_ollama_num_ctx(payload.get('parameters'))
                        if param_ctx is not None:
                            return param_ctx
                        if env_ctx is not None:
                            return env_ctx
                        arch_ctx = _parse_ollama_model_info_ctx(payload.get('model_info'))
                        return min(arch_ctx, _OLLAMA_COLD_DEFAULT_CTX) if arch_ctx else _OLLAMA_COLD_DEFAULT_CTX
        except Exception:  # noqa: BLE001 - best-effort local probe
            pass
    return env_ctx if env_ctx is not None else _OLLAMA_COLD_DEFAULT_CTX


def _local_window_for_settings(settings: dict[str, Any]) -> WindowSize:
    """Shrink LOCAL_WINDOW.chars when Ollama reports a smaller active context_length (e.g. 4096)."""
    ctx = _ollama_context_length(settings)
    if ctx is None or ctx >= 16_384:
        return LOCAL_WINDOW
    # Reserve ~1,500 tokens for instructions + JSON reply, and ~1.6 chars/token for CJK+EN subtitles.
    safe_chars = max(_MIN_LOCAL_CHARS, min(LOCAL_WINDOW.chars, int((ctx - 1_500) * 1.6)))
    if safe_chars >= LOCAL_WINDOW.chars:
        return LOCAL_WINDOW
    scale = safe_chars / LOCAL_WINDOW.chars
    scaled_seconds = max(60.0, round(LOCAL_WINDOW.seconds * scale, 1))
    scaled_overlap = max(3.0, round(LOCAL_WINDOW.overlap * scale, 1))
    return WindowSize(scaled_seconds, scaled_overlap, safe_chars, 'local')


def window_size() -> WindowSize:
    """LOCAL_WINDOW while a local model is the analysis model, CLOUD_WINDOW otherwise (or when unsure)."""
    try:
        from backend.core.llm_manager import get_llm_manager
        from backend.core.local_presets import is_local_model
        manager = get_llm_manager()
        manager.get_current_provider_info()  # picks up a model switched in settings since the last call
        if is_local_model(manager.settings):
            return _local_window_for_settings(manager.settings)
        return CLOUD_WINDOW
    except Exception as error:  # noqa: BLE001 - unknown provider: keep the established cloud windows
        logger.debug('Clip finder window size falls back to cloud: %s', error)
        return CLOUD_WINDOW


PROMPT = (
    '당신은 숏폼 영상 편집장입니다. 인터뷰/팟캐스트/강연의 전체 자막에서 단독 숏폼 영상으로 올릴 만한 구간을 모두 골라 주세요.\n'
    'rows의 각 행은 「행 번호|시작 시간|텍스트」 형식이며 시간순으로 정렬되어 있습니다(자막이 문장 중간에서 끊기는 경우가 많습니다).\n'
    '선정 기준: 정보 가치(독창적인 통찰, 알찬 정보), 감정적 공감(뚜렷한 관점, 강한 감정 유발), 확산 가능성(명언, 토론거리), 구조의 완결성.\n'
    '컷 지점 규칙(가장 중요): 각 구간은 완결된 문답 또는 완결된 하나의 관점이어야 합니다. 질문이나 관점의 첫 문장에서 시작해 현재 답변이나 관점이 실제로 마무리되는 행에서 끝나야 합니다. '
    'end(end 행 포함)는 현재 답변/관점의 마지막 마무리 문장이어야 하며, 진행자의 다음 질문(물음표가 없어도 마찬가지입니다. 예: 「그게 몇 년도였죠…」「Do you expect…」), '
    '새 주제의 첫 문장(예: 「그리고 또 하나는…」「Another version of this…」), 끝나지 않은 반쪽 문장을 end에 포함하는 것을 엄격히 금지합니다.\n'
    '길이: 구간마다 {min_sec}–{max_sec}초, 가능하면 {target_lo}–{target_hi}초(구간은 실제로 end 행의 종료 시각에 끝나므로 다음 행을 end로 고르지 마세요). '
    '답변이 끝나면 바로 마무리하고, 길이를 채우려고 다음 질문이나 다음 대목의 시작을 끌어들이지 마세요. 너무 길면 자연스럽게 마무리되는 문장에서 나누세요.\n'
    '{long_rule}'
    '개수: 이 자막에서 {count_lo}–{count_hi}개를 고르되, 억지로 채우기보다 적게 고르는 편이 낫습니다. 구간끼리 겹치지 않게 하세요.\n'
    '각 구간마다 다음을 제공하세요: start / end(시작·끝 행 번호, end 행 포함, end가 마지막으로 남기는 행), title(원문이 어떤 언어이든 한국어로 쓰는 인기 영상형 제목, 20자 이내, 원문에 충실하고 과장하거나 지어내지 않음), '
    'reason(한국어 추천 이유, 15–30자, 가장 핵심적인 포인트를 짚을 것), score(0.0–1.0, 종합 흥행 잠재력, 0.7 이상이어야 올릴 만함).\n'
    'JSON만 반환하세요: {{"clips":[{{"start":0,"end":0,"title":"...","reason":"...","score":0.0}}]}}'
)


MINIMAL_PROMPT = (
    '자막 행(행 번호|시간|텍스트)에서 {count_lo}-{count_hi}개 구간({min_sec}-{max_sec}초)을 고르세요.\n'
    '{long_rule}'
    '엄격한 JSON만 출력하고 다른 글은 쓰지 마세요: {{"clips":[{{"start":0,"end":10,"title":"한국어 제목","reason":"핵심 포인트","score":0.8}}]}}'
)


def _clock(sec: float) -> str:
    sec = int(sec)
    return f'{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}' if sec >= 3600 else f'{sec // 60}:{sec % 60:02d}'


def windows(rows: list[dict[str, Any]], size: WindowSize = CLOUD_WINDOW) -> list[tuple[int, int]]:
    """[first, last] row index ranges: ~size.seconds each, size.overlap shared, under size.chars."""
    if not rows:
        return []
    out, first = [], 0
    while first < len(rows):
        start, chars, last = rows[first]['start'], 0, first
        while last + 1 < len(rows) and rows[last + 1]['end'] - start <= size.seconds and chars + len(rows[last + 1]['text']) <= size.chars:
            last += 1
            chars += len(rows[last]['text'])
        out.append((first, last))
        if last + 1 >= len(rows):
            break
        back = last
        while back > first and rows[last]['end'] - rows[back]['start'] < size.overlap:
            back -= 1
        first = max(back, first + 1)
    return out


def _parse_row_index(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r'-?\d+(?:\.0+)?', text):
            return int(float(text))
    return None


def _window_is_cjk(rows: list[dict[str, Any]], first: int, last: int) -> bool:
    span = max(1, last - first + 1)
    cjk_rows = sum(1 for i in range(first, last + 1) if CJK.search(str(rows[i].get('text') or '')))
    return cjk_rows * 4 >= span


def _parse(raw: Any, first: int, last: int, rows, profile: DurationProfile) -> list[dict[str, Any]]:
    if isinstance(raw, str):
        from backend.pipeline.json_salvage import salvage_json_payload
        raw = salvage_json_payload(raw)
    items = (raw or {}).get('clips') if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError('response has no clips list')
    min_allowed = min(profile.min_clip_sec * 0.5, 20.0) if profile.min_clip_sec >= 20 else profile.min_clip_sec * 0.5
    clips = []
    soft_clips = []
    for item in items:
        if not isinstance(item, dict):
            continue
        start = _parse_row_index(item.get('start') if 'start' in item else (item.get('start_row') if 'start_row' in item else item.get('start_line')))
        end = _parse_row_index(item.get('end') if 'end' in item else (item.get('end_row') if 'end_row' in item else item.get('end_line')))
        title = re.sub(r'[*_`#]+', '', str(item.get('title') or '')).strip()
        if start is None or end is None or not title:
            continue
        if first - 2 <= start < first:
            start = first
        if last < end <= last + 2:
            end = last
        if not first <= start <= end <= last:
            continue
        length = rows[end]['end'] - rows[start]['start']
        try:
            score = max(0.0, min(1.0, float(item.get('score'))))
        except (TypeError, ValueError):
            score = 0.5
        row_clip = {'start_row': start, 'end_row': end, 'title': title[:60],
                    'reason': str(item.get('reason') or '').strip()[:120], 'score': score}
        if length < min_allowed or length > profile.max_clip_sec * 1.5:
            # Keep soft candidates (>= 5s) so valid LLM output is never discarded to empty.
            if length >= 5.0:
                soft_clips.append(row_clip)
            continue
        clips.append(row_clip)
    if not clips and soft_clips:
        clips = sorted(soft_clips, key=lambda c: c['score'], reverse=True)[:5]
    if items and not clips:
        raise ValueError('no valid clips in response')
    if clips and _window_is_cjk(rows, first, last) and sum(bool(CJK.search(c['title'])) for c in clips) < len(clips) / 2:
        raise ValueError('title과 reason은 중국어로 써야 합니다')
    return clips


def _dedupe(clips: list[dict[str, Any]], rows) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for clip in sorted(clips, key=lambda c: c['score'], reverse=True):
        s, e = rows[clip['start_row']]['start'], rows[clip['end_row']]['end']
        duplicate = False
        for other in kept:
            os_, oe = rows[other['start_row']]['start'], rows[other['end_row']]['end']
            shared = min(e, oe) - max(s, os_)
            if shared > DUPLICATE_OVERLAP * min(e - s, oe - os_):
                duplicate = True
                break
        if not duplicate:
            kept.append(clip)
    return sorted(kept, key=lambda c: c['start_row'])


def _window_count(profile: DurationProfile, share: float) -> tuple[int, int]:
    lo, hi = profile.topics_hint
    return max(1, round(lo * share)), max(2, round(hi * share))


def _platform_rule(platform_min_sec: float | None, platform_min_label: str) -> str:
    """One sentence naming a long-form platform's hard minimum. Empty when no long platform was requested."""
    if not platform_min_sec:
        return ''
    label = platform_min_label or '장편 영상 플랫폼'
    return (
        f'플랫폼 길이: {label}에서는 최소 한 개 구간이 {int(platform_min_sec)}초 이상이어야 하며, 구간 전체가 원본 길이 안에 들어와야 합니다. '
        '나머지 구간은 위의 숏폼 길이 기준으로 고르고, 모든 구간을 이 길이까지 늘리지 마세요.\n'
    )


def _wait_before_retry(seconds: float, stopped: threading.Event) -> None:
    """Observe user cancellation and the job cap even during a long Retry-After."""
    deadline = time.monotonic() + seconds
    while True:
        checkpoint()
        remaining = deadline - time.monotonic()
        if remaining <= 0 or stopped.wait(min(0.2, remaining)):
            return


def find_clips(srt_entries: list[dict[str, Any]], call, *, threshold: float, metadata_dir: Path | None = None,
               window: WindowSize | None = None, platform_min_sec: float | None = None,
               platform_min_label: str = '') -> list[dict[str, Any]]:
    """Titled clips (legacy `step4_titles.json` shape) from one pass over the transcript.

    `window` defaults to `window_size()` (smaller windows for local models)."""
    from .concurrency import map_chunks
    from . import shard_cache
    call, cache_route = shard_cache.pin_call_route(call)
    rows = [{'start': to_seconds(e['start_time']), 'end': to_seconds(e['end_time']), 'text': str(e.get('text') or '').strip()}
            for e in srt_entries if str(e.get('text') or '').strip()]
    if not rows:
        raise ClipFinderError('자막이 비어 있음')
    from backend.core.job_budget import adapt_clip_job_for_duration, touch_clip_job_progress
    profile = short_video_profile(profile_from_srt(srt_entries))
    total = max(rows[-1]['end'] - rows[0]['start'], 1.0)
    adapt_clip_job_for_duration(total)
    window = window or window_size()
    is_local_win = getattr(window, 'kind', 'cloud') == 'local'
    spans = windows(rows, window)
    max_local_windows = 12
    if is_local_win and len(spans) > max_local_windows:
        step = (len(spans) - 1) / float(max_local_windows - 1)
        sampled_indices = sorted({int(round(i * step)) for i in range(max_local_windows)})
        spans = [spans[idx] for idx in sampled_indices]
    span_index = {span: index for index, span in enumerate(spans)}
    stopped = threading.Event()
    failures: list[Exception] = []
    failure_lock = threading.Lock()
    local_retry_count = 0
    max_local_total_retries = 6

    multi_window = len(spans) > 1
    max_format_attempts = 1 if is_local_win else 2
    max_transport_retries = 1 if is_local_win else 3
    max_split_depth = 1 if is_local_win else 2
    max_context_split_depth = 2 if is_local_win else 4

    def _consume_local_retry_budget() -> bool:
        nonlocal local_retry_count
        if not is_local_win:
            return True
        with failure_lock:
            if local_retry_count >= max_local_total_retries:
                return False
            local_retry_count += 1
            return True
    _TRUNCATED_REASONS = frozenset({'length', 'max_tokens', 'max_output_tokens'})
    _CONTEXT_TOKENS = (
        'context length', 'maximum context', 'context_length_exceeded',
        'prompt is too long', 'request entity too large', 'request too large', 'payload too large',
        'token limit', 'too many tokens', 'exceeds the maximum', 'input is too long',
    )
    _MODERATION_TOKENS = (
        'data_inspection_failed', 'inappropriate content', 'content_filter',
        'content_policy', 'safety', 'recitation', 'blockreason', 'prohibited_content',
    )

    def _error_blob(error: BaseException) -> str:
        from backend.core.upstream_errors import http_error_parts
        _st, body = http_error_parts(error)
        return f'{error} {body}'.lower()

    def _is_context_too_long(error: BaseException, status: int | None) -> bool:
        if status == 413:
            return True
        if status in (400, None):
            blob = _error_blob(error)
            return any(tok in blob for tok in _CONTEXT_TOKENS)
        return False

    def _is_content_filtered(error: BaseException, status: int | None) -> bool:
        if status in (400, 200, None):
            blob = _error_blob(error)
            return any(tok in blob for tok in _MODERATION_TOKENS)
        return False

    def _split_and_run(first: int, last: int, depth: int):
        mid = (first + last) // 2
        if mid <= first or mid >= last:
            return None
        logger.info('Clip finder splitting window %s-%s into %s-%s and %s-%s (depth %d)', first, last, first, mid, mid + 1, last, depth + 1)
        left = run_window((first, mid), depth + 1)
        right = run_window((mid + 1, last), depth + 1)
        combined = [*(left or ()), *(right or ())]
        return combined or None

    def run_window(span, depth: int = 0):
        first, last = span
        share = min(1.0, (rows[last]['end'] - rows[first]['start']) / total)
        count_lo, count_hi = _window_count(profile, share)
        prompt = PROMPT.format(min_sec=profile.min_clip_sec, max_sec=profile.max_clip_sec, target_lo=profile.target_clip_sec[0],
                               target_hi=profile.target_clip_sec[1], count_lo=count_lo, count_hi=count_hi,
                               long_rule=_platform_rule(platform_min_sec, platform_min_label))
        minimal_prompt = MINIMAL_PROMPT.format(
            min_sec=profile.min_clip_sec,
            max_sec=profile.max_clip_sec,
            count_lo=count_lo,
            count_hi=count_hi,
            long_rule=_platform_rule(platform_min_sec, platform_min_label),
        )
        active_prompt = minimal_prompt if is_local_win else prompt
        payload = {'rows': '\n'.join(f"{i}|{_clock(rows[i]['start'])}|{rows[i]['text']}" for i in range(first, last + 1))}
        cache_generation = shard_cache.generation(metadata_dir) if metadata_dir is not None else None
        logical_key = shard_cache.make_key(
            engine='legacy_clip',
            engine_version=1,
            source=rows,
            prompt=active_prompt,
            payload=payload,
            window={
                'index': span_index.get(span, -1),
                'first_row': first,
                'last_row': last,
                'content_hash': shard_cache.digest(rows[first:last + 1]),
            },
            route=cache_route,
            generation=cache_generation,
        )

        def cached_validate(value):
            if not isinstance(value, list):
                raise ValueError('cached clip result is not a list')
            return _parse(
                json.dumps(value, ensure_ascii=False),
                first,
                last,
                rows,
                profile,
            )

        if metadata_dir is not None:
            cached_window = shard_cache.load(
                metadata_dir,
                logical_key,
                validate=cached_validate,
            )
            if cached_window is not None:
                touch_clip_job_progress()
                return cached_window
        format_attempts = 0
        transport_retries = 0
        while True:
            if stopped.is_set():
                raise failures[0]
            checkpoint()
            try:
                from backend.core import llm_usage
                from backend.core.llm_degrade import fail_fast_on_timeout
                llm_usage.set_last_finish_reason(None)
                with fail_fast_on_timeout(depth < max_split_depth and last - first >= 4):
                    raw = call(active_prompt, payload)
                try:
                    parsed_window = _parse(raw, first, last, rows, profile)
                    if metadata_dir is not None:
                        shard_cache.store(
                            metadata_dir,
                            logical_key,
                            parsed_window,
                            validate=cached_validate,
                        )
                    touch_clip_job_progress()
                    return parsed_window
                except ValueError as error:
                    raise ModelResponseInvalid(str(error)) from error
            except ModelResponseInvalid:
                from backend.core import llm_usage
                if (
                    llm_usage.last_finish_reason() in _TRUNCATED_REASONS
                    and depth < max_split_depth
                    and last - first >= 4
                    and _consume_local_retry_budget()
                ):
                    return _split_and_run(first, last, depth)
                format_attempts += 1
                logger.warning('Clip finder window %s-%s has invalid output (attempt %d)', first, last, format_attempts)
                if format_attempts >= max_format_attempts or not _consume_local_retry_budget():
                    return None
                # Retry with ultra-compact prompt so smaller local/relay models reliably emit valid JSON.
                active_prompt = minimal_prompt
                payload = {**payload, 'previous_error': '지난번 반환이 기준에 맞지 않았습니다. 형식, 행 번호, 한국어 제목 요건을 엄격히 지켜 다시 반환하세요.'}
            except (JobDurationExceeded, JobStopped, ProjectDeleted, ServiceRestarted):
                raise
            except Exception as error:
                # HTTP/transport failures never become format repairs or legacy fallback.
                # Keep the same error object so redacted request attribution survives.
                promote_if_budget_spent(error)
                info, status, retry_after = classify_for_retry(error)
                if _is_context_too_long(error, status):
                    if depth < max_context_split_depth and last - first >= 4 and _consume_local_retry_budget():
                        return _split_and_run(first, last, depth)
                    if multi_window or depth > 0 or is_local_win:
                        logger.warning('Clip finder window %s-%s exceeded context length after split budget exhausted; dropping window only', first, last)
                        with failure_lock:
                            transient_failures.append(error)
                        return None
                    raise
                if info.error_type.value == 'timeout' and depth < max_split_depth and last - first >= 4 and _consume_local_retry_budget():
                    logger.warning('Clip finder window %s-%s timed out; splitting into smaller halves', first, last)
                    return _split_and_run(first, last, depth)
                if _is_content_filtered(error, status) and (multi_window or depth > 0):
                    logger.warning('Clip finder window %s-%s blocked by content moderation; skipping window', first, last)
                    return None
                if not info.retryable:
                    raise
                if transport_retries >= max_transport_retries or not _consume_local_retry_budget():
                    if multi_window or depth > 0 or is_local_win:
                        logger.warning('Clip finder window %s-%s exhausted transient retries; dropping window only', first, last)
                        with failure_lock:
                            transient_failures.append(error)
                        return None
                    raise
                delay = backoff_seconds(retry_after, transport_retries)
                transport_retries += 1
                _wait_before_retry(clip_job_read_timeout(delay), stopped)

    transient_failures: list[Exception] = []

    def one(span):
        try:
            return run_window(span)
        except Exception as error:
            with failure_lock:
                if not failures:
                    failures.append(error)
                stopped.set()
            raise

    results = map_chunks(one, spans, stop_on_error=True)
    if all(r is None for r in results):
        if transient_failures:
            raise transient_failures[0]
        raise ClipFinderError('모델이 쓸 수 있는 구간을 돌려주지 않음')
    picked = _dedupe([clip for result in results if result for clip in result], rows)
    items = []
    for n, clip in enumerate(picked, 1):
        start, end = rows[clip['start_row']]['start'], rows[clip['end_row']]['end']
        items.append({'id': str(n), 'start_time': to_srt_time(start), 'end_time': to_srt_time(end),
                      'outline': clip['title'], 'content': [clip['reason']] if clip['reason'] else [],
                      'chunk_index': 0, 'final_score': clip['score'], 'recommend_reason': clip['reason'],
                      'generated_title': clip['title'], 'score_source': 'llm'})
    refined, report = refine_timeline(items, srt_entries, profile)
    if not refined and items and profile.min_clip_sec > SHORT_MIN_CLIP_SEC:
        relaxed = dataclasses.replace(profile, min_clip_sec=SHORT_MIN_CLIP_SEC)
        refined, report = refine_timeline(items, srt_entries, relaxed)
        if refined:
            report['relaxed_min_clip_sec'] = SHORT_MIN_CLIP_SEC
            logger.info('Clip finder relaxed min_clip_sec from %ss to %ss to preserve %d clips',
                        profile.min_clip_sec, SHORT_MIN_CLIP_SEC, len(refined))
    if not refined and items:
        # Soft-threshold Top-K fallback: never discard valid LLM clips when strict timeline refinement empties them.
        top_k = max(1, min(profile.max_clips, 5))
        refined = [
            {**it, 'selected_by': 'soft_threshold_fallback'}
            for it in sorted(items, key=lambda c: float(c.get('final_score') or 0.0), reverse=True)[:top_k]
        ]
        report['soft_threshold_fallback_used'] = True
        logger.warning(
            'Clip finder soft-threshold fallback preserved %d/%d valid LLM clips after strict refinement emptied results',
            len(refined),
            len(items),
        )
    chosen, selection = select_clips(refined, threshold, profile)
    if metadata_dir is not None:
        metadata_dir = Path(metadata_dir)
        save_profile(profile, metadata_dir)
        save_report({'clip_finder': {'windows': len(spans), 'window': window.kind, 'failed_windows': sum(r is None for r in results),
                                     'picked': len(picked), 'refine': report, 'selection': selection}}, metadata_dir)
        for name, data in (('step3_all_scored.json', refined), ('step4_titles.json', chosen)):
            (metadata_dir / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    if not chosen:
        raise ClipFinderError('점수 필터를 통과한 구간이 없음')
    logger.info('Clip finder: %d %s windows, %d picked, %d kept', len(spans), window.kind, len(picked), len(chosen))
    return chosen


CLIP_ENGINE_ENV = 'AUTOCLIP_CLIP_ENGINE'
_V1_ENGINE_ALIASES = frozenset({'v1', '1', 'legacy'})
_NON_TRANSPORT_V2_FALLBACK_ERRORS = (
    ClipFinderError,
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    AttributeError,
    ImportError,
)


def resolve_clip_engine() -> str:
    """Resolve the active clip selection engine from ``AUTOCLIP_CLIP_ENGINE`` (default ``'v2'``)."""
    import os

    raw = os.environ.get(CLIP_ENGINE_ENV, 'v2').strip().lower()
    if raw in _V1_ENGINE_ALIASES:
        return 'v1'
    return 'v2'


def find_editorial_clips(
    srt_entries: list[dict[str, Any]],
    call,
    *,
    threshold: float = 0.7,
    video_path: str | Path | None = None,
    metadata_dir: Path | None = None,
    window: WindowSize | None = None,
    platform_min_sec: float | None = None,
    platform_min_label: str = '',
) -> list[dict[str, Any]]:
    """Thin compatibility shim forwarding to Editorial Clip Engine v2."""
    from .editorial_v2.engine import find_editorial_clips as _find_v2

    return _find_v2(
        srt_entries,
        call,
        threshold=threshold,
        video_path=video_path,
        metadata_dir=metadata_dir,
        window=window or window_size(),
        platform_min_sec=platform_min_sec,
        platform_min_label=platform_min_label,
    )


def find_clips_with_fallback(
    srt_entries: list[dict[str, Any]],
    call,
    *,
    threshold: float = 0.7,
    video_path: str | Path | None = None,
    metadata_dir: Path | None = None,
    window: WindowSize | None = None,
    platform_min_sec: float | None = None,
    platform_min_label: str = '',
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run Editorial Clip Engine v2 (default) or v1 (via ``AUTOCLIP_CLIP_ENGINE=v1``) with safe v2->v1 fallback.

    Only non-transport parse / alignment / empty-result failures trigger automatic v1 fallback;
    request/transport/auth/quota/budget/cancellation exceptions always propagate with their original cause.
    Returns ``(clips, {'clip_engine': 'v2' | 'v1', 'fallback_to_v1': bool})``.
    """
    selected = resolve_clip_engine()
    if selected == 'v1':
        clips = find_clips(
            srt_entries,
            call,
            threshold=threshold,
            metadata_dir=metadata_dir,
            window=window,
            platform_min_sec=platform_min_sec,
            platform_min_label=platform_min_label,
        )
        return clips, {'clip_engine': 'v1', 'fallback_to_v1': False}

    try:
        clips = find_editorial_clips(
            srt_entries,
            call,
            threshold=threshold,
            video_path=video_path,
            metadata_dir=metadata_dir,
            window=window,
            platform_min_sec=platform_min_sec,
            platform_min_label=platform_min_label,
        )
        if clips:
            return clips, {'clip_engine': 'v2', 'fallback_to_v1': False}
        logger.warning('Editorial Clip Engine v2 returned empty clips; falling back to v1')
    except _NON_TRANSPORT_V2_FALLBACK_ERRORS as error:
        logger.warning('Editorial Clip Engine v2 failed (%s: %s); falling back to v1', type(error).__name__, error)

    clips = find_clips(
        srt_entries,
        call,
        threshold=threshold,
        metadata_dir=metadata_dir,
        window=window,
        platform_min_sec=platform_min_sec,
        platform_min_label=platform_min_label,
    )
    return clips, {'clip_engine': 'v1', 'fallback_to_v1': True}
