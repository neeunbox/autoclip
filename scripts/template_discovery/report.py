"""Report & contact-sheet generator for weekly viral template discovery runs."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from scripts.template_discovery.analyzer import StyleAnalysis
from scripts.template_discovery.sources import CandidateVideo


def build_contact_sheet(
    items: list[tuple[CandidateVideo, StyleAnalysis]],
    dest: Path,
    *,
    max_tiles: int = 12,
) -> Path | None:
    """Render a clean visual contact sheet (up to 4 columns) of the top discovered candidates."""
    usable = [(c, a) for c, a in items if a.keyframe_paths and Path(a.keyframe_paths[0]).is_file()][:max_tiles]
    if not usable:
        return None
    cols = min(4, len(usable))
    rows = (len(usable) + cols - 1) // cols
    tw, th = 320, 220
    pad = 12
    sheet = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + pad) + pad), (18, 18, 22))
    draw = ImageDraw.Draw(sheet)

    for idx, (cand, ana) in enumerate(usable):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tw + pad)
        y0 = pad + r * (th + pad)
        kf = Path(ana.keyframe_paths[len(ana.keyframe_paths) // 2])
        try:
            with Image.open(kf) as im:
                thumb = im.convert('RGB')
                thumb.thumbnail((tw, th - 36), Image.Resampling.LANCZOS)
                ox = x0 + (tw - thumb.width) // 2
                oy = y0 + (th - 36 - thumb.height) // 2
                sheet.paste(thumb, (ox, oy))
        except Exception:
            continue
        # Bottom strip with archetype badge + palette swatches
        bar_y = y0 + th - 34
        draw.rectangle([x0, bar_y, x0 + tw, y0 + th], fill=(28, 28, 34))
        tag = f"[NEW] {ana.archetype}" if ana.is_new_opportunity else ana.archetype
        draw.text((x0 + 8, bar_y + 9), f"{cand.platform.upper()} | {tag}", fill=(245, 245, 245))
        for si, hx in enumerate(ana.palette[:3]):
            try:
                rgb = tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5))
                sx = x0 + tw - 18 - si * 18
                draw.rectangle([sx, bar_y + 9, sx + 14, bar_y + 23], fill=rgb, outline=(255, 255, 255))
            except Exception:
                pass

    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest)
    return dest


def write_report(
    items: list[tuple[CandidateVideo, StyleAnalysis]],
    out_dir: Path,
) -> dict[str, Path]:
    """Write candidates.json, discovery_report.md, and contact_sheet.png into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    # Sort by new opportunity first, then engagement score descending.
    ranked = sorted(items, key=lambda pair: (0 if pair[1].is_new_opportunity else 1, -pair[0].engagement_score))

    json_path = out_dir / 'candidates.json'
    payload: list[dict[str, Any]] = [
        {'video': c.to_dict(), 'analysis': a.to_dict()} for c, a in ranked
    ]
    json_path.write_text(json.dumps({'generated_at': now, 'count': len(payload), 'items': payload}, ensure_ascii=False, indent=2), encoding='utf-8')

    sheet_path = build_contact_sheet(ranked, out_dir / 'contact_sheet.png')

    arch_counts = Counter(a.archetype for _, a in ranked)
    new_ops = [(c, a) for c, a in ranked if a.is_new_opportunity]

    lines: list[str] = [
        '# AutoClip 인기 템플릿 자동 발굴 주간 리포트',
        '',
        f'- 생성 시각:`{now}`',
        f'- 스캔한 후보 총수: **{len(ranked)}**건(그중 새 템플릿 기회: **{len(new_ops)}**건)',
        '',
    ]
    if sheet_path is not None:
        lines += [f'![Discovery Contact Sheet](file://{sheet_path.resolve()})', '']

    lines += [
        '## 1. 시각 레이아웃 클러스터 분포',
        '',
        '| 시각 원형 (Archetype) | 적중 수 | 기존 템플릿 라이브러리 커버 | 새 템플릿 기회 여부 |',
        '| :--- | :---: | :--- | :---: |',
    ]
    for arch, cnt in arch_counts.most_common():
        sample_ana = next(a for _, a in ranked if a.archetype == arch)
        cov = ', '.join(f'`{t}`' for t in sample_ana.existing_match) if sample_ana.existing_match else '—'
        badge = '🔥 **NEW**' if sample_ana.is_new_opportunity else '✅ 커버됨'
        lines.append(f'| `{arch}` | {cnt} | {cov} | {badge} |')

    lines += [
        '',
        '## 2. Top 후보 목록(새 기회 및 인기순 정렬)',
        '',
        '| # | 플랫폼 | 분야 | 제목 | 조회수 | 식별된 원형 | 주 색상 팔레트 | 비고 |',
        '| :-: | :---: | :---: | :--- | ---: | :--- | :--- | :--- |',
    ]
    for idx, (c, a) in enumerate(ranked[:20], 1):
        title = (c.title[:34] + '…') if len(c.title) > 35 else c.title
        title_md = f'[{title}]({c.url})' if c.url.startswith('http') else title
        pal = ' '.join(f'`{h}`' for h in a.palette[:3])
        opp = '🔥 ' if a.is_new_opportunity else ''
        lines.append(
            f'| {idx} | {c.platform} | {c.track} | {title_md} | {c.views:,} | {opp}`{a.archetype}` | {pal} | {a.notes} |'
        )

    lines += [
        '',
        '## 3. 원클릭 복제로 핫 업데이트 템플릿 만들기',
        '',
        '위에서 마음에 드는 참고 영상을 고른 뒤 클론 스캐폴드를 바로 실행해 `templates-catalog/<new_id>/` 초안을 만들 수 있으며, 검수 후 `Publish Template Catalog`를 실행하면 모든 1.6.1+ 사용자에게 핫 푸시됩니다:',
        '',
        '```bash',
        'python scripts/template_cloner.py --source <참고 영상 또는 링크> --id <new_template_id> --out templates-catalog',
        'python scripts/template_factory.py verify templates-catalog/<new_template_id>',
        '```',
        '',
    ]

    md_path = out_dir / 'discovery_report.md'
    md_path.write_text('\n'.join(lines), encoding='utf-8')
    res = {'json': json_path, 'markdown': md_path}
    if sheet_path is not None:
        res['contact_sheet'] = sheet_path
    return res
