"""Export, Upload-Post / Bilibili publish, and MCP server/install CLI commands."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict


def _cli():
    from backend import cli

    return cli


def cmd_export(args: argparse.Namespace) -> int:
    from backend.services.local_runner import summarize_project
    from backend.services.publish_export import ExportRequest, export_clip, list_presets, load_clip_meta

    c = _cli()
    if args.list_presets:
        rows = list_presets()
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            for p in rows:
                print(f"{p['key']:<14} {p['label']:<16} {p.get('w') or '-'}x{p.get('h') or '-'}  {p.get('layout')}")
        return 0

    clip_ids = list(args.clip or [])
    if not clip_ids:
        try:
            summary = summarize_project(args.project_id)
        except FileNotFoundError as e:
            c._err(str(e))
            return 2
        clip_ids = [cl["id"] for cl in summary["clips"]]
        if not clip_ids:
            c._err("이 프로젝트에는 클립이 없습니다")
            return 2

    results = []
    for cid in clip_ids:
        try:
            load_clip_meta(args.project_id, cid)
            r = export_clip(
                ExportRequest(
                    project_id=args.project_id,
                    clip_id=cid,
                    preset=args.preset,
                    subtitles=not args.no_subtitles,
                    title_card=not args.no_title,
                )
            )
            results.append(r)
            if not args.json:
                print(f"{'cached' if r.get('cached') else 'ok':<8} {cid}  {r.get('path')}", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            results.append({"ok": False, "clip_id": cid, "error": str(e)[:400]})
            c._err(f"{cid}: {e}")

    if args.json:
        print(json.dumps({"ok": all(r.get("ok") for r in results), "exports": results}, ensure_ascii=False, indent=2))
    return 0 if all(r.get("ok") for r in results) else 1


def _print_publish_status(st: Dict[str, Any]) -> None:
    c = _cli()
    print(
        f"{st.get('status')}  {st.get('completed') or 0}/{st.get('total') or '?'}  {c._dim(st.get('request_id') or st.get('job_id') or '')}",
        file=sys.stderr,
    )
    for r in st.get("results") or []:
        if r.get("skipped"):
            mark, detail = c._dim("-"), "profile이 이 플랫폼에 연결되어 있지 않아 건너뜀"
        elif r.get("success"):
            mark, detail = c._c("32", "✓"), r.get("url") or r.get("message") or ""
            if r.get("fallback_to_inbox"):
                detail += "  (TikTok 받은편지함 초안에 들어갔으며, 앱에서 게시해야 함)"
        else:
            mark, detail = c._c("31", "✗"), r.get("error") or r.get("message") or r.get("status") or ""
        print(f"  {mark} {r.get('platform', ''):<12} {detail}", file=sys.stderr)


def _split_cli_platforms(raw_platforms: list[str], up_module) -> tuple[list[str], bool]:
    """--platform 인자를 Upload-Post 플랫폼 목록 + bilibili 포함 여부로 분리한다."""
    overseas_raw: list[str] = []
    want_bili = False
    for raw in raw_platforms:
        for part in str(raw).replace(";", ",").split(","):
            name = part.strip().lower()
            if not name:
                continue
            if name in ("bilibili", "b站"):
                want_bili = True
            else:
                overseas_raw.append(name)
    overseas = up_module.normalize_platforms(overseas_raw) if overseas_raw else []
    if not overseas and not want_bili:
        raise ValueError("플랫폼을 하나 이상 지정해야 합니다")
    return overseas, want_bili


def _cli_bilibili_qr_login(args: argparse.Namespace) -> int:
    import time
    from backend.services import bilibili_publisher as bili

    c = _cli()
    try:
        started = bili.start_qr_login()
    except bili.BilibiliError as e:
        c._err(str(e))
        return 2
    try:
        import qrcode

        qr = qrcode.QRCode(border=1)
        qr.add_data(started["qr_url"])
        qr.make(fit=True)
        qr.print_ascii(out=sys.stderr, invert=True)
    except Exception:  # noqa: BLE001
        print(started["qr_url"], file=sys.stderr)
    print(c._dim("휴대폰 Bilibili 앱으로 위의 QR 코드를 스캔하고 로그인을 확인하세요(유효 시간 3분)…"), file=sys.stderr)
    deadline = time.monotonic() + float(started.get("expires_in") or 180)
    last_status = ""
    while time.monotonic() < deadline:
        try:
            res = bili.poll_qr_login(started["session_id"])
        except bili.BilibiliError as e:
            c._err(str(e))
            return 2
        status = res.get("status")
        if status == "confirmed":
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(
                    f"{c._c('32', '✓')} Bilibili에 로그인했습니다: {res.get('nickname') or 'Bilibili'} (UID {res.get('uid') or '-'})",
                    file=sys.stderr,
                )
                if res.get("note"):
                    print(c._dim(str(res["note"])), file=sys.stderr)
            return 0
        if status == "expired":
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                c._err("QR 코드가 만료되었습니다. 다시 실행하세요: `autoclip publish --bilibili-login`")
            return 1
        if status != last_status and not args.json and status == "scanned":
            print(c._dim("스캔되었습니다. 휴대폰 Bilibili 앱에서 로그인 확인을 누르세요…"), file=sys.stderr)
        last_status = str(status or "")
        time.sleep(2)
    c._err("QR 스캔 대기 시간이 초과되었습니다. 다시 시도하세요")
    return 1


def cmd_publish(args: argparse.Namespace) -> int:
    from backend.services import bilibili_publisher as bili
    from backend.services import upload_post_publisher as up

    c = _cli()
    if getattr(args, "bilibili_login", False):
        return c._cli_bilibili_qr_login(args)

    if args.save:
        bili_cookie = getattr(args, "bilibili_cookie", None)
        if not (args.api_key or args.user or bili_cookie):
            c._err("--save는 --api-key, --user 또는 --bilibili-cookie와 함께 써야 합니다")
            return 2
        if args.api_key or args.user:
            if args.api_key:
                try:
                    acct = up.verify_api_key(
                        up.UploadPostConfig(api_key=args.api_key, base_url=up.load_config().base_url)
                    )
                except up.UploadPostError as e:
                    c._err(str(e))
                    return 2
                print(c._dim(f"API Key 유효: {acct.get('email')} · {acct.get('plan')}"), file=sys.stderr)
            cfg = up.save_config(api_key=args.api_key, user=args.user)
            print(f"저장 위치 {up.config_path()}  key={cfg.masked_key()} user={cfg.user or '-'}", file=sys.stderr)
            if cfg.source == "env":
                print(c._dim("주의: 현재 환경 변수 UPLOAD_POST_API_KEY가 파일보다 우선합니다"), file=sys.stderr)
        if bili_cookie:
            try:
                account = bili.verify_cookie(bili_cookie)
            except bili.BilibiliError as e:
                c._err(str(e))
                return 2
            bcfg = bili.save_config(account["cookie"], account["nickname"], account["uid"])
            print(f"Bilibili 계정을 저장했습니다: {bili.config_path()}  {bcfg.nickname} (UID {bcfg.uid})", file=sys.stderr)
            if bcfg.source == "env":
                print(c._dim("주의: 현재 환경 변수 BILIBILI_COOKIE가 파일보다 우선합니다"), file=sys.stderr)
        return 0

    cfg = up.load_config()
    if args.api_key:
        cfg = up.UploadPostConfig(
            api_key=args.api_key, user=args.user or cfg.user, base_url=cfg.base_url, source="cli"
        )

    if args.list_profiles:
        bcfg = bili.load_config()
        profiles: list[dict[str, Any]] = []
        up_error: str | None = None
        if cfg.configured:
            try:
                profiles = up.list_profiles(cfg)
            except up.UploadPostError as e:
                up_error = str(e)
        elif not bcfg.configured:
            try:
                profiles = up.list_profiles(cfg)
            except up.UploadPostError as e:
                c._err(str(e))
                return 2
        if args.json:
            payload: dict[str, Any] = {"profiles": profiles, "bilibili": bcfg.public()}
            if up_error:
                payload["upload_post_error"] = up_error
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0 if not up_error else 2
        if bcfg.configured:
            bili_name = bcfg.nickname or "Bilibili"
            bili_uid = bcfg.uid or "-"
            print(f"● {'bilibili':<24} {c._dim(f'{bili_name} (UID {bili_uid})')}")
        if up_error:
            c._err(up_error)
            return 2
        if not profiles and not bcfg.configured:
            print(c._dim("이 API Key에는 아직 profile이 없습니다. https://app.upload-post.com/manage-users 에서 계정을 만들고 연결하세요."))
        for pr in profiles:
            mark = "●" if pr["username"] == cfg.user else " "
            connected = ", ".join(pr["connected_platforms"]) or "연결된 플랫폼 없음"
            reconnect = ", ".join(pr.get("reconnect_platforms") or [])
            extra = f"  (재연결 필요: {reconnect})" if reconnect else ""
            print(f"{mark} {pr['username']:<24} {c._dim(connected + extra)}")
        return 0

    if args.status:
        try:
            st = (
                up.wait_for_status(
                    args.status,
                    timeout_sec=args.timeout,
                    config=cfg,
                    project_id=args.project_id,
                    on_update=None if args.json else c._print_publish_status,
                )
                if args.wait
                else up.get_status(args.status, config=cfg, project_id=args.project_id)
            )
        except up.UploadPostError as e:
            c._err(str(e))
            return 2
        if args.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
        elif not args.wait:
            c._print_publish_status(st)
        return 0 if st.get("status") not in ("failed", "not_found") else 1

    if not args.project_id:
        c._err("project_id가 필요합니다(또는 --list-profiles / --status / --bilibili-login)")
        return 2
    if not args.platform:
        c._err("--platform이 하나 이상 필요합니다. 예: --platform bilibili 또는 --platform tiktok --platform youtube")
        return 2
    try:
        overseas_platforms, want_bili = c._split_cli_platforms(args.platform, up)
    except ValueError as e:
        c._err(str(e))
        return 2
    all_platforms = [*overseas_platforms, *(["bilibili"] if want_bili else [])]

    clip_ids = list(args.clip or [])
    if not clip_ids:
        from backend.services.local_runner import summarize_project

        try:
            summary = summarize_project(args.project_id)
        except FileNotFoundError as e:
            c._err(str(e))
            return 2
        clip_ids = [cl["id"] for cl in summary["clips"]]
        if not clip_ids:
            c._err("이 프로젝트에는 클립이 없습니다")
            return 2
        if len(clip_ids) > 1 and not args.yes:
            c._err(f"--clip이 지정되지 않아 클립 {len(clip_ids)}개를 모두 {', '.join(all_platforms)}에 게시합니다. 확인하려면 --yes를 추가하세요")
            return 2

    extra: Dict[str, Any] = {}
    for kv in args.extra or []:
        if "=" not in kv:
            c._err(f"--extra 형식은 key=value여야 합니다: {kv}")
            return 2
        k, v = kv.split("=", 1)
        extra[k.strip()] = v.strip()

    bili_tid = getattr(args, "tid", bili.DEFAULT_TID)
    bili_visibility = getattr(args, "visibility", "private") or "private"

    results = []
    for cid in clip_ids:
        if overseas_platforms:
            req = up.PublishRequest(
                project_id=args.project_id,
                clip_id=cid,
                platforms=overseas_platforms,
                user=args.user,
                preset=args.preset,
                title=args.title,
                description=args.description,
                subtitles=not args.no_subtitles,
                title_card=not args.no_title,
                scheduled_date=args.schedule,
                timezone=args.timezone,
                extra=extra,
            )
            try:
                r = up.publish_clip(req, config=cfg)
                results.append(r)
                if not args.json:
                    print(f"{c._c('32', 'submitted')} {cid}  {r['title']}  {c._dim(r['request_id'])}", file=sys.stderr)
                    for w in r.get("export_warnings") or []:
                        print(c._dim(f"         {w}"), file=sys.stderr)
            except Exception as e:  # noqa: BLE001
                results.append({"ok": False, "clip_id": cid, "platforms": overseas_platforms, "error": str(e)[:400]})
                c._err(f"{cid}: {e}")
        if want_bili:
            breq = bili.BilibiliPublishRequest(
                project_id=args.project_id,
                clip_id=cid,
                title=args.title,
                description=args.description,
                subtitles=not args.no_subtitles,
                title_card=not args.no_title,
                scheduled_date=args.schedule,
                timezone=args.timezone,
                visibility=bili_visibility,
                tid=bili_tid,
            )
            try:
                rec = bili.publish_clip(breq)
                rec_out = {"ok": True, **rec}
                results.append(rec_out)
                if not args.json:
                    print(
                        f"{c._c('32', rec['status'])} {cid}  bilibili  {rec['bvid']}  {rec['url']}", file=sys.stderr
                    )
            except Exception as e:  # noqa: BLE001
                results.append(
                    {
                        "ok": False,
                        "provider": "bilibili",
                        "clip_id": cid,
                        "platforms": ["bilibili"],
                        "error": str(e)[:400],
                    }
                )
                c._err(f"{cid} (bilibili): {e}")

    if args.wait and overseas_platforms:
        for r in results:
            if not r.get("ok") or r.get("provider") == "bilibili":
                continue
            try:
                st = up.wait_for_status(
                    r["request_id"], timeout_sec=args.timeout, config=cfg, project_id=args.project_id
                )
            except up.UploadPostError as error:
                r.update(ok=False, error=str(error))
                c._err(f"{r['request_id']}: {error}")
                continue
            r["status"] = st.get("status")
            r["results"] = st.get("results")
            r["ok"] = st.get("status") != "failed"
            if not args.json:
                print(c._bold(f"{r['clip_id']}  {r['title']}"), file=sys.stderr)
                c._print_publish_status(st)

    if args.json:
        print(json.dumps({"ok": all(r.get("ok") for r in results), "published": results}, ensure_ascii=False, indent=2))
    elif overseas_platforms and not args.wait:
        print(c._dim("결과 보기: autoclip publish --status <request_id>(--wait를 추가하면 최종 상태까지 대기)"), file=sys.stderr)
    return 0 if all(r.get("ok") for r in results) else 1


def cmd_mcp(args: argparse.Namespace) -> int:
    if getattr(args, "mcp_cmd", None) == "install":
        return _cli().cmd_mcp_install(args)
    from backend.mcp_server import main as mcp_main

    return mcp_main()


def _print_opencode_next_steps() -> None:
    c = _cli()
    print(c._dim("  opencode에서 바로 이렇게 말하세요: C:\\Videos\\talk.mp4 클립으로 잘라줘. AutoClip의 MCP 도구를 호출합니다"))
    print(c._dim("  모델 설정이 안 되어 있으면 먼저 autoclip doctor를 실행하세요. opencode는 새 세션을 열어야 새 MCP를 불러옵니다"))


def cmd_mcp_install(args: argparse.Namespace) -> int:
    """AutoClip을 MCP 클라이언트 설정에 기록한다. 현재 opencode를 지원한다."""
    from backend.services import opencode_setup

    c = _cli()
    target = opencode_setup.opencode_config_path(args.scope, Path(args.dir) if args.dir else None)
    if args.print_only:
        snippet = opencode_setup.render_snippet(opencode_setup.build_entry(), name=args.name)
        if args.json:
            print(json.dumps({"client": args.client, "path": str(target), "snippet": snippet}, ensure_ascii=False, indent=2))
        else:
            print(snippet)
            print(c._dim(f"\n위의 조각을 다음에 병합하세요: {target}"), file=sys.stderr)
        return 0

    explicit_config = args.scope == "global" and bool(os.environ.get("OPENCODE_CONFIG"))
    report = opencode_setup.install_opencode(
        target,
        name=args.name,
        force=args.force,
        discover_jsonc=not explicit_config,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif report["action"] == "created":
        print(c._c("32", "✓ ") + f"기록 완료: {report['path']}")
        _print_opencode_next_steps()
    elif report["action"] == "updated":
        print(c._c("32", "✓ ") + f"{report['path']}의 mcp.{args.name}을(를) 업데이트했습니다")
        if report.get("backup"):
            print(c._dim(f"  기존 설정 백업: {report['backup']}"))
        _print_opencode_next_steps()
    elif report["action"] == "unchanged":
        print(c._dim(f"• {report['path']}에 이미 같은 mcp.{args.name}이(가) 있어 변경하지 않았습니다"))
    else:
        c._err(report.get("error") or "기록 실패")
        if report.get("hint"):
            print(c._dim(f"  {report['hint']}"), file=sys.stderr)
        print(report["snippet"])
    for w in report.get("warnings") or []:
        print(c._dim(f"  ! {w}"), file=sys.stderr)
    return 0 if report["ok"] else 1
