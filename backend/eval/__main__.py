"""
python -m backend.eval              # cases/ 아래의 모든 품질 제약을 실행
python -m backend.eval --live       # 예약: 실제로 모델을 호출하고 AUTOCLIP_LLM_CACHE_DIR에 녹화

첫 번째 case 묶음에는 사용자 영상을 넣지 않고, 합성 자막 + 모의 LLM 타임라인만 둔다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from backend.pipeline.quality import profile_from_srt, refine_timeline
from backend.utils.text_processor import TextProcessor
from backend.eval.metrics import compute_metrics

CASES = Path(__file__).resolve().parent / "cases"


def _run_case(case_dir: Path) -> dict:
    expect = json.loads((case_dir / "expect.json").read_text(encoding="utf-8"))
    srt = TextProcessor.parse_srt(case_dir / "input.srt")
    timeline = json.loads((case_dir / "timeline.json").read_text(encoding="utf-8"))
    profile = profile_from_srt(srt)
    refined, report = refine_timeline(timeline, srt, profile)
    video_sec = profile.total_sec
    metrics = compute_metrics(refined, expect, video_sec)
    return {
        "name": case_dir.name,
        "tier": profile.tier,
        "refine": {"in": report["input"], "out": report["output"], "dropped": len(report["dropped"])},
        **metrics,
    }


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if "--live" in argv:
        print("live 모드는 아직 전체 파이프라인에 연결되지 않았습니다. 먼저 AUTOCLIP_LLM_CACHE_DIR로 녹화한 뒤 재생하세요.", file=sys.stderr)
        return 2
    rows = []
    for d in sorted(p for p in CASES.iterdir() if p.is_dir() and (p / "expect.json").exists()):
        rows.append(_run_case(d))
    if not rows:
        print("case가 없습니다. backend/eval/cases/<name>/에 input.srt + timeline.json + expect.json을 넣으세요")
        return 1
    ok = True
    for r in rows:
        mark = "✓" if r["ok"] else "✗"
        ok = ok and r["ok"]
        failed = [k for k, v in r["checks"].items() if not v]
        extra = f"  실패: {', '.join(failed)}" if failed else ""
        print(f"{mark} {r['name']:<20} n={r['n']}  {r['durations']}  cov={r['coverage']}{extra}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
