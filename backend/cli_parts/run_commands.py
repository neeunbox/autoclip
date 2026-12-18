"""Core pipeline, project inspection, provider listing, and diagnostics CLI commands."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

from backend.services.local_runner import RunRequest


def _cli():
    from backend import cli

    return cli


def cmd_produce(args: argparse.Namespace) -> int:
    from backend.services import mcp_telemetry
    from backend.services import quick_output_runner as quick

    started = time.perf_counter()
    outcome = {"ok": False, "error_code": "failed", "job_id": None, "terminal": False}
    try:
        with contextlib.redirect_stdout(sys.stderr):
            project_id = quick.start(
                args.source,
                args.platform or ["douyin"],
                name=args.name,
                srt_path=args.srt,
                instruction=args.instruction,
                browser=args.browser,
                portrait_style=args.portrait_style,
                template=args.template,
            )
            if not args.json:
                print(f"1.5 원클릭 제작 · {project_id} · 진행 상황을 프로젝트 디렉터리에 기록", file=sys.stderr)
            result = quick.wait(project_id, timeout=args.timeout)
        ok = result["status"] in ("completed", "partial") and not result.get("timed_out")
        if result.get("timed_out"):
            error_code = "timeout"
        elif ok:
            error_code = "none"
        else:
            error_code = mcp_telemetry.normalize_error(result.get("error_code") or result.get("status"), ok=False)
        outcome = {"ok": ok, "error_code": error_code, "job_id": project_id, "terminal": True}
        result["ok"] = ok
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if ok else 1
    except quick.StyleDisabled as error:
        outcome = {"ok": False, "error_code": "disabled", "job_id": None, "terminal": False}
        print(json.dumps({"ok": False, "error_code": "disabled", "error": str(error)}, ensure_ascii=False))
        return 2
    except (ValueError, FileNotFoundError) as error:
        outcome = {"ok": False, "error_code": "invalid_input", "job_id": None, "terminal": False}
        print(json.dumps({"ok": False, "error_code": "invalid_input", "error": str(error)}, ensure_ascii=False))
        return 2
    finally:
        mcp_telemetry.record("produce", "cli", started, **outcome)


def cmd_ingest(args: argparse.Namespace) -> int:
    from backend.services import zero_key_pipeline

    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = zero_key_pipeline.prepare_media(
                args.source,
                name=args.name,
                srt_path=args.srt,
                browser=args.browser,
                transcribe=not args.no_transcribe,
                extract_keyframes=args.keyframes,
            )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, FileNotFoundError) as error:
        print(json.dumps({"ok": False, "error_code": "invalid_input", "error": str(error)}, ensure_ascii=False))
        return 2
    except Exception as error:  # noqa: BLE001
        print(json.dumps({"ok": False, "error_code": "failed", "error": str(error)}, ensure_ascii=False))
        return 1


def cmd_render(args: argparse.Namespace) -> int:
    from backend.services import zero_key_pipeline

    try:
        plan_path = Path(args.plan).expanduser().resolve()
        if not plan_path.is_file():
            raise FileNotFoundError(f"방안 파일이 존재하지 않습니다: {plan_path}")
        plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
        if args.platform:
            plan_data["platforms"] = args.platform
        if args.template is not None:
            plan_data["template"] = args.template
        if args.no_subtitles:
            plan_data["subtitles"] = False
        if args.brand_outro:
            plan_data["brand_outro"] = True
        if getattr(args, "portrait_layout", None):
            plan_data["portrait_layout"] = args.portrait_layout
        with contextlib.redirect_stdout(sys.stderr):
            result = zero_key_pipeline.render_from_plan(
                args.project_id,
                plan_data,
                export_kits=not args.no_kits,
            )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error_code": "invalid_input", "error": str(error)}, ensure_ascii=False))
        return 2
    except Exception as error:  # noqa: BLE001
        print(json.dumps({"ok": False, "error_code": "failed", "error": str(error)}, ensure_ascii=False))
        return 1


def cmd_outputs(args: argparse.Namespace) -> int:
    from backend.services import mcp_telemetry
    from backend.services import quick_output_runner as quick

    started = time.perf_counter()
    outcome = {"ok": False, "error_code": "invalid_input", "job_id": None, "terminal": False}
    try:
        result = quick.status(args.project_id, export_kits=args.export_kits)
        status = result.get("status")
        ok = status in ("completed", "partial", "running", "queued")
        terminal = status in ("completed", "partial", "failed", "interrupted", "cancelled")
        error_code = "none" if ok else mcp_telemetry.normalize_error(status, ok=False)
        outcome = {"ok": ok, "error_code": error_code, "job_id": args.project_id, "terminal": terminal}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, FileNotFoundError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 2
    finally:
        mcp_telemetry.record("outputs", "cli", started, **outcome)


def cmd_run(args: argparse.Namespace) -> int:
    from backend.services import mcp_telemetry
    from backend.services.local_runner import configure_llm, prepare_project, run_pipeline, summarize_project

    started = time.perf_counter()
    outcome = {"ok": False, "error_code": "failed", "job_id": None, "terminal": False}
    t0 = time.time()
    try:
        return _cli()._cmd_run_body(args, outcome, configure_llm, prepare_project, run_pipeline, summarize_project, t0)
    finally:
        mcp_telemetry.record("run", "cli", started, **outcome)


def _cmd_run_body(args, outcome, configure_llm, prepare_project, run_pipeline, summarize_project, t0) -> int:
    c = _cli()
    try:
        info = configure_llm(c._llm_override(args))
    except Exception as e:  # noqa: BLE001
        outcome.update(ok=False, error_code="invalid_input")
        if args.json:
            print(json.dumps({"ok": False, "error_code": "invalid_input", "error": str(e)}, ensure_ascii=False))
        else:
            c._err(str(e))
        return 2

    from backend.services.studio.preflight import SourceRejected
    from backend.services.studio.readiness import TranscriptionNotReady

    req = RunRequest(
        video=Path(args.video),
        srt=Path(args.srt) if args.srt else None,
        name=args.name,
        category=args.category,
        min_score=args.min_score,
        register_db=True,  # --no-db 제거: DB에 없는 프로젝트 폴더는 앱 시작 때 고아 정리(project_orphan_cleanup)로 지워짐
    )
    try:
        video_in_raw = prepare_project(req, link=not args.copy)
    except (FileNotFoundError, TranscriptionNotReady, SourceRejected) as e:
        code = e.code if isinstance(e, SourceRejected) else "invalid_input"
        outcome.update(ok=False, error_code=code, job_id=req.project_id)
        if args.json:
            print(
                json.dumps(
                    {"ok": False, "error_code": code, "project_id": req.project_id, "error": str(e)},
                    ensure_ascii=False,
                )
            )
        else:
            c._err(str(e))
        return 2

    if not args.json:
        model_desc = f"{info.get('provider')} · {info.get('model')}"
        if info.get("base_url"):
            model_desc += f" · {info['base_url']}"
        print(c._bold(req.name or req.video.stem) + c._dim(f"  {req.project_id}"), file=sys.stderr)
        print(c._dim(f"모델 {model_desc}"), file=sys.stderr)
        if not req.srt:
            print(c._dim("자막 파일이 없어 로컬 Whisper로 전사합니다(처음에는 모델을 다운로드함)"), file=sys.stderr)

    last = {"line": ""}

    def on_progress(p: Dict[str, Any]) -> None:
        if args.json:
            return
        stage = c.STAGE_NAMES.get(p.get("stage", ""), p.get("stage", ""))
        line = f"[{p.get('percent', 0):3d}%] {stage:<3} {p.get('message', '')}"
        if line != last["line"]:
            print(line, file=sys.stderr)
            last["line"] = line

    result = run_pipeline(req, video_in_raw, on_progress=on_progress)
    elapsed = time.time() - t0

    if result.get("status") != "succeeded":
        from backend.services.mcp_telemetry import normalize_error

        outcome.update(
            ok=False,
            error_code=normalize_error(result.get("error_code") or result.get("status"), ok=False),
            job_id=req.project_id,
            terminal=True,
        )
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "project_id": req.project_id,
                        "error": result.get("error"),
                        "error_code": outcome.get("error_code"),
                    },
                    ensure_ascii=False,
                )
            )
        else:
            c._err(result.get("error") or "처리 실패")
            print(c._dim(f"로그: {os.getenv('LOG_FILE')}"), file=sys.stderr)
        return 1

    outcome.update(ok=True, error_code="none", job_id=req.project_id, terminal=True)
    summary = summarize_project(req.project_id)
    summary["elapsed_sec"] = round(elapsed, 1)
    summary["llm"] = {k: info.get(k) for k in ("provider", "model", "base_url") if info.get(k)}
    if args.json:
        print(json.dumps({"ok": True, **summary}, ensure_ascii=False, indent=2))
        return 0

    print(file=sys.stderr)
    n_clips, n_cols = summary["counts"]["clips"], summary["counts"]["collections"]
    print(c._bold(f"완료  클립 {n_clips}개 · 모음 {n_cols}개 · {elapsed:.0f}s"), file=sys.stderr)
    for cl in summary["clips"]:
        score = str(cl["score_100"]) if cl.get("score_100") is not None else "-"
        print(f"  {score:>4}  {cl['start_time']} → {cl['end_time']}  {cl['title']}", file=sys.stderr)
    if n_clips == 0:
        print(c._dim("  점수 임계값을 넘는 구간이 없습니다. --min-score 0.5를 시도해 보세요"), file=sys.stderr)
    print(c._dim(f"출력 디렉터리 {summary['clips_dir']}"), file=sys.stderr)
    print(req.project_id)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    from backend.services.local_runner import list_projects

    c = _cli()
    items = list_projects(limit=args.limit)
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
    if not items:
        print(c._dim("아직 프로젝트가 없습니다. autoclip run <video>로 시작하세요."))
        return 0
    for it in items:
        print(f"{it['project_id']}  {it['status']:<9} {it['clips']:>3} 클립  {it['updated_at'][:16]}  {it['name']}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    from backend.services.local_runner import summarize_project

    c = _cli()
    try:
        s = summarize_project(args.project_id)
    except FileNotFoundError as e:
        c._err(str(e))
        return 2
    if args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
        return 0
    print(c._bold(s["name"]) + c._dim(f"  {s['project_id']}"))
    print(c._dim(f"{s['counts']['clips']} 클립 · {s['counts']['collections']} 모음 · {s['project_dir']}"))
    for cl in s["clips"]:
        score = str(cl["score_100"]) if cl.get("score_100") is not None else "-"
        print(f"  {score:>4}  {cl['start_time']} → {cl['end_time']}  {cl['title']}")
        if cl.get("file"):
            print(c._dim(f"        {cl['file']}"))
    for col in s["collections"]:
        print(f"  모음  {col['title']}  {c._dim('클립 ' + ', '.join(col['clip_ids']))}")
        if col.get("file"):
            print(c._dim(f"        {col['file']}"))
    return 0


def cmd_providers(args: argparse.Namespace) -> int:
    from backend.core.llm_manager import get_llm_manager
    from backend.core.local_presets import LOCAL_PRESETS

    c = _cli()
    rows = [
        ("dashscope", "알리바바 통의천문(通义千问)", "key 필요, 중국 내 직접 연결, qwen-plus 가성비 우수"),
        ("openai", "OpenAI / 호환 API", "key 필요, --base-url로 DeepSeek / Zhipu(智谱) / OpenRouter / vLLM 지정 가능"),
        ("gemini", "Google Gemini", "key 필요"),
        ("deepseek", "DeepSeek", "key 필요, 공식 인터페이스, deepseek-flash"),
        ("seed", "Seed(화산방주 火山方舟)", "key 필요, 중국 내 직접 연결, Doubao(豆包) Seed 2.1"),
        ("kimi", "Kimi(월지암면 月之暗面)", "key 필요, 중국 내 직접 연결"),
        ("glm", "즈푸(智谱) GLM", "key 필요, 중국 내 직접 연결"),
        ("grok", "Grok（xAI）", "key 필요"),
        ("api88", "88API 토큰 통합 플랫폼(후원)", "key 필요, 신규 가입 시 체험 크레딧 제공"),
        ("infistar", "Infistar(无限星河)(후원)", "key 필요, 전용 링크로 가입하면 체험 크레딧 수령 가능"),
        ("apimart", "APIMart(후원)", "key 필요, Key 하나로 언어·이미지·영상 모델 호출"),
    ] + [
        (
            p.key,
            p.display_name,
            f"key 불필요, 기본 주소 {p.base_url}"
            + (f", 기본 모델 {p.default_model}" if p.default_model else "")
            + (f"。{p.context_hint}" if p.context_hint else ""),
        )
        for p in LOCAL_PRESETS.values()
    ]
    info = get_llm_manager().get_current_provider_info()
    if args.json:
        print(
            json.dumps(
                {"current": info, "providers": [dict(zip(("key", "name", "note"), r)) for r in rows]},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    for key, name, note in rows:
        mark = "●" if key == info.get("provider") else " "
        print(f"{mark} {key:<12} {name:<18} {c._dim(note)}")
    cur = f"{info.get('provider')} · {info.get('model')}" + (f" · {info['base_url']}" if info.get("base_url") else "")
    print(c._dim(f"\n현재: {cur}  ({'사용 가능' if info.get('available') else 'key 미설정'})"))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from backend.services.local_runner import configure_llm, environment_report

    c = _cli()
    try:
        configure_llm(c._llm_override(args))
    except Exception as e:  # noqa: BLE001
        c._err(str(e))
    rep = environment_report()
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ffmpeg"]["ok"] and rep["llm"]["ok"] else 1

    def line(ok: Optional[bool], label: str, detail: str) -> None:
        mark = c._c("32", "✓") if ok else c._c("31", "✗")
        print(f"{mark} {label:<8} {detail}")

    print(c._dim(f"데이터 디렉터리 {rep['data_dir']} · Python {rep['python']}"))
    ff_detail = (
        rep["ffmpeg"].get("path")
        if rep["ffmpeg"]["ok"]
        else (rep["ffmpeg"].get("error") or rep["ffmpeg"].get("path") or "")
    )
    line(rep["ffmpeg"]["ok"], "ffmpeg", ff_detail)
    w = rep["whisper"]
    line(
        w["ok"],
        "whisper",
        (
            "faster-whisper 설치됨"
            if w["ok"]
            else "설치 안 됨(자막 없는 영상에 필요, 데스크톱 앱 설정 → 기본 모델 → 음성을 자막으로에서 원클릭 설치)"
        ),
    )
    llm = rep["llm"]
    llm_desc = f"{llm.get('provider')} · {llm.get('model')}" + (f" · {llm['base_url']}" if llm.get("base_url") else "")
    line(llm["ok"], "모델", llm_desc + ("" if llm["ok"] else f"  {c._dim(llm.get('error') or '')}"))
    if llm.get("context_hint"):
        print(c._dim(f"    {llm['context_hint']}"))
    return 0 if rep["ffmpeg"]["ok"] and llm["ok"] else 1
