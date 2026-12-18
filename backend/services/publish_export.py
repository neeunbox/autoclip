"""
발행 내보내기: 필요할 때 클립 하나를 바로 업로드할 수 있는 완성본으로 렌더링합니다.

기본 파이프라인은 여전히 16:9 stream-copy 소재를 출력하며, 사용자가 「발행 내보내기」를 눌러야 재인코딩합니다.
ffmpeg 호출 한 번으로: 프레임 단위 정밀 자르기 + 화면비 프리셋 + 자막 입히기 + 제목 카드.
방안은 docs/QUALITY_AND_PUBLISH_PLAN.md 라인 2를 참고하세요.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
import tempfile
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from backend.pipeline.quality import to_seconds, to_srt_time, load_srt_chunks
from backend.services.platform_strategy import legacy_export_presets
from backend.utils.ffmpeg_utils import get_ffmpeg_path, get_ffprobe_path

logger = logging.getLogger(__name__)

# Kept for API/CLI callers. Platform semantics live in platform_strategy.py; 1080p60 is a
# delivery format (frame rate), not a platform, so it stays an export-only preset.
PRESETS: Dict[str, Dict[str, Any]] = {
    **legacy_export_presets(),
    "1080p60": {"label": "1080p60", "w": 1920, "h": 1080, "layout": "fit", "fps": 60, "max_sec": None},
}

_jobs: Dict[str, Dict[str, Any]] = {}
_jobs_lock = threading.Lock()


@dataclass
class ExportRequest:
    project_id: str
    clip_id: str
    preset: str = "douyin"
    subtitles: bool = True
    title_card: bool = True
    layout: Optional[str] = None  # 프리셋 덮어쓰기: blur / crop / fit / none
    brand_outro: bool = False


# ---------------------------------------------------------------- resolve ---
def list_presets() -> List[Dict[str, Any]]:
    return [{"key": k, **v} for k, v in PRESETS.items()]


def find_source_video(project_id: str) -> Path:
    from backend.core.path_utils import get_project_directory
    raw = get_project_directory(project_id) / "raw"
    for p in [raw / "input.mp4", raw / "input.mov", raw / "input.mkv", raw / "input.webm"]:
        if p.is_file():
            return p
    # A downloaded video can disappear while its attached SRT or .part file remains.
    video_suffixes = {'.mp4', '.mov', '.mkv', '.webm', '.avi', '.m4v', '.flv', '.ts', '.mts', '.m2ts', '.mpg', '.mpeg', '.wmv', '.3gp', '.ogv', '.vob'}
    vids = sorted(p for p in raw.glob("input.*") if p.stem == 'input' and p.suffix.lower() in video_suffixes and p.is_file())
    if vids:
        return vids[0]
    raise FileNotFoundError(f"프로젝트 {project_id}에 원본 영상(raw/input.*)이 없습니다")


def find_source_srt(project_id: str) -> Optional[Path]:
    from backend.core.path_utils import get_project_directory
    project_dir = get_project_directory(project_id)
    for p in (project_dir / "raw" / "input.srt", project_dir / "metadata" / "input.srt"):
        if p.exists():
            return p
    found = list((project_dir / "metadata").glob("*.srt"))
    return found[0] if found else None


def load_clip_meta(project_id: str, clip_id: str) -> Dict[str, Any]:
    if clip_id.startswith('studio-'):
        from backend.services.studio.publishing import export_meta
        return export_meta(project_id, clip_id)
    from backend.core.path_utils import get_project_directory
    path = get_project_directory(project_id) / "metadata" / "clips_metadata.json"
    if path.exists():
        clips = json.loads(path.read_text(encoding="utf-8"))
        for c in clips:
            if str(c.get("id")) == str(clip_id):
                return c
    raise FileNotFoundError(f"프로젝트 {project_id}에 클립 {clip_id}가 없습니다")


def cjk_font_family(font: Path) -> str:
    """libass family for the file ``resolve_cjk_font`` actually found.

    A macOS name here is wrong on Windows: libass then misses PingFang and
    falls back to a different face than the preview.
    """
    stem = font.name.lower()
    families = (
        ('pingfang', 'PingFang SC'),
        # STHeiti Light/Medium.ttc install the family "Heiti SC"; "STHeiti" is only a
        # downloadable-font name, and CoreText blocks on that download in a headless render.
        ('stheiti', 'Heiti SC'),
        ('arial unicode', 'Arial Unicode MS'),
        ('notosanssc', 'Noto Sans SC Medium'),
        ('notosanscjk', 'Noto Sans CJK SC'),
        ('wqy', 'WenQuanYi Micro Hei'),
        ('droidsansfallback', 'Droid Sans Fallback'),
        ('msyh', 'Microsoft YaHei'),
        ('simhei', 'SimHei'),
        ('simsun', 'SimSun'),
    )
    for needle, family in families:
        if needle in stem:
            return family
    from backend.services.studio.packaging_render import FONT
    return FONT


def resolve_cjk_font() -> Optional[Path]:
    candidates = [
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/System/Library/Fonts/STHeiti Light.ttc"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
        Path("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf"),
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/msyh.ttf"),
    ]
    try:
        from backend.services.studio.packaging_render import FONT_DIR
        candidates.extend([
            FONT_DIR / "NotoSansSC-Medium.ttf",
            FONT_DIR / "NotoSansSC.ttf",
        ])
    except Exception:  # noqa: BLE001
        pass
    for p in candidates:
        if p.exists():
            return p
    return None


def _escape_filter_path(p: Path) -> str:
    # The filtergraph parser unquotes first, then the filter option parser handles colons and backslashes.
    option = p.resolve().as_posix().replace("\\", r"\\").replace(":", r"\:").replace("'", r"\'")
    return "'" + option.replace("'", r"'\''") + "'"


def slice_srt(entries: Sequence[Dict[str, Any]], start: float, end: float, line_limit: Optional[float] = None, *, strip_caption_punctuation: bool = False, subtitle_mode: str = "single") -> str:
    """SRT for [start, end); with `line_limit`, long rows become consecutive screens of ≤ 2 lines.

    When ``subtitle_mode == 'bilingual'`` and an entry carries a distinct ``source_text``
    (or ``original``), each emitted SRT block stacks ``primary\\nsecondary`` cleanly.
    """
    from backend.services.studio.caption_text import without_ending_punctuation

    bilingual = subtitle_mode == "bilingual"
    lines: List[str] = []
    idx = 1
    for e in entries:
        try:
            s, t = to_seconds(e["start_time"]), to_seconds(e["end_time"])
        except (KeyError, ValueError):
            continue
        if t <= start or s >= end:
            continue
        if t <= s:
            continue
        text = str(e.get("text") or "").replace("\n", " ").strip()
        if not text:
            continue
        secondary = ""
        if bilingual:
            raw_sec = str(e.get("source_text") or e.get("original") or "").replace("\n", " ").strip()
            if raw_sec and raw_sec != text:
                secondary = raw_sec
        if line_limit:
            from backend.services.studio.caption_layout import timed_screens
            # Paginate on the source clock BEFORE clipping. A scene starting halfway through
            # a paragraph must not replay all of its earlier words in the remaining time.
            screens = [
                (a, b, screen.replace('\\N', '\n'), orig.replace('\\N', '\n'))
                for a, b, screen, orig in timed_screens(text, s, t, line_limit, secondary, line_limit * 1.25 if secondary else None)
            ]
        else:
            screens = [(s, t, text, secondary)]
        for a, b, screen, orig in screens:
            a, b = max(a, start) - start, min(b, end) - start
            if b <= a or round(b * 1000) <= round(a * 1000):
                continue
            if strip_caption_punctuation:
                screen = without_ending_punctuation(screen)
                if orig:
                    orig = without_ending_punctuation(orig)
            block_text = f"{screen}\n{orig}" if (bilingual and orig and orig != screen) else screen
            lines.append(f"{idx}\n{to_srt_time(a)} --> {to_srt_time(b)}\n{block_text}\n")
            idx += 1
    return "\n".join(lines)


def _load_srt_entries(project_id: str) -> List[Dict[str, Any]]:
    from backend.core.path_utils import get_project_directory
    from backend.utils.text_processor import TextProcessor
    project_dir = get_project_directory(project_id)
    chunks = load_srt_chunks(project_dir / "metadata")
    if chunks:
        return chunks
    srt = find_source_srt(project_id)
    if srt:
        return TextProcessor.parse_srt(srt)
    return []


# ---------------------------------------------------------------- ffmpeg ---
def blurred_backdrop(w: int, h: int) -> str:
    """Filter chain (no labels) turning the source into a dim, heavily blurred full-canvas backdrop.

    Blurring at 1/8 size is far cheaper than a full-resolution gblur and blurs harder; dimming to
    ~35% keeps text in the source (burned captions, lower thirds) from reading as a ghost copy.
    """
    sw, sh = max(2, w // 8 // 2 * 2), max(2, h // 8 // 2 * 2)
    return (f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},gblur=sigma=6,"
            f"colorlevels=romax=0.35:gomax=0.35:bomax=0.35,scale={w}:{h}")


def _layout_filters(layout: str, w: Optional[int], h: Optional[int]) -> List[str]:
    if layout == "none" or not w or not h:
        return []
    if layout == "blur":
        return [
            f"[0:v]split=2[bg][fg]",
            f"[bg]{blurred_backdrop(w, h)}[bg2]",
            f"[fg]scale={w}:-2[fg2]",
            f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2[base]",
        ]
    if layout == "crop":
        return [f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}[base]"]
    if layout == "fit":
        return [f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black[base]"]
    return []


# Whole-clip subtitle looks, expressed as libass force_style (colours are &HAABBGGRR).
SUBTITLE_STYLES: Dict[str, str] = {
    # White with a thin dark outline: reads on any footage.
    "clean": "Fontsize=16,Bold=0,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,MarginV=48,Alignment=2",
    # Large bold white with a heavy outline for phone screens.
    "bold": "Fontsize=22,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=1,MarginV=56,Alignment=2",
    # White on a translucent dark card.
    "box": "Fontsize=17,Bold=0,PrimaryColour=&H00FFFFFF,BackColour=&H88000000,OutlineColour=&H88000000,BorderStyle=3,Outline=6,Shadow=0,MarginV=52,Alignment=2",
    # Bold yellow with a dark outline, the classic short-video caption.
    "accent": "Fontsize=20,Bold=1,PrimaryColour=&H0000E5FF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=0,MarginV=56,Alignment=2",
}


def subtitle_line_limit(w: int, h: int, subtitle_style: str = 'clean') -> int:
    """Two-line captions with a width budget for the selected frame and font size.

    SRT uses a 288 px-high libass canvas. Leave horizontal padding and cap density even on
    wide footage; Latin width is measured as 0.55 CJK units by caption_layout.
    """
    style = SUBTITLE_STYLES.get(subtitle_style, SUBTITLE_STYLES['clean'])
    size = float(re.search(r'Fontsize=([0-9.]+)', style).group(1))
    if h > w:
        size = round(size * 0.47, 1)
    return max(1, min(15 if h >= w else 24, int(w / h * 288 * 0.86 / size)))


def portrait_subtitle_style(style: str, factor: float = 0.47) -> str:
    """Scale a force_style for 9:16 output.

    libass lays SRT out on a 288 px-high virtual canvas, so the same Fontsize is ~1.8× larger on
    a 1920 px-high portrait frame than on 1080 px landscape (Fontsize 20 ≈ 133 px, five lines per
    sentence). Scale size, outline, shadow and margin so portrait captions match landscape.
    """
    def scale(match):
        return f"{match.group(1)}={float(match.group(2)) * factor:.1f}"
    return re.sub(r'\b(Fontsize|Outline|Shadow|MarginV)=([0-9.]+)', scale, style)


def _caption_frame(req: ExportRequest, spec: Dict[str, Any], video: Path) -> tuple[int, int]:
    """Size of the frame the captions are burned on.

    A preset without a size, or a layout that leaves the picture alone, outputs the source as
    ffmpeg decodes it: the display rotation is already applied, so a phone clip stored as
    1920x1080 with a 90 degree rotation is a 1080x1920 frame.
    """
    if _layout_filters(req.layout or spec["layout"], spec.get("w"), spec.get("h")):
        return spec["w"], spec["h"]
    info = _probe(video)
    width, height = info.get("width") or 1920, info.get("height") or 1080
    if info.get("rotation", 0) % 180 == 90:
        width, height = height, width
    return width, height


def _build_filter(req: ExportRequest, spec: Dict[str, Any], srt_path: Optional[Path],
                  title_path: Optional[Path], font: Optional[Path], subtitle_style: str = "clean",
                  frame: Optional[tuple[int, int]] = None) -> Optional[str]:
    layout = req.layout or spec["layout"]
    parts = _layout_filters(layout, spec.get("w"), spec.get("h"))
    last = "base" if parts else "0:v"
    if srt_path is not None:
        style = SUBTITLE_STYLES.get(subtitle_style, SUBTITLE_STYLES["clean"])
        width, height = frame or (spec.get("w"), spec.get("h"))
        if width and height and height > width:
            style = portrait_subtitle_style(style)
        if font:
            style = f"FontName={cjk_font_family(font)}," + style
        from backend.services.studio.packaging_render import FONT_DIR
        nxt = "sub"
        parts.append(
            f"[{last}]subtitles={_escape_filter_path(srt_path)}:fontsdir={_escape_filter_path(FONT_DIR)}:force_style='{style}'[{nxt}]"
        )
        last = nxt
    if title_path is not None and font is not None:
        nxt = "out"
        parts.append(
            f"[{last}]drawtext=fontfile={_escape_filter_path(font)}:textfile={_escape_filter_path(title_path)}"
            f":reload=0:x=(w-text_w)/2:y=h*0.08:fontsize=42:fontcolor=white:borderw=3:bordercolor=black"
            f":box=1:boxcolor=black@0.45:boxborderw=18:enable='lt(t\\,4)'[{nxt}]"
        )
        last = nxt
    if not parts:
        return None
    # 마지막 줄에 출력 레이블이 없어도 ffmpeg는 동작하지만 여기서는 모두 레이블을 붙임: 마지막 레이블을 기본 출력에 연결
    # filter_complex의 마지막 [tag]는 map이 필요함
    return ";".join(parts), last


_MIN_EXPORT_DISK_BYTES = 256 * 1024 * 1024
_MAX_EXPORT_DISK_BYTES = 1024 * 1024 * 1024
_EXPORT_BYTES_PER_SEC = 4 * 1024 * 1024


def _check_export_disk_space(out_dir: Path, duration_sec: float) -> None:
    """Fail fast with an actionable disk-space error before FFmpeg export writes."""
    import shutil
    import tempfile
    from backend.core.failure_codes import UserFacingError

    required = min(
        _MAX_EXPORT_DISK_BYTES,
        max(_MIN_EXPORT_DISK_BYTES, int(max(0.0, float(duration_sec or 0.0)) * _EXPORT_BYTES_PER_SEC)),
    )
    checked: set[Path] = set()
    for candidate in (out_dir, Path(tempfile.gettempdir())):
        target = candidate
        while not target.exists() and target.parent != target:
            target = target.parent
        if target in checked:
            continue
        checked.add(target)
        try:
            free_bytes = int(shutil.disk_usage(target).free)
        except OSError:
            continue
        if free_bytes < required:
            free_mb = max(0, free_bytes // (1024 * 1024))
            req_mb = max(1, required // (1024 * 1024))
            logger.warning('Pre-export disk space guard triggered: path=%s free_mb=%d required_mb=%d', target, free_mb, req_mb)
            raise UserFacingError(
                f'디스크 여유 공간이 부족합니다(남은 공간 약 {free_mb} MB, 최소 {req_mb} MB 필요). 디스크 공간을 정리한 뒤 다시 시도해 주세요.',
                code='disk',
            )


def export_clip(req: ExportRequest) -> Dict[str, Any]:
    """클립 하나를 동기 방식으로 내보냅니다. 멱등: 같은 인자의 결과가 이미 있으면 바로 반환합니다."""
    if req.preset not in PRESETS:
        raise ValueError(f"알 수 없는 프리셋: {req.preset}(선택 가능: {', '.join(PRESETS)})")
    spec = PRESETS[req.preset]
    if req.preset == '1080p60' and req.layout not in (None, 'fit'):
        raise ValueError("1080p60은 고정 가로 비율 맞춤을 사용하므로 화면비 덮어쓰기를 지원하지 않습니다")
    clip = load_clip_meta(req.project_id, req.clip_id)
    studio = clip.get('source_type') == 'studio'
    if studio and req.preset != '1080p60':
        duration = float(clip['duration_sec'])
        if spec.get('max_sec') and duration > spec['max_sec']:
            raise ValueError(f"완성본이 {req.preset}의 {spec['max_sec']}초 제한을 넘습니다. 편집기로 돌아가 조정한 뒤 다시 내보내 주세요")
        return {'ok': True, 'path': clip['video_path'], 'cached': True, 'preset': 'studio',
                'clip_id': req.clip_id, 'title': clip['title'], 'duration_sec': duration,
                'studio_job_id': clip['studio_job_id'], 'revision': clip['revision'],
                'width': clip['width'], 'height': clip['height'],
                'warnings': [*clip['warnings'], '이미 내보낸 완성본을 사용하며, 기존 화면비, 글자, 소리를 유지하고 다시 렌더링하지 않습니다']}
    video = Path(clip['video_path']) if studio else find_source_video(req.project_id)
    start = 0 if studio else to_seconds(clip["start_time"])
    end = float(clip['duration_sec']) if studio else to_seconds(clip["end_time"])
    duration = max(0.1, end - start)
    warnings: List[str] = []
    if studio:
        warnings.append("Studio 완성본을 1080p60으로 재인코딩하며, 이미 렌더링된 글자와 소리를 유지하고 자막과 제목 카드를 다시 입히지 않습니다")
    if spec.get("max_sec") and duration > spec["max_sec"]:
        duration = float(spec["max_sec"])
        warnings.append(f"길이 상한에 맞춰 {spec['max_sec']}s로 잘랐습니다({req.preset})")

    title = str(clip.get("generated_title") or clip.get("title") or clip.get("outline") or f"클립{req.clip_id}")
    from backend.core.path_utils import get_project_directory
    out_dir = get_project_directory(req.project_id) / "output" / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = f"{req.clip_id}_{req.preset}"
    if not req.subtitles:
        slug += "_nosub"
    if not req.title_card:
        slug += "_notitle"
    if req.layout:
        slug += f"_{req.layout}"
    if req.subtitles and not studio:
        slug += '_captions-v3'
    if req.brand_outro:
        slug += "_autoclip-outro-v1"
    out_path = out_dir / f"{slug}.mp4"
    meta_path = out_dir / f"{slug}.json"

    if out_path.exists() and out_path.stat().st_size > 0:
        info = _probe(out_path)
        result = {"ok": True, "path": str(out_path), "cached": True, "preset": req.preset,
                  "clip_id": req.clip_id, "title": title, "duration_sec": info.get('duration') or round(duration, 2),
                  "width": info.get('width'), "height": info.get('height'),
                  "fps": info.get('fps'), "video_codec": info.get('video_codec'), "warnings": warnings}
        return result

    _check_export_disk_space(out_dir, duration)
    font = resolve_cjk_font()
    if req.title_card and not studio and not font:
        warnings.append("중국어 글꼴을 찾지 못해 제목 카드를 건너뛰었습니다")
    # Stage the render on the destination volume and keep cleanup best-effort.
    # A temporary file lock must not change the outcome of an already-finished export.
    with (
        tempfile.TemporaryDirectory(prefix="ac-export-", ignore_cleanup_errors=True) as scratch,
        tempfile.TemporaryDirectory(prefix=".ac-export-", dir=out_dir, ignore_cleanup_errors=True) as staged,
    ):
        tmpdir = Path(scratch)
        srt_file = None
        title_file = None
        frame = None
        if req.subtitles and not studio:
            entries = _load_srt_entries(req.project_id)
            # The line budget and the font size must describe the same frame.
            frame = _caption_frame(req, spec, video)
            body = slice_srt(entries, start, start + duration, subtitle_line_limit(*frame))
            if body:
                srt_file = tmpdir / "clip.srt"
                srt_file.write_text(body, encoding="utf-8")
            else:
                warnings.append("사용할 수 있는 자막이 없어 완성본에 자막을 입히지 않습니다")
        if req.title_card and not studio and font:
            title_file = tmpdir / "title.txt"
            title_file.write_text(title[:40], encoding="utf-8")

        built = _build_filter(req, spec, srt_file, title_file if req.title_card else None, font, frame=frame)
        ffmpeg = get_ffmpeg_path()
        temp_output = Path(staged) / 'content.mp4'
        from backend.services import render_limits
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", *render_limits.input_args(),
               "-ss", f"{start:.3f}", "-i", str(video), "-t", f"{duration:.3f}"]
        maps: List[str] = []
        if built:
            graph, last = built
            cmd += ["-filter_complex", graph, "-map", f"[{last}]"]
        else:
            cmd += ["-map", "0:v:0"]
        if spec.get('fps'):
            cmd += ["-r", str(spec['fps']), "-fps_mode", "cfr"]
        cmd += ["-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", *render_limits.output_args(),
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-y", str(temp_output)]
        logger.info("발행 내보내기: %s", " ".join(cmd))
        cmd, priority = render_limits.low_priority(cmd)
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", **priority)
        if proc.returncode != 0 or not temp_output.exists() or temp_output.stat().st_size == 0:
            raise RuntimeError((proc.stderr or proc.stdout or "ffmpeg 실패")[-800:])
        from backend.services.output_branding import append_outro
        info = _probe(temp_output)
        append_outro(temp_output, out_path, width=int(info.get('width') or 0), height=int(info.get('height') or 0), enabled=req.brand_outro)
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError('최종 완성본 파일이 비어 있습니다')

        info = _probe(out_path)
        result = {
            "ok": True, "cached": False, "path": str(out_path), "preset": req.preset,
            "clip_id": req.clip_id, "project_id": req.project_id, "title": title,
            "duration_sec": info.get("duration") or round(duration, 2),
            "width": info.get("width"), "height": info.get("height"),
            "fps": info.get("fps"), "video_codec": info.get("video_codec"),
            "font": str(font) if font else None, "warnings": warnings,
        }
        meta_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result


def _probe(path: Path) -> Dict[str, Any]:
    try:
        cmd = [get_ffprobe_path(), "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,avg_frame_rate,codec_name,duration:stream_side_data=rotation:format=duration",
               "-of", "json", str(path)]
        raw = subprocess.check_output(cmd, text=True, encoding="utf-8", errors="ignore", timeout=20)
        data = json.loads(raw)
        stream = (data.get("streams") or [{}])[0]
        rate = str(stream.get('avg_frame_rate') or '0/1').split('/')
        fps = float(rate[0]) / float(rate[1]) if len(rate) == 2 and float(rate[1]) else 0
        out = {
            "width": stream.get("width"),
            "height": stream.get("height"),
            "rotation": next((side["rotation"] for side in stream.get("side_data_list", []) if "rotation" in side), 0),
            "fps": round(fps, 3), "video_codec": stream.get("codec_name"),
            "duration": round(float((data.get("format") or {}).get("duration") or 0), 2),
        }
        try:
            v_dur = float(stream.get("duration") or 0)
            if v_dur > 0:
                out["video_duration"] = round(v_dur, 2)
        except (TypeError, ValueError):
            pass
        return out
    except Exception as e:  # noqa: BLE001
        logger.debug(f"ffprobe 실패: {e}")
        return {}


# ---------------------------------------------------------------- jobs ---
def start_export(req: ExportRequest) -> Dict[str, Any]:
    job_id = str(uuid.uuid4())
    with _jobs_lock:
        _jobs[job_id] = {"job_id": job_id, "status": "queued", "percent": 0, "project_id": req.project_id, "clip_id": req.clip_id}
    t = threading.Thread(target=_run_job, args=(job_id, req), daemon=True, name=f"export-{job_id[:8]}")
    t.start()
    return {"ok": True, "job_id": job_id, "status": "queued"}


def _run_job(job_id: str, req: ExportRequest) -> None:
    with _jobs_lock:
        _jobs[job_id].update(status="running", percent=10)
    try:
        result = export_clip(req)
        with _jobs_lock:
            _jobs[job_id].update(status="completed", percent=100, result=result)
    except Exception as e:  # noqa: BLE001
        logger.exception("발행 내보내기 실패")
        with _jobs_lock:
            _jobs[job_id].update(status="failed", percent=100, error=str(e)[:500])


def get_export_job(job_id: str) -> Optional[Dict[str, Any]]:
    with _jobs_lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


