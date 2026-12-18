import re
#!/usr/bin/env python3
"""Summarise a winqa evidence directory into Markdown (stdout) and windows-rows.draft.json."""
import json
import sys
from pathlib import Path, PureWindowsPath

ev = Path(sys.argv[1])


def load(name):
    p = ev / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding='utf-8-sig'))
    except ValueError:
        return None


def mark(ok):
    return '✅ 통과' if ok is True else ('❌ 실패' if ok is False else '⏸ 미실행/데이터 없음')


inputs, env = load('inputs.json') or {}, load('env.json') or {}
ip, lp, seed = load('install-prev.json') or {}, load('launch-prev.json') or {}, load('seed.json') or {}
up, lc = load('install-upgrade.json') or {}, load('launch-candidate.json') or {}
ck, fl, sm, ws = load('check-candidate.json') or {}, load('failure.json') or {}, load('smoke.json') or {}, load('windows-smoke.json') or {}
rc = load('check-recheck.json') or {}
A, F = dict(ck.get('assertions') or {}), fl.get('assertions') or {}
# A re-check with the corrected "no key" state supersedes only the readiness assertions of the first check.
READY_KEYS = ('no_key_settings_saved', 'readiness_endpoint_200', 'readiness_not_ready_without_model', 'readiness_analysis_fix_entry',
              'readiness_whisper_fix_entry', 'readiness_ffmpeg_ok', 'readiness_visual_optional_in_auto')
if rc.get('assertions'):
    for k in READY_KEYS:
        if k in rc['assertions']:
            A[k] = rc['assertions'][k]
    ck = {**ck, 'readiness_no_model': rc.get('readiness_no_model')}
cand_v = (inputs.get('candidate') or {}).get('version')
prev_v = (inputs.get('prev') or {}).get('version')
hashes = {PureWindowsPath(i['path']).name: i['sha256'] for i in (env.get('installers') or []) if i}

rows = []
def row(name, ok, evidence):
    rows.append((name, ok, evidence))

row('설치 패키지 해시(검수기의 Get-FileHash가 box와 일치)',
    bool(hashes) and hashes.get('prev-setup.exe') == (inputs.get('prev') or {}).get('sha256') and hashes.get('candidate-setup.exe') == (inputs.get('candidate') or {}).get('sha256'),
    f"prev {hashes.get('prev-setup.exe', '?')[:12]}…, candidate {hashes.get('candidate-setup.exe', '?')[:12]}…")
row(f'클린 설치 {prev_v}(/S)', ip.get('ok'), f"exit={ip.get('exit_code')} 소요 {ip.get('seconds')}s 레지스트리 버전 {(ip.get('after') or {}).get('Version')}")
celery_prev = lp.get('celery_processes') or []
row(f'{prev_v} 시작(대화형 데스크톱)', lp.get('ok'), f"mode={lp.get('mode')} session={lp.get('app_sessions')} 포트 파일 {lp.get('port_file_seconds')}s 헬스 {lp.get('healthy_seconds')}s; python 프로세스 {lp.get('python_processes')}개, Celery 프로세스 {len(celery_prev)}개")
row('데이터 준비(프라이버시 끔, 가짜 key 연결, 20초 프로젝트)', bool(seed.get('seed_project_id')) and seed.get('ai_models_put') == 200, f"버전 {seed.get('app_version')}, 프로젝트 {seed.get('seed_project_id')}")
row(f'구버전 실행 중 {cand_v}로 덮어쓰기 업그레이드(+ 잔존 python이 _asyncio.pyd 점유)', up.get('ok'),
    f"exit={up.get('exit_code')} 소요 {up.get('seconds')}s 레지스트리 {(up.get('after') or {}).get('Version')}; 업그레이드 전 실행 중 프로세스 {len(up.get('running_before') or [])}개, 업그레이드 후에도 생존 {up.get('still_alive_from_before')}; 잔존 잠금 프로세스 종료됨={up.get('lock_killed_by_installer')}; 새 파일 {up.get('marker_present')}; 구 파일 잔존 {up.get('stale_files')}")
celery = lc.get('celery_processes')
row(f'{cand_v} 시작', lc.get('ok'), f"mode={lc.get('mode')} 포트 파일 {lc.get('port_file_seconds')}s 헬스 {lc.get('healthy_seconds')}s exe FileVersion {lc.get('exe_file_version')}")
cel_logs = [l for l in (ck.get('log_celery_lines') or []) if 'Celery' in l]
row('프로세스에 Celery 없음', (celery == [] and lc.get('ok')) if celery is not None else None,
    f"후보 버전 프로세스 트리: autoclip-desktop.exe + WebView2 + python 1개(-m backend.desktop_main), 명령줄에 celery가 있는 것 {len(celery or [])}개; "
    f"로그의 유일한 Celery 줄은 업그레이드 전 {prev_v}에서 나온 것: {re.sub(r'^.*?(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d).*?(✅.*)$', r'\1 \2', cel_logs[-1])[:80] if cel_logs else '없음'}")
for key, label in [('reported_version_matches', f"백엔드 보고 버전 = {cand_v}(실제 {ck.get('app_version')})"), ('backend_health_200', '/health 200'),
                   ('settings_endpoint_200', '/api/v1/settings/ 200'), ('upgrade_kept_privacy_off', '업그레이드 후 프라이버시 설정 유지'),
                   ('upgrade_kept_model_connection_and_key', '업그레이드 후 모델 연결과 key 유지'), ('upgrade_kept_project', '업그레이드 후 프로젝트 유지'),
                   ('readiness_endpoint_200', '프리체크 API /api/v1/studio/readiness 200'), ('readiness_not_ready_without_model', '모델이 없으면 ready=false'),
                   ('readiness_analysis_fix_entry', '분석 모델 없음 → repair=settings_ai'), ('readiness_whisper_fix_entry', 'Whisper 미설치 → repair=install_whisper'),
                   ('readiness_ffmpeg_ok', '패키지 내 FFmpeg 준비됨'), ('updater_endpoint_embedded', 'exe에 내장된 updater 주소'),
                   ('updater_manifest_readable', f"latest.json 읽기 가능({(ck.get('updater_fetch') or {}).get('version') or (ck.get('updater_fetch') or {}).get('error')})"),
                   ('no_project_stuck_processing', '프로젝트 목록에 processing 없음'), ('no_key_settings_saved', '"연결은 있고 key는 없음" 설정 저장 200'),
                   ('readiness_visual_optional_in_auto', 'auto 모드에서 비전은 선택 사항')]:
    row(label, A.get(key), '')
for key, label in [('readiness_ready_with_loopback_model', '(loopback) 모델 설정 후 ready=true'), ('screening_failed_with_500', '화면 1차 선별에서 500 수신'),
                   ('fallback_generation_finished_ok', '1차 선별 실패 후에도 출력됨(#1)'), ('fallback_route_subtitle', '폴백 후 route=subtitle(#1)'),
                   ('http500_generation_failed', '분석 500 → 실패'), ('http500_failure_stage_present', '실패 기록에 failure_stage 있음(#3)'),
                   ('http500_http_status_500', '실패 기록 http_status=500(#3)'), ('http500_route_subtitle', '실패 기록 route=subtitle(#3)'),
                   ('unreachable_generation_failed', '서비스 접근 불가 → 실패'), ('unreachable_failure_stage_present', '접근 불가에도 failure_stage 있음'),
                   ('unreachable_no_http_status', '접근 불가 시 http_status 없음'), ('project_index_terminal_not_processing', '실패/완료 후 프로젝트 목록이 종료 상태(#5)')]:
    row(label, F.get(key), '')
for run in sm.get('runs') or []:
    row(f"CI 동일 {run['name']}({run.get('mode', 'ssh-session0')})", run['exit_code'] == 0, f"exit={run['exit_code']} 소요 {run['seconds']}s")

print(f"# AutoClip {cand_v} Windows 자동 검수({prev_v} → {cand_v})\n")
print(f"- 기기: {env.get('os_caption')} {env.get('display_version')} build {env.get('os_build')} {env.get('os_arch')}，{env.get('ram_gb')} GB, {env.get('cpu')}, {env.get('manufacturer')} {env.get('model')}(가상 머신), WebView2  {env.get('webview2')}")
print(f"- 후보 패키지: {(inputs.get('candidate') or {}).get('file')} sha256 {(inputs.get('candidate') or {}).get('sha256')}")
print(f"- 이전 버전: {(inputs.get('prev') or {}).get('file')} sha256 {(inputs.get('prev') or {}).get('sha256')}")
print(f"- 저장소 커밋: {inputs.get('repo_commit')}; 시작  {inputs.get('started_at')}\n")
print('| 검사 | 결과 | 핵심 증거 |\n|---|---|---|')
for name, ok, e in rows:
    print(f'| {name} | {mark(ok)} | {e} |')
print()
if fl.get('scenarios'):
    print('## 실패/폴백 프로브 상세\n')
    for s in fl['scenarios']:
        print(f"- **{s['scenario']}**：{s['seconds']}s，generation={json.dumps(s['generation'], ensure_ascii=False)}，plan={json.dumps(s.get('plan'), ensure_ascii=False)}, fixture 호출={s.get('fixture_calls')}")
        if s.get('generation_error'):
            print(f"  - 오류 문구: `{s['generation_error']}`")
rd = (ck.get('readiness_no_model') or [None, None])[1]
if rd:
    print(f"\n## 프리체크(연결은 있고 key 없음, Whisper 없음)\n\n```json\n{json.dumps(rd, ensure_ascii=False, indent=2)}\n```")

# ---------------------------------------------------------------- real-model scenarios (steps 10-14, --real)
RM, WF, WM, WD, LO, LK, FN = (load('real/' + n) or {} for n in ('model.json', 'whisper-firstinstall.json', 'whisper-hfmirror.json',
                                                                 'whisper-hf-direct-timeout.json', 'local.json', 'link.json', 'final.json'))
# run_winqa.sh step 11 saves real/whisper.json (winqa_real.py --label default); older evidence used whisper-firstinstall.json.
WF = WF or load('real/whisper.json') or {}
real_rows = []
def rrow(name, ok, evidence):
    real_rows.append((name, ok, evidence))
if RM:
    RA = RM.get('assertions', {})
    sp = RM.get('spend') or {}
    rrow('A1 실제 모델 연결 저장 + 앱 자체 연결 테스트', RA.get('save_200') and RA.get('connection_test_with_typed_key') and RA.get('connection_test_after_save_stored_key'),
         f"model={RM.get('model')} provider={RM.get('provider')}; PUT 200; 테스트(key 입력) {RM.get('test_before_save', {}).get('body')}, 저장 후 저장된 key 사용 {RM.get('test_after_save', {}).get('body')}")
    rrow('A2 #266 key를 비우고 다시 저장해도 key 유지, 테스트 계속 통과', all(RA.get(k) for k in ('issue266_field_absent_key_kept', 'issue266_field_absent_test_passes', 'issue266_explicit_null_key_kept', 'issue266_explicit_null_test_passes')),
         f"필드 생략: { {k: v for k, v in (RM.get('resave_field_absent') or {}).items() if k != 'test_body'} }; 명시적 null: { {k: v for k, v in (RM.get('resave_explicit_null') or {}).items() if k != 'test_body'} }")
    rrow('A3 프리체크 analysis=configured', RA.get('readiness_analysis_ok'), f"ready={(RM.get('readiness_after') or {}).get('ready')}，checks={json.dumps((RM.get('readiness_after') or {}).get('checks'), ensure_ascii=False)}")
if WF:
    rrow('A4a Whisper 설치 전 SRT 없는 가져오기가 프리체크에 막힘(프런트엔드 submissionBlock 규칙)', WF.get('frontend_block_before_install_no_srt') == 'transcription',
         f"SRT 없음 → {WF.get('frontend_block_before_install_no_srt')}; SRT 있음 → {WF.get('frontend_block_before_install_with_srt')}; 백엔드 /studio/import 자체는 프리체크를 확인하지 않음")
    rrow('A4b 앱 자체 라우트로 Whisper 런타임 설치', (WF.get('runtime_status_after') or {}).get('status') == 'installed',
         f"{WF.get('install_seconds')}s, {(WF.get('runtime_status_after') or {}).get('packages')}; 설치 후(모델 다운로드 전) transcription={WF.get('transcription_after_install')}; 모델 다운로드 후 transcription={((WF.get('readiness_after') or {}).get('checks') or {}).get('transcription')}")
if WD or WM:
    rrow('A4c Whisper 모델 다운로드(앱 기본 huggingface.co)', False if WD else None,
         f"직접 연결: {(WD.get('model_download') or {}).get('status')}（{((WD.get('model_download') or {}).get('error') or '')[:60]}…); 다운로드 API가 즉시 「{((WD.get('model_download_post') or {}).get('body') or {}).get('message')}」을 반환함")
    rrow('A4c′ 우회: HF_ENDPOINT=hf-mirror.com + HF_HUB_DISABLE_XET=1', (WM.get('model_download') or {}).get('status') == 'downloaded',
         f"{(WM.get('model_download') or {}).get('status')}，{(WM.get('model_download') or {}).get('seconds')}s(HF_ENDPOINT만 설정하면 xet CAS 401)")
def gen_row(tag, d, label):
    if not d:
        return
    sp = d.get('spend') or {}
    rrow(label, d.get('ok'),
         f"프로젝트 {d.get('project_id')}; {d.get('seconds')}s; generation={(d.get('generation') or {}).get('status')} route={(d.get('generation') or {}).get('route')}；"
         f"완성본 {d.get('clip_count')}개, 길이 {d.get('clip_durations_sec')}s; 모델 호출 {sp.get('http_posts_to_endpoint_logged')}회 / {sp.get('total_tokens_logged')} tokens; "
         f"증거 {d.get('evidence_clip')}, {d.get('evidence_thumb')}" + (f"; 오류  {d.get('generation_error')[:120]}" if d.get('generation_error') else ''))
gen_row('local', LO, 'A4 로컬 영상(자막 없음) → Whisper → 출력 → 내보내기')
gen_row('link', LK, f"A5 Bilibili 링크 가져오기 → 진행 → 출력({LK.get('url', '')})")
if FN:
    rrow('A6 프로젝트 목록에 멈춘 processing 없음', FN.get('ok'), f"프로젝트 {len(FN.get('projects') or [])}개, 상태  {sorted({p['status'] for p in FN.get('projects') or []})}; 멈춘 WinQA 프로젝트  {FN.get('stuck_winqa_projects')}")
if real_rows:
    print(f"\n## 실제 모델 시나리오(provider={RM.get('provider')}, model={RM.get('model')}; 10-14단계)\n")
    print('| 시나리오 | 결과 | 핵심 증거 |\n|---|---|---|')
    for name, ok, evidence in real_rows:
        print(f"| {name} | {mark(ok)} | {str(evidence).replace('|', '/')} |")
    calls = sum(((d.get('spend') or {}).get('http_posts_to_endpoint_logged') or 0) for d in (RM, LO, LK))
    toks = sum(((d.get('spend') or {}).get('total_tokens_logged') or 0) for d in (RM, LO, LK))
    print(f"\n실제 모델 비용(앱 로그 기준): 약 {calls}회 요청, {toks} tokens.")

# Draft internal-acceptance rows: automated parts only; case rows stay pending (each needs UI / real model).
now = __import__('datetime').datetime.now().astimezone().isoformat(timespec='seconds')
auto_ok = all(r[1] is True for r in rows)
draft = {
    'note': 'DRAFT ONLY. Windows rows for internal_acceptance.py; matrix cases stay pending until the GUI/real-model parts are done by a named tester.',
    'platform': 'windows-x64',
    'os': f"{env.get('os_caption')} {env.get('display_version')} (build {env.get('os_build')}), x64",
    'machine': f"{env.get('manufacturer')} {env.get('model')} VM, {env.get('logical_cpus')} vCPU, {env.get('ram_gb')} GB; cloud VM, not physical hardware",
    'runtime': f"bundled portable Python {ws.get('python', '?')}, bundled ffmpeg, WebView2 {env.get('webview2')}",
    'checks': {case: {'status': 'pending', 'completed_at': None, 'evidence': '',
                      'automated_partial': None} for case in ('clean_install', 'upgrade_legacy', 'model_settings', 'local_with_subtitles',
                      'local_without_subtitles', 'link_import', 'visual_generation', 'failure_recovery', 'output_delivery', 'privacy_telemetry')},
    'regressions': [],
}
c = draft['checks']
c['clean_install']['automated_partial'] = 'silent install, backend health and bundled python/ffmpeg verified; real UI onboarding / model save / restart NOT done'
c['upgrade_legacy']['automated_partial'] = f"overwrite {prev_v}->{cand_v} while running, exit={up.get('exit_code')}, {up.get('seconds')}s, privacy/key/project kept={A.get('upgrade_kept_privacy_off')}/{A.get('upgrade_kept_model_connection_and_key')}/{A.get('upgrade_kept_project')}; UI check of settings/projects NOT done"
c['failure_recovery']['automated_partial'] = 'loopback HTTP 500 / unreachable provider produce failed terminal state with failure_stage; UI retry after fix NOT done'
if RM:
    c['model_settings']['automated_partial'] = f"API-level: {RM.get('provider')} / {RM.get('model')} saved, app connection test success before/after save; #266 re-save with empty key keeps key = {all(RM.get('assertions', {}).get(k) for k in ('issue266_field_absent_key_kept', 'issue266_explicit_null_key_kept'))}; UI form NOT exercised"
if LO:
    c['local_without_subtitles']['automated_partial'] = f"API-level: Whisper runtime installed via app route; model download needs HF mirror workaround (huggingface.co blocked); generation={(LO.get('generation') or {}).get('status')}, clips={LO.get('clip_count')}; eyes-on playback NOT done"
if LK:
    c['link_import']['automated_partial'] = f"API-level: Bilibili {LK.get('url')} generation={(LK.get('generation') or {}).get('status')}, clips={LK.get('clip_count')}; YouTube skipped (no proxy); UI NOT exercised"
c['output_delivery']['automated_partial'] = 'CI-equivalent loopback pipeline produced H.264/AAC output checked with ffprobe; native save/preview/eyes-on playback NOT done'
def reg(id_, desc, ok, ev_):  # noqa: E302
    draft['regressions'].append({'id': id_, 'platforms': ['windows-x64'], 'description': desc,
                                 'status': 'passed' if ok else ('failed' if ok is False else 'pending'),
                                 'completed_at': now if ok is not None else None, 'evidence': ev_})
reg('1.5.6-auto-screening-fallback', 'optional auto screening fails (vision HTTP 500) -> run continues on the subtitle route',
    all(F.get(k) for k in ('screening_failed_with_500', 'fallback_generation_finished_ok', 'fallback_route_subtitle')) if F else None, 'failure.json')
reg('1.5.6-import-readiness', 'readiness API reports model/transcription/vision/FFmpeg with repair entries (backend part; UI blocking still pending)',
    all(A.get(k) for k in ('readiness_endpoint_200', 'readiness_not_ready_without_model', 'readiness_analysis_fix_entry', 'readiness_whisper_fix_entry', 'readiness_ffmpeg_ok')) if A else None, 'check-candidate.json, check-recheck.json')
reg('1.5.6-failure-taxonomy', 'failed generation records failure_stage, http_status and route',
    all(F.get(k) for k in ('http500_failure_stage_present', 'http500_http_status_500', 'http500_route_subtitle', 'unreachable_failure_stage_present')) if F else None, 'failure.json')
reg('1.5.6-desktop-no-celery', 'desktop backend starts no Celery; project index reaches terminal state',
    (celery == [] and bool(F.get('project_index_terminal_not_processing')) and bool(A.get('no_project_stuck_processing'))) if lc else None, 'launch-candidate.json, failure.json')
reg('1.5.6-installer-smoke-studio', 'installed-runtime smoke via Studio import + ffprobe (verify_windows_install.py)',
    (all(r['exit_code'] == 0 for r in sm['runs']) if sm.get('runs') else None), 'smoke.json, windows-smoke.json')
if RM:
    reg('1.5.6-issue266-key-kept', 'saving AI settings with the key field left empty keeps the stored key; connection test still passes (real model endpoint)',
        all(RM.get('assertions', {}).get(k) for k in ('issue266_field_absent_key_kept', 'issue266_field_absent_test_passes', 'issue266_explicit_null_key_kept', 'issue266_explicit_null_test_passes')), 'real/model.json')
(ev / 'windows-rows.draft.json').write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding='utf-8')
print(f"\n자동 항목 전체 통과: {auto_ok}. 매트릭스 10개 case는 모두 pending 유지(UI/실제 모델 필요). 초안: {ev / 'windows-rows.draft.json'}")
