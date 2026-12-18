"""NLE archive packaging, local Jianying/CapCut directory detection, and safe draft writing."""
from __future__ import annotations

import io
import os
import sys
import uuid
import zipfile
from pathlib import Path
from typing import Any, Literal

from backend.core.failure_codes import UserFacingError

from .ir import NleFormat, NleTimelineIR, _ARTIFACT_ID_RE


def _nle():
    from backend.services.studio import nle_export

    return nle_export


def _import_guide_text(ir: NleTimelineIR, fmt: NleFormat) -> str:
    return (
        f'AutoClip NLE Export — {ir.title}\n'
        f'Format: {fmt}\n'
        f'Canvas: {ir.canvas_width}x{ir.canvas_height} @ {ir.fps_spec.fps:.3f} fps\n'
        f'Scenes: {len(ir.scenes)} | Captions: {len(ir.cues)}\n'
        f'Linked Source Media: {ir.source_path.resolve()}\n\n'
        '--- English ---\n'
        '- Premiere Pro / DaVinci Resolve: File -> Import -> Timeline / Project -> select timeline.xml, then drag subtitles.srt onto the caption track.\n'
        '- Final Cut Pro: File -> Import -> XML -> select timeline.fcpxml.\n'
        '- Jianying Pro / CapCut (5.x plain JSON drafts): extract the draft folder into your Jianying/CapCut draft directory and relaunch the app. If a newer 6.x version restricts plain JSON drafts, import the included timeline.xml + subtitles.srt instead.\n\n'
        '--- 한국어 ---\n'
        '- Premiere Pro / 다빈치 리졸브: 파일 -> 가져오기 -> timeline.xml 선택 후, 같은 폴더의 subtitles.srt를 자막 트랙으로 끌어 놓으세요.\n'
        '- Final Cut Pro: 파일 -> 가져오기 -> XML -> timeline.fcpxml 선택.\n'
        '- Jianying Pro / CapCut: 초안 폴더 전체를 Jianying/CapCut 초안 폴더에 풀고 앱을 다시 시작하면 열립니다(6.x 새 버전이 일반 JSON 초안을 제한하면 함께 든 timeline.xml + subtitles.srt를 쓰세요).\n'
    )


def package_nle_archive(ir: NleTimelineIR, fmt: NleFormat) -> tuple[str, bytes]:
    """Package the requested NLE format + clip-synced SRT + guide into an immutable ZIP payload."""
    m = _nle()
    base = m.sanitize_filename(ir.title)
    srt_text = m.render_clip_srt(ir)
    guide = _import_guide_text(ir, fmt)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        if fmt == 'premiere_xml':
            zf.writestr('timeline.xml', m.render_premiere_xml(ir).encode('utf-8'))
            if srt_text:
                zf.writestr('subtitles.srt', srt_text.encode('utf-8'))
            zf.writestr('IMPORT_GUIDE.txt', guide.encode('utf-8'))
            filename = f'{base}-premiere-resolve.zip'
        elif fmt == 'fcpxml':
            zf.writestr('timeline.fcpxml', m.render_fcpxml(ir).encode('utf-8'))
            if srt_text:
                zf.writestr('subtitles.srt', srt_text.encode('utf-8'))
            zf.writestr('IMPORT_GUIDE.txt', guide.encode('utf-8'))
            filename = f'{base}-fcpxml.zip'
        elif fmt == 'edl':
            zf.writestr('timeline.edl', m.render_edl(ir).encode('utf-8'))
            if srt_text:
                zf.writestr('subtitles.srt', srt_text.encode('utf-8'))
            zf.writestr('IMPORT_GUIDE.txt', guide.encode('utf-8'))
            filename = f'{base}-edl.zip'
        elif fmt in ('jianying', 'capcut'):
            folder = f'{base}-AutoClip'
            files = m.render_jianying_draft(ir, target_app=fmt)
            for rel, content in files.items():
                zf.writestr(f'{folder}/{rel}', content.encode('utf-8'))
            if srt_text:
                zf.writestr(f'{folder}/subtitles.srt', srt_text.encode('utf-8'))
            zf.writestr(f'{folder}/timeline.xml', m.render_premiere_xml(ir).encode('utf-8'))
            zf.writestr(f'{folder}/IMPORT_GUIDE.txt', guide.encode('utf-8'))
            filename = f'{base}-{fmt}-draft.zip'
        else:
            raise UserFacingError(f'지원하지 않는 프로젝트 내보내기 형식: {fmt}')

    return filename, buf.getvalue()


def _candidate_draft_roots() -> dict[Literal['jianying', 'capcut'], list[Path]]:
    home = Path.home()
    if sys.platform == 'darwin':
        return {
            'jianying': [
                home / 'Movies' / 'JianyingPro' / 'User Data' / 'Projects' / 'com.lveditor.draft',
            ],
            'capcut': [
                home / 'Movies' / 'CapCut' / 'User Data' / 'Projects' / 'com.lveditor.draft',
            ],
        }
    if os.name == 'nt':
        local_app = Path(os.environ.get('LOCALAPPDATA') or (home / 'AppData' / 'Local'))
        return {
            'jianying': [
                local_app / 'JianyingPro' / 'User Data' / 'Projects' / 'com.lveditor.draft',
            ],
            'capcut': [
                local_app / 'CapCut' / 'User Data' / 'Projects' / 'com.lveditor.draft',
            ],
        }
    return {'jianying': [], 'capcut': []}


def _safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def detect_local_nle_draft_dirs() -> dict[str, dict[str, Any]]:
    """Detect local JianyingPro / CapCut Desktop draft directories on desktop machines."""
    m = _nle()
    out: dict[str, dict[str, Any]] = {}
    for app_key, candidates in m._candidate_draft_roots().items():
        found = next((p for p in candidates if m._safe_is_dir(p)), None)
        out[app_key] = {
            'detected': found is not None,
            'path': str(found) if found else '',
        }
    return out


def write_local_jianying_draft(
    ir: NleTimelineIR,
    target_app: Literal['jianying', 'capcut'],
    allowed_root: Path | None = None,
) -> Path:
    """Write a fresh UUID draft folder inside the detected local Jianying/CapCut draft directory."""
    m = _nle()
    if allowed_root is not None:
        root = allowed_root.resolve()
    else:
        detected = m.detect_local_nle_draft_dirs().get(target_app, {})
        if not detected.get('detected') or not detected.get('path'):
            raise UserFacingError('이 PC에서 Jianying 또는 CapCut 초안 폴더를 찾지 못했습니다. 「초안 ZIP 다운로드」를 이용해 주세요')
        root = Path(detected['path']).resolve()

    if not root.is_dir():
        raise UserFacingError('초안 폴더가 없습니다. 「초안 ZIP 다운로드」를 이용해 주세요')

    draft_uuid = str(uuid.uuid4()).upper()
    slug = m.sanitize_filename(ir.title, fallback='AutoClip')[:32]
    folder_name = f'{slug}_{draft_uuid[:8]}'
    dest = (root / folder_name).resolve()

    if dest.parent != root:
        raise UserFacingError('올바르지 않은 초안 출력 경로입니다')
    if dest.exists():
        raise UserFacingError('대상 초안 폴더가 이미 있습니다. 다시 시도해 주세요')

    dest.mkdir(parents=False, exist_ok=False)
    files = m.render_jianying_draft(
        ir,
        target_app=target_app,
        draft_id=draft_uuid,
        draft_fold_path=str(dest),
        draft_root_path=str(root),
    )
    for rel, content in files.items():
        (dest / rel).write_text(content, encoding='utf-8')
    srt_text = m.render_clip_srt(ir)
    if srt_text:
        (dest / 'subtitles.srt').write_text(srt_text, encoding='utf-8')
    return dest


def validate_artifact_id(artifact_id: str) -> str:
    if not _ARTIFACT_ID_RE.fullmatch(artifact_id or ''):
        raise UserFacingError('올바르지 않은 내보내기 파일 식별자입니다')
    return artifact_id
