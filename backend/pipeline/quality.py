"""
클립 품질 엔지니어링: 「프로그램이 계산할 수 있는 일」을 LLM에게서 되찾아 옵니다.

- DurationProfile: 영상 전체 길이에 따라 클립 파라미터 세트를 고르고, 프롬프트 끝에 덧붙일 「이번 작업 파라미터」를 만듭니다.
    60분 팟캐스트 기준으로 프롬프트에 박혀 있던 「최소 90초 / 목표 3–6분」을 덮어씁니다(#59: 5분 영상이 2분짜리 3개로 잘리던 문제).
- refine_timeline: LLM이 준 시간 구간을 자막 cue 경계에 맞추고, 길이 상·하한을 적용하고, 중복을 병합합니다.
    회귀 세트와 프런트엔드가 쓸 quality_report를 출력합니다.
- select_clips: 점수 선별의 최후 보루 — 임계값 이상은 모두 남기고, min_keep에 모자라면 점수순으로 채우고, max_clips를 넘으면 자릅니다(#11: 클립 0개 문제).
- align_scores: 점수 결과 개수가 입력과 다르면 outline 기준으로 맞추고, 더 이상 통째로 버리지 않습니다.

모두 순수 함수입니다(save_*의 디스크 저장 제외). 단위 테스트와 eval에 편리합니다.
설계안은 docs/QUALITY_AND_PUBLISH_PLAN.md를 참고하세요.
"""
from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

PROFILE_FILE = "duration_profile.json"
REPORT_FILE = "quality_report.json"


# ---------------------------------------------------------------- time helpers ---
def to_seconds(t: str) -> float:
    """'HH:MM:SS,mmm' / 'HH:MM:SS.mmm' / 'MM:SS' → 초. 형식이 잘못되면 ValueError를 던집니다."""
    s = str(t).strip().replace(",", ".")
    parts = s.split(":")
    if len(parts) == 3:
        h, m, sec = parts
    elif len(parts) == 2:
        h, (m, sec) = "0", parts
    else:
        raise ValueError(f"잘못된 시간: {t}")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def to_srt_time(sec: float) -> str:
    # 먼저 전체를 밀리초로 반올림한 뒤 나눕니다. 59.9999…가 00:00:60,000이 아니라 00:01:00,000으로 올림되도록
    total_ms = int(round(max(0.0, float(sec)) * 1000))
    h, rest = divmod(total_ms, 3600_000)
    m, rest = divmod(rest, 60_000)
    s, ms = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# ---------------------------------------------------------------- duration profile ---
@dataclass(frozen=True)
class DurationProfile:
    tier: str                 # short / medium / long
    total_sec: float
    min_clip_sec: float       # 이 길이보다 짧은 클립은 늘리거나 / 병합하거나 / 버립니다
    target_clip_sec: Tuple[float, float]  # 목표 길이 구간, 프롬프트에 기록됩니다
    max_clip_sec: float       # 넘으면 cue 기준으로 자릅니다
    topics_hint: Tuple[int, int]          # 권장 주제 수(영상 전체)
    min_keep: int             # 점수 선별 후 최소 몇 개를 남길지(후보가 있을 때)
    max_clips: int            # 최대 몇 개를 남길지
    snap_window_sec: float = 3.0   # 가장 가까운 cue에 맞추는 탐색 윈도우
    merge_gap_sec: float = 5.0     # 너무 짧고 인접 구간과의 간격이 이 값보다 작으면 병합
    overlap_merge_ratio: float = 0.5  # 겹침이 짧은 쪽의 이 비율을 넘으면 → 병합

    def prompt_hint(self) -> str:
        """step1 / step2 프롬프트 끝에 덧붙여, 프롬프트에 박혀 있는 길이 규칙을 덮어씁니다."""
        lo, hi = self.target_clip_sec
        n_lo, n_hi = self.topics_hint
        total = f"{int(self.total_sec // 60)}분 {int(self.total_sec % 60)}초"
        return (
            "\n\n---\n\n## 이번 작업 매개변수(위의 모든 길이·개수 규칙보다 우선합니다)\n"
            f"- 영상 총 길이: {total}({self.tier} 유형)\n"
            f"- 영상 전체에서 {n_lo}–{n_hi}개 주제를 추출하는 것을 권장하며, 주제끼리 겹치지 않게 하세요\n"
            f"- 구간별 목표 길이 {_fmt_dur(lo)}–{_fmt_dur(hi)}, 최소 {_fmt_dur(self.min_clip_sec)} 이상, 최대 {_fmt_dur(self.max_clip_sec)} 이하\n"
            "- 위 본문의 「최소 90초」「3–6분」 등 구체적인 숫자는 모두 이 항목을 기준으로 합니다\n"
            "- 시작·종료 시각은 반드시 자막 행의 경계에 맞추고, 자막 행의 타임스탬프를 그대로 인용하며 임의로 계산하지 마세요\n"
        )

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["target_clip_sec"] = list(self.target_clip_sec)
        d["topics_hint"] = list(self.topics_hint)
        return d


def _fmt_dur(sec: float) -> str:
    sec = int(round(sec))
    if sec < 60:
        return f"{sec}초"
    if sec % 60 == 0:
        return f"{sec // 60}분"
    return f"{sec // 60}분 {sec % 60}초"


def format_shorter_than(actual: float, minimum: float) -> str:
    """Render ``actual < minimum`` without rounding both sides to the same number.

    ``.0f`` turned 19.88s < 20s into 「20s < 20s」. Add decimals until the printed
    values still compare strictly, then drop trailing zeros.
    """
    for digits in range(0, 4):
        left = f"{actual:.{digits}f}"
        right = f"{minimum:.{digits}f}"
        if float(left) < float(right):
            return f"{_trim_fixed(left)}s < {_trim_fixed(right)}s"
    return f"{actual:.4f}s < {minimum:.4f}s"


def _trim_fixed(text: str) -> str:
    if "." not in text:
        return text
    return text.rstrip("0").rstrip(".")


# Subtitle/highlight floor for sources under 8 minutes. Container preflight and
# subtitle-span filtering both read this through profile_for.
SHORT_MIN_CLIP_SEC = 10


def profile_for(total_sec: float) -> DurationProfile:
    """총 길이로 구간을 나눕니다. 숫자는 제품적 판단이지 실험 결론이 아닙니다 — 회귀 세트가 생긴 뒤 조정하세요."""
    total_sec = max(0.0, float(total_sec))
    if total_sec < 8 * 60:
        return DurationProfile(
            tier="short", total_sec=total_sec,
            min_clip_sec=SHORT_MIN_CLIP_SEC, target_clip_sec=(30, 90), max_clip_sec=150,
            topics_hint=(3, 6), min_keep=2, max_clips=6,
        )
    if total_sec < 30 * 60:
        return DurationProfile(
            tier="medium", total_sec=total_sec,
            min_clip_sec=45, target_clip_sec=(60, 180), max_clip_sec=300,
            topics_hint=(4, 10), min_keep=3, max_clips=10,
        )
    # 긴 영상: 기존 팟캐스트 기준을 유지하되 상한을 8분으로 조입니다
    hours = total_sec / 3600
    return DurationProfile(
        tier="long", total_sec=total_sec,
        min_clip_sec=90, target_clip_sec=(120, 360), max_clip_sec=480,
        topics_hint=(max(6, int(6 * hours)), max(12, int(14 * hours))), min_keep=3, max_clips=max(12, int(16 * hours)),
    )


def profile_from_srt(srt_entries: Sequence[Dict[str, Any]]) -> DurationProfile:
    total = to_seconds(srt_entries[-1]["end_time"]) if srt_entries else 0.0
    return profile_for(total)


def save_profile(profile: DurationProfile, metadata_dir: Path) -> Path:
    path = Path(metadata_dir) / PROFILE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_profile(metadata_dir: Path) -> Optional[DurationProfile]:
    path = Path(metadata_dir) / PROFILE_FILE
    if not path.exists():
        return None
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        # A resumed extraction skips Step 1, which originally saved this tier's floor.
        if d.get("tier") == "short" and d.get("min_clip_sec") == 20:
            d["min_clip_sec"] = SHORT_MIN_CLIP_SEC
        d["target_clip_sec"] = tuple(d["target_clip_sec"])
        d["topics_hint"] = tuple(d["topics_hint"])
        return DurationProfile(**d)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{PROFILE_FILE} 읽기 실패: {e}")
        return None


def excerpt_between(srt_entries: Sequence[Dict[str, Any]], start: float, end: float, max_chars: int = 600) -> str:
    """시간 범위 안의 전사 원문을 잘라 냅니다. 점수 / 제목 생성용."""
    parts: List[str] = []
    for e in srt_entries:
        try:
            s, t = to_seconds(e["start_time"]), to_seconds(e["end_time"])
        except (KeyError, ValueError):
            continue
        if t >= start and s <= end:
            text = str(e.get("text") or "").strip()
            if text:
                parts.append(text)
    return " ".join(parts)[:max_chars]


def load_srt_chunks(metadata_dir: Path) -> List[Dict[str, Any]]:
    """step1이 저장한 SRT 블록을 완전한 cue 목록으로 다시 이어 붙입니다(블록 번호 순)."""
    chunks_dir = Path(metadata_dir) / "step1_srt_chunks"
    if not chunks_dir.exists():
        return []
    entries: List[Dict[str, Any]] = []
    manifest = chunks_dir / "manifest.json"
    if manifest.exists():
        try:
            names = json.loads(manifest.read_text(encoding="utf-8"))
            if not isinstance(names, list) or any(not isinstance(name, str) or not re.fullmatch(r"chunk_\d+\.json", name) for name in names):
                raise ValueError("invalid chunk manifest")
            files = [chunks_dir / name for name in names]
        except (ValueError, OSError) as error:
            logger.warning("현재 자막 블록 목록 읽기 실패: %s", error)
            return []
    else:
        files = sorted(chunks_dir.glob("chunk_*.json"), key=lambda p: int(p.stem.split("_")[1]) if p.stem.split("_")[1].isdigit() else 0)
    for f in files:
        try:
            entries.extend(json.loads(f.read_text(encoding="utf-8")))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{f} 읽기 실패: {e}")
    return entries


# ---------------------------------------------------------------- refine timeline ---
@dataclass
class _Cue:
    start: float
    end: float
    text: str


def _cues(srt_entries: Sequence[Dict[str, Any]]) -> List[_Cue]:
    out: List[_Cue] = []
    for e in srt_entries:
        try:
            s, t = to_seconds(e["start_time"]), to_seconds(e["end_time"])
        except (KeyError, ValueError):
            continue
        if t < s:
            s, t = t, s
        out.append(_Cue(s, t, str(e.get("text", ""))))
    out.sort(key=lambda c: c.start)
    return out


def _snap_start(sec: float, cues: List[_Cue], window: float) -> Tuple[float, int]:
    """가장 가까운 cue의 start에 맞춥니다. 윈도우 안에 없으면 해당 시각을 포함하는(또는 그 뒤 첫) cue를 씁니다. (시간, cue 인덱스)를 반환합니다."""
    if not cues:
        return sec, -1
    best_i, best_d = -1, float("inf")
    for i, c in enumerate(cues):
        d = abs(c.start - sec)
        if d < best_d:
            best_i, best_d = i, d
        if c.start > sec + window:
            break
    if best_d <= window:
        return cues[best_i].start, best_i
    for i, c in enumerate(cues):
        if c.end >= sec:
            return c.start, i
    return cues[-1].start, len(cues) - 1


def _snap_end(sec: float, cues: List[_Cue], window: float) -> Tuple[float, int]:
    if not cues:
        return sec, -1
    best_i, best_d = -1, float("inf")
    for i, c in enumerate(cues):
        d = abs(c.end - sec)
        if d < best_d:
            best_i, best_d = i, d
        if c.start > sec + window:
            break
    if best_d <= window:
        return cues[best_i].end, best_i
    for i in range(len(cues) - 1, -1, -1):
        if cues[i].start <= sec:
            return cues[i].end, i
    return cues[0].end, 0


def _extend_to_min(start: float, end_i: int, cues: List[_Cue], min_sec: float, limit: float, gap: float) -> Tuple[float, int]:
    """cue를 따라 뒤로 늘려, 길이가 ≥ min_sec가 되거나 limit(다음 구간 시작점 / 영상 끝)에 닿을 때까지 이어 갑니다."""
    i = end_i
    end = cues[i].end if 0 <= i < len(cues) else start
    while end - start < min_sec and i + 1 < len(cues) and cues[i + 1].end <= limit + 1e-6:
        if cues[i + 1].start - end > gap:
            break
        i += 1
        end = cues[i].end
    return end, i


def _extend_start_to_min(end: float, start_i: int, cues: List[_Cue], min_sec: float,
                         floor: float, gap: float) -> Tuple[float, int]:
    """Recover a short tail using adjacent earlier cues without crossing a neighbour."""
    i = start_i
    start = cues[i].start
    while end - start < min_sec and i > 0:
        previous = cues[i - 1]
        if previous.start < floor - 1e-6 or start - previous.end > gap:
            break
        i -= 1
        start = previous.start
    return start, i


_QUALITY_TERMINAL_END_RE = re.compile(r'[.!。！…」』"”]\s*$')
_QUALITY_DANGLING_CUE_RE = re.compile(
    r'(?:\b(?:and|or|but|so|because|to|the|a|an|of|for|with|in|on|at|from|that|which|like|your|our|their)\s*(?:\.{2,}|…|[,;:\-—])?$'
    r'|(?:因为|所以|但是|不过|而且|如果|虽然|或者|以及|并且|把|被|跟|和|与|成为一个|开始写这个剧)\s*[，、…—\-]*$)',
    re.IGNORECASE,
)
_QUALITY_QUESTION_CUE_RE = re.compile(
    r'(?:[?？]\s*$|^(?:>>\s*)?(?:do|does|did|are|is|was|were|can|could|would|will|what|why|how|when|where|who|which)\s+(?:you|we|they|it|do|does|did|is|are)\b|哪一(?:年|个|天)|为什么|怎么(?:看|样|办))',
    re.IGNORECASE,
)


def _trim_to_max(start: float, end_i: int, cues: List[_Cue], max_sec: float) -> Tuple[float, int]:
    i = end_i
    end = cues[i].end if 0 <= i < len(cues) else start
    while end - start > max_sec and i > 0 and cues[i - 1].end > start:
        i -= 1
        end = cues[i].end

    # Within [0.80 * max_sec, max_sec], prefer stepping back from a dangling/question cue to a clean sentence landing
    floor_dur = 0.80 * max_sec
    if 0 <= i < len(cues) and (end - start) >= floor_dur:
        cur_txt = cues[i].text.strip()
        cur_clean_terminal = bool(_QUALITY_TERMINAL_END_RE.search(cur_txt)) and not _QUALITY_DANGLING_CUE_RE.search(cur_txt)
        if not cur_clean_terminal:
            # Pass 1: look for a terminal-punctuated non-dangling, non-question cue >= 0.80 * max_sec
            for j in range(i, -1, -1):
                if cues[j].end - start < floor_dur:
                    break
                cand = cues[j].text.strip()
                if (
                    _QUALITY_TERMINAL_END_RE.search(cand)
                    and not _QUALITY_DANGLING_CUE_RE.search(cand)
                    and not _QUALITY_QUESTION_CUE_RE.search(cand)
                ):
                    return cues[j].end, j
            # Pass 2: if cues[i] itself is syntactically dangling or a trailing question, step back to nearest non-dangling cue
            if _QUALITY_DANGLING_CUE_RE.search(cur_txt) or _QUALITY_QUESTION_CUE_RE.search(cur_txt):
                for j in range(i - 1, -1, -1):
                    if cues[j].end - start < floor_dur:
                        break
                    cand = cues[j].text.strip()
                    if not _QUALITY_DANGLING_CUE_RE.search(cand) and not _QUALITY_QUESTION_CUE_RE.search(cand):
                        return cues[j].end, j
    return end, i


def refine_timeline(items: Sequence[Dict[str, Any]], srt_entries: Sequence[Dict[str, Any]],
                    profile: Optional[DurationProfile] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    step2의 시간 구간을 프로그램으로 보정합니다. (보정된 리스트, 품질 보고서)를 반환합니다.

    각 item에는 start_time / end_time(SRT 형식)이 필요하고, 나머지 필드는 그대로 유지합니다. `duration_sec`,
    `refine` 필드(원래 구간과 수행한 작업)를 추가합니다.
    """
    cues = _cues(srt_entries)
    if profile is None:
        profile = profile_for(cues[-1].end if cues else 0)
    video_end = cues[-1].end if cues else None

    report: Dict[str, Any] = {
        "profile": profile.to_dict(),
        "input": len(items),
        "snap_offsets_sec": [],
        "dropped": [],
        "merged": [],
        "extended": 0,
        "trimmed": 0,
    }

    # 1) 파싱 + 스냅
    parsed: List[Dict[str, Any]] = []
    for raw in items:
        it = dict(raw)
        try:
            s0, e0 = to_seconds(it["start_time"]), to_seconds(it["end_time"])
        except (KeyError, ValueError, TypeError):
            report["dropped"].append({"outline": _title(it), "reason": "시간 형식이 잘못됨"})
            continue
        if e0 <= s0:
            report["dropped"].append({"outline": _title(it), "reason": "끝이 시작보다 이름"})
            continue
        ops: List[str] = []
        if cues:
            s, si = _snap_start(s0, cues, profile.snap_window_sec)
            e, ei = _snap_end(e0, cues, profile.snap_window_sec)
            if ei < si:
                ei = si
                e = cues[ei].end
            report["snap_offsets_sec"].append(round(abs(s - s0), 3))
            report["snap_offsets_sec"].append(round(abs(e - e0), 3))
            if abs(s - s0) > 0.001 or abs(e - e0) > 0.001:
                ops.append("snap")
        else:
            s, e, si, ei = s0, e0, -1, -1
        it.update({"_s": s, "_e": e, "_si": si, "_ei": ei, "_ops": ops, "_orig": (it["start_time"], it["end_time"])})
        parsed.append(it)

    parsed.sort(key=lambda x: (x["_s"], x["_e"]))

    # 2) 중복 제거 / 겹침 병합
    merged: List[Dict[str, Any]] = []
    for it in parsed:
        if merged:
            prev = merged[-1]
            overlap = min(prev["_e"], it["_e"]) - max(prev["_s"], it["_s"])
            shorter = max(1e-6, min(prev["_e"] - prev["_s"], it["_e"] - it["_s"]))
            if overlap > 0 and overlap / shorter >= profile.overlap_merge_ratio:
                _merge_into(prev, it)
                report["merged"].append({"kept": _title(prev), "absorbed": _title(it), "reason": f"겹침 {overlap:.1f}s"})
                continue
            if overlap > 0 and cues:
                # 작은 겹침: 뒤 구간의 시작점을 앞 구간 끝 이후의 첫 cue로 밀어 줍니다
                ni = prev["_ei"] + 1
                if ni < len(cues) and cues[ni].start < it["_e"]:
                    it["_s"], it["_si"] = cues[ni].start, ni
                    it["_ops"].append("shift_start")
                else:
                    _merge_into(prev, it)
                    report["merged"].append({"kept": _title(prev), "absorbed": _title(it), "reason": "겹치고 뒤로 옮길 수 없음"})
                    continue
        merged.append(it)

    # 3) 길이 하한 / 상한 (cue 경계 기준)
    if cues:
        for idx, it in enumerate(merged):
            limit = merged[idx + 1]["_s"] if idx + 1 < len(merged) else video_end
            dur = it["_e"] - it["_s"]
            if dur < profile.min_clip_sec:
                e, ei = _extend_to_min(it["_s"], it["_ei"], cues, profile.min_clip_sec, limit, profile.merge_gap_sec)
                if e > it["_e"]:
                    it["_e"], it["_ei"] = e, ei
                    it["_ops"].append("extend")
                    report["extended"] += 1
            if it["_e"] - it["_s"] < profile.min_clip_sec:
                floor = merged[idx - 1]["_e"] if idx else cues[0].start
                start, si = _extend_start_to_min(it["_e"], it["_si"], cues,
                                                profile.min_clip_sec, floor, profile.merge_gap_sec)
                if start < it["_s"] and it["_e"] - start >= profile.min_clip_sec:
                    it["_s"], it["_si"] = start, si
                    it["_ops"].append("extend_start")
                    report["extended"] += 1
            dur = it["_e"] - it["_s"]
            if dur > profile.max_clip_sec:
                e, ei = _trim_to_max(it["_s"], it["_ei"], cues, profile.max_clip_sec)
                if e < it["_e"]:
                    it["_e"], it["_ei"] = e, ei
                    it["_ops"].append("trim")
                    report["trimmed"] += 1

        # 4) 여전히 너무 짧음: 인접 구간과 병합(간격이 작을 때)하거나 버립니다
        result: List[Dict[str, Any]] = []
        pending = list(merged)
        for idx, it in enumerate(pending):
            # Keep a short prefix until its adjacent successors have had a chance
            # to form a usable segment. Previously every short topic was dropped
            # before there was a preceding result to merge it into.
            while it["_e"] - it["_s"] < profile.min_clip_sec and idx + 1 < len(pending):
                nxt = pending[idx + 1]
                if nxt["_s"] - it["_e"] > profile.merge_gap_sec or \
                        nxt["_e"] - it["_s"] > profile.max_clip_sec:
                    break
                _merge_into(it, nxt)
                report["merged"].append({"kept": _title(it), "absorbed": _title(nxt), "reason": "너무 짧아 다음 구간과 합침"})
                pending.pop(idx + 1)
            if it["_e"] - it["_s"] >= profile.min_clip_sec:
                result.append(it)
                continue
            if result and it["_s"] - result[-1]["_e"] <= profile.merge_gap_sec \
                    and (it["_e"] - result[-1]["_s"]) <= profile.max_clip_sec:
                _merge_into(result[-1], it)
                report["merged"].append({"kept": _title(result[-1]), "absorbed": _title(it), "reason": "너무 짧아 앞 구간에 합침"})
            else:
                length = it["_e"] - it["_s"]
                report["dropped"].append({"outline": _title(it), "reason": f"너무 짧고({format_shorter_than(length, profile.min_clip_sec)}) 합칠 수 없음"})
        merged = result

    # 5) 마무리: 필드를 다시 쓰고 번호를 새로 매깁니다
    out: List[Dict[str, Any]] = []
    durations: List[float] = []
    for i, it in enumerate(merged, 1):
        s, e = it.pop("_s"), it.pop("_e")
        it.pop("_si", None); it.pop("_ei", None)
        ops = it.pop("_ops"); orig = it.pop("_orig")
        it["start_time"] = to_srt_time(s)
        it["end_time"] = to_srt_time(e)
        it["duration_sec"] = round(e - s, 3)
        it["id"] = str(i)
        it["refine"] = {"original": {"start_time": orig[0], "end_time": orig[1]}, "ops": ops}
        durations.append(e - s)
        out.append(it)

    report["output"] = len(out)
    report["durations_sec"] = [round(d, 1) for d in durations]
    if durations:
        report["duration_stats"] = {
            "min": round(min(durations), 1), "max": round(max(durations), 1),
            "mean": round(sum(durations) / len(durations), 1),
        }
    if video_end:
        covered = sum(durations)
        report["coverage"] = round(min(1.0, covered / video_end), 3)
    if report["snap_offsets_sec"]:
        so = sorted(report["snap_offsets_sec"])
        report["snap_offset_p50"] = so[len(so) // 2]
        report["snap_offset_p90"] = so[min(len(so) - 1, int(len(so) * 0.9))]
    return out, report


def _title(it: Dict[str, Any]) -> str:
    o = it.get("outline") or it.get("title") or ""
    if isinstance(o, dict):
        o = o.get("title", "")
    return str(o)[:60]


def _merge_into(keep: Dict[str, Any], absorbed: Dict[str, Any]) -> None:
    keep["_s"] = min(keep["_s"], absorbed["_s"])
    keep["_e"] = max(keep["_e"], absorbed["_e"])
    keep["_si"] = min(keep["_si"], absorbed["_si"])
    keep["_ei"] = max(keep["_ei"], absorbed["_ei"])
    keep["_ops"].append("merge")
    kc, ac = keep.get("content"), absorbed.get("content")
    if isinstance(kc, list) and isinstance(ac, list):
        keep["content"] = kc + [x for x in ac if x not in kc]
    elif isinstance(kc, str) and isinstance(ac, str) and ac and ac not in kc:
        keep["content"] = f"{kc} {ac}".strip()
    at = _title(absorbed)
    if at and at not in _title(keep):
        keep["merged_outlines"] = keep.get("merged_outlines", []) + [at]


def save_report(report: Dict[str, Any], metadata_dir: Path) -> Path:
    path = Path(metadata_dir) / REPORT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: Dict[str, Any] = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            existing = {}
    existing.update(report)
    path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ---------------------------------------------------------------- scoring guards ---
def align_scores(clips: Sequence[Dict[str, Any]], llm_results: Any,
                 default_score: float = 0.5, score_source: str = "llm") -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    LLM의 점수 결과를 clips에 합칩니다. 먼저 id, 그다음 전체 outline으로 맞추고, 식별 필드가 없고 개수가 같을 때만 순서대로 맞춥니다.
    맞지 않는 것은 default_score + 「점수 없음(자동 기본값)」를 줍니다. (clips, {matched, fallback})를 반환합니다.
    """
    stats = {"matched": 0, "fallback": 0}
    results = llm_results if isinstance(llm_results, list) else []
    by_id: Dict[str, Any] = {}
    by_outline: Dict[str, Any] = {}
    for r in results:
        if not isinstance(r, dict):
            continue
        identifier = str(r.get("id")) if r.get("id") is not None else ""
        title = _score_outline(r)
        for key, mapping in ((identifier, by_id), (title, by_outline)):
            if key:
                # An ambiguous identity is not permission to assign either score.
                mapping[key] = None if key in mapping else r
    positional = len(results) == len(clips) and not by_id and not by_outline

    out: List[Dict[str, Any]] = []
    for i, clip in enumerate(clips):
        c = dict(clip)
        identifier = str(c.get("id")) if c.get("id") is not None else ""
        if identifier and identifier in by_id:
            r = by_id[identifier]
        else:
            r = by_outline.get(_score_outline(c))
        if positional and isinstance(results[i], dict):
            r = results[i]
        score = _to_score(r.get("final_score")) if r else None
        if score is None:
            c["final_score"] = default_score
            c["recommend_reason"] = (r or {}).get("recommend_reason") or "점수 없음(자동 기본값)"
            c["score_source"] = "fallback"
            stats["fallback"] += 1
        else:
            c["final_score"] = score
            c["recommend_reason"] = r.get("recommend_reason") or ""
            c["score_source"] = score_source
            stats["matched"] += 1
        out.append(c)
    return out, stats


def _norm(s: Any) -> str:
    return "".join(str(s).split()).lower()


def _score_outline(item: Dict[str, Any]) -> str:
    value = item.get("outline") or item.get("title") or ""
    if isinstance(value, dict):
        value = value.get("title", "")
    return _norm(value)


def _to_score(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f) or f < 0 or f > 100:
        return None
    if f > 1.0:  # 기존 0–10 / 0–100 응답과 호환
        f = f / 10 if f <= 10 else f / 100
    return round(f, 2)


def select_clips(scored: Sequence[Dict[str, Any]], threshold: float,
                 profile: Optional[DurationProfile] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    임계값 이상은 모두 남기고, min_keep에 모자라면 점수순으로 채우고(selected_by=fallback 표시), max_clips를 넘으면 점수순으로 자릅니다.
    반환 순서는 id(시간순)입니다.
    """
    min_keep = profile.min_keep if profile else 2
    max_clips = profile.max_clips if profile else 12
    items = [dict(c) for c in scored]
    ranked = sorted(items, key=lambda c: float(c.get("final_score") or 0), reverse=True)

    chosen = [c for c in ranked if float(c.get("final_score") or 0) >= threshold]
    for c in chosen:
        c["selected_by"] = "threshold"
    fallback = 0
    if len(chosen) < min_keep:
        for c in ranked:
            if len(chosen) >= min_keep:
                break
            if c in chosen:
                continue
            c["selected_by"] = "fallback"
            chosen.append(c)
            fallback += 1
    truncated = 0
    if len(chosen) > max_clips:
        truncated = len(chosen) - max_clips
        chosen = sorted(chosen, key=lambda c: float(c.get("final_score") or 0), reverse=True)[:max_clips]

    chosen.sort(key=lambda c: _id_key(c.get("id")))
    info = {
        "threshold": threshold, "candidates": len(items), "selected": len(chosen),
        "fallback_selected": fallback, "truncated": truncated, "min_keep": min_keep, "max_clips": max_clips,
    }
    return chosen, info


def _id_key(v: Any) -> Tuple[int, str]:
    try:
        return (int(v), "")
    except (TypeError, ValueError):
        return (1 << 30, str(v))
