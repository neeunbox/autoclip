#!/usr/bin/env bash
# AutoClip Windows 설치 패키지 자동 검수(명령줄 부분). Linux/macOS 기기에서 SSH로 전용 Windows 검수기를 구동한다.
# 사용법은 같은 디렉터리의 README.md를 참고. 호스트, 계정, SSH 신원, 모델 주소, key는 환경 변수/인자에서만 읽으며 저장소에는 기본값을 두지 않는다:
#   ./run_winqa.sh --prev <이전 정식 버전 setup.exe> --candidate <후보 setup.exe> --version X.Y.Z [옵션]
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
HOST="${WINQA_HOST:-}"
USER_="${WINQA_USER:-}"
IDENTITY="${WINQA_SSH_IDENTITY:-}"   # 선택: SSH 개인 키 파일 경로, 설정하지 않으면 ssh-agent / ~/.ssh/config 사용
REPO="${WINQA_REPO:-$(cd "$HERE/../.." && pwd)}"
MODEL_BASE_URL="${WINQA_MODEL_BASE_URL:-}"; MODEL="${WINQA_MODEL:-}"; MODEL_PROVIDER="${WINQA_MODEL_PROVIDER:-dashscope}"
MODEL_API_KEY="${WINQA_MODEL_API_KEY:-${AUTOCLIP_QA_DASHSCOPE_KEY:-}}"
PREV=""; CAND=""; VERSION=""; PREV_VERSION=""
MARKER='resources\backend\services\studio\readiness.py'
UPDATER_URL='https://github.com/zhouxiaoka/autoclip/releases/latest/download/latest.json'
SMOKE=1; WITH_ASR=0; FAILURE=1; OUTDIR=""; FROM=0; TO=99; REAL=0; HF_MIRROR=0; BILI_URL=""; LOCAL_SECONDS=150

usage() { sed -n '2,4p' "$0"; cat <<'U'
  --prev FILE            이전 정식 버전 설치 패키지(먼저 클린 설치한 뒤 덮어쓰기 업그레이드)
  --candidate FILE       이번 후보 설치 패키지
  --version X.Y.Z        후보 버전 번호(설치 후 레지스트리/백엔드 보고가 이와 같아야 함)
  --prev-version X.Y.Z   이전 버전 번호(기본값은 파일 이름에서 추정)
  --marker PATH          후보 버전에만 있는 파일(설치 폴더 기준 상대 경로), 덮어쓰기로 새 파일이 기록되었음을 증명
  --updater-url URL      앱 내 업데이트가 읽는 latest.json
  --no-smoke             CI와 같은 verify_windows_install.py를 실행하지 않음
  --with-asr             verify_sensevoice.py / verify_whisper_recovery.py를 추가로 실행(런타임과 모델을 내려받아 느림)
  --no-failure           실패 이벤트/폴백 프로브를 실행하지 않음
  --out DIR              증거 디렉터리(기본값  ${WINQA_EVIDENCE_ROOT:-/tmp/autoclip-winqa}/evidence-<타임스탬프>, 저장소에 넣지 마세요)
  --from-step N          N단계부터 이어서 실행(0-14, --out으로 원래 증거 디렉터리를 지정해야 하며 이미 끝난 단계는 다시 실행하지 않음)
  --to-step N            N단계까지 실행(그 뒤에도 8/9단계의 수집과 요약은 수행)
  --real                 10-14단계 실제 모델 시나리오 실행(모델 비용이 발생하므로 승인 필요): key는 환경 변수 WINQA_MODEL_API_KEY에서만 읽고 stdin으로만 검수기에 전달
  --model-base-url URL   10단계에서 저장할 모델 API 주소(또는 WINQA_MODEL_BASE_URL)
  --model ID             10단계의 분석 모델(또는 WINQA_MODEL)
  --model-provider NAME  10단계의 제공사(또는 WINQA_MODEL_PROVIDER, 기본값 dashscope)
  --hf-mirror            11단계에서 Whisper 모델을 huggingface.co에서 내려받지 못하면 사용자 수준 HF_ENDPOINT=hf-mirror.com을 임시로 설정하고 앱을 재시작해 다시 시도(우회 방법이며 제품 통과로 치지 않음, 14단계에서 되돌림)
  --bili-url URL         13단계에서 쓸 Bilibili 공개 숏 영상 링크(5분 미만), 지정하지 않으면 건너뜀
  --local-seconds N      12단계 로컬 영상 잘라낼 초 수(기본값 150)
  필수 환경 변수: WINQA_HOST(검수기 주소), WINQA_USER(검수기에서 대화형 데스크톱에 로그인된 Windows 계정)
  선택 환경 변수: WINQA_SSH_IDENTITY, WINQA_REPO(기본값은 이 저장소 루트), WINQA_EVIDENCE_ROOT
U
}
while [ $# -gt 0 ]; do
  case "$1" in
    --prev) PREV="$2"; shift 2;; --candidate) CAND="$2"; shift 2;; --version) VERSION="$2"; shift 2;;
    --prev-version) PREV_VERSION="$2"; shift 2;; --marker) MARKER="$2"; shift 2;; --updater-url) UPDATER_URL="$2"; shift 2;;
    --no-smoke) SMOKE=0; shift;; --with-asr) WITH_ASR=1; shift;; --no-failure) FAILURE=0; shift;; --out) OUTDIR="$2"; shift 2;; --from-step) FROM="$2"; shift 2;; --to-step) TO="$2"; shift 2;; --real) REAL=1; shift;; --hf-mirror) HF_MIRROR=1; shift;; --bili-url) BILI_URL="$2"; shift 2;; --local-seconds) LOCAL_SECONDS="$2"; shift 2;;
    --model-base-url) MODEL_BASE_URL="$2"; shift 2;; --model) MODEL="$2"; shift 2;; --model-provider) MODEL_PROVIDER="$2"; shift 2;;
    -h|--help) usage; exit 0;; *) echo "unknown arg $1"; usage; exit 2;;
  esac
done
[ -f "$PREV" ] && [ -f "$CAND" ] && [ -n "$VERSION" ] || { usage; exit 2; }
[ -n "$HOST" ] && [ -n "$USER_" ] || { echo "환경 변수 WINQA_HOST와 WINQA_USER가 필요합니다"; exit 2; }
[ "$FROM" -gt 0 ] && [ -z "$OUTDIR" ] && { echo "--from-step에는 원래 증거 디렉터리를 가리키는 --out이 필요합니다"; exit 2; }
[ -n "$PREV_VERSION" ] || PREV_VERSION="$(basename "$PREV" | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
TS="$(date +%Y%m%d-%H%M%S)"
OUT="${OUTDIR:-${WINQA_EVIDENCE_ROOT:-${TMPDIR:-/tmp}/autoclip-winqa}/evidence-$TS}"
mkdir -p "$OUT"
LOG="$OUT/run.log"
exec > >(tee -a "$LOG") 2>&1

ID_OPT=(); [ -n "$IDENTITY" ] && ID_OPT=(-i "$IDENTITY")
SSH=(ssh ${ID_OPT[@]+"${ID_OPT[@]}"} -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 "$USER_@$HOST")
SCP=(scp -q ${ID_OPT[@]+"${ID_OPT[@]}"} -o BatchMode=yes -o ConnectTimeout=20)
PS='powershell -NoProfile -ExecutionPolicy Bypass -File'
step() { echo; echo "==== [$(date +%H:%M:%S)] $*"; }
remote() { "${SSH[@]}" "$@"; }
rps() { "${SSH[@]}" 'powershell -NoProfile -ExecutionPolicy Bypass -Command -'; }  # PowerShell 스크립트를 stdin으로 전달해 원격 기본 shell이 $를 확장하지 않게 한다
record() { echo "$1=$2" >> "$OUT/steps.txt"; echo "-> $1: $2"; }  # 이어 쓰기, 재개 시 이전 단계의 결과를 보존
want() { [ "$FROM" -le "$1" ] && [ "$1" -le "$TO" ]; }
pull() { "${SCP[@]}" "$USER_@$HOST:C:/winqa/out/$1" "$OUT/" 2>/dev/null || true; }
pull_all() { "${SCP[@]}" -r "$USER_@$HOST:C:/winqa/out/*" "$OUT/" 2>/dev/null || true; }

step "0. 로컬 준비  prev=$PREV ($PREV_VERSION)  candidate=$CAND ($VERSION)"
PREV_SHA=$(sha256sum "$PREV" | cut -d' ' -f1); CAND_SHA=$(sha256sum "$CAND" | cut -d' ' -f1)
want 0 && printf '{"prev":{"file":"%s","version":"%s","sha256":"%s"},"candidate":{"file":"%s","version":"%s","sha256":"%s"},"repo_commit":"%s","started_at":"%s"}\n' \
  "$(basename "$PREV")" "$PREV_VERSION" "$PREV_SHA" "$(basename "$CAND")" "$VERSION" "$CAND_SHA" \
  "$(git -C "$REPO" rev-parse HEAD 2>/dev/null)" "$(date -Iseconds)" > "$OUT/inputs.json"
cat "$OUT/inputs.json"
remote 'hostname' >/dev/null || { echo "SSH가 연결되지 않습니다(WINQA_HOST / WINQA_USER / WINQA_SSH_IDENTITY 확인)"; exit 3; }

if want 1; then
step "1. 스크립트, 설치 패키지, CI 스모크에 쓰는 저장소 파일 업로드"
remote 'powershell -NoProfile -Command "New-Item -ItemType Directory -Force C:\winqa\ps,C:\winqa\py,C:\winqa\inst,C:\winqa\out,C:\winqa\repo | Out-Null"'
"${SCP[@]}" "$HERE"/ps/*.ps1 "$USER_@$HOST:C:/winqa/ps/"
"${SCP[@]}" "$HERE"/py/*.py "$USER_@$HOST:C:/winqa/py/"
remote_hash() { remote "powershell -NoProfile -Command \"if (Test-Path C:\\winqa\\inst\\$1) { (Get-FileHash C:\\winqa\\inst\\$1).Hash.ToLower() }\"" | tr -d '\r'; }
# copy /b의 조각 목록: C:\winqa\inst\parts-<dst>\p00+... 예전에는 sed "s|^|...\\|"를 썼는데 끝의 \|가 구분자를 이스케이프해 버렸다
# (unterminated s command) 목록이 비어 이어 붙인 뒤 해시가 영원히 맞지 않았다(RC156 Win QA #16). printf는 sed의 이스케이프를 거치지 않는다.
windows_parts() { ls "$1" | while IFS= read -r n; do printf 'C:\\winqa\\inst\\parts-%s\\%s\n' "$2" "$n"; done | paste -sd+; }
upload_installer() { # 이미 기기에 있고 해시가 같으면 다시 올리지 않는다. 아니면 12조각, 3중 병렬, sftp reput으로 이어 올린 뒤 검수기에서 이어 붙인다
  local src="$1" dst="$2" sha="$3"
  if [ "$(remote_hash "$dst")" = "$sha" ]; then echo "$dst already on VM (hash ok)"; return 0; fi
  local tmp="/tmp/winqa-chunks/$dst"; rm -rf "$tmp"; mkdir -p "$tmp"
  split -n 12 -d -a 2 "$src" "$tmp/p"
  # 먼저 검수기에 빈 조각을 만들어 두면 reput이 항상 이미 올린 바이트부터 이어 올릴 수 있다
  rps <<PS
New-Item -ItemType Directory -Force C:\\winqa\\inst\\parts-$dst | Out-Null
foreach (\$n in '$(ls "$tmp" | paste -sd,)'.Split(',')) { \$f = 'C:\\winqa\\inst\\parts-$dst\\' + \$n; if (-not (Test-Path \$f)) { New-Item -ItemType File \$f | Out-Null } }
PS
  export IDENTITY USER_ HOST dst
  ls "$tmp" | xargs -P 3 -I{} bash -c 'for t in 1 2 3 4 5 6; do echo "reput '"$tmp"'/{} /C:/winqa/inst/parts-$dst/{}" | sftp -q ${IDENTITY:+-i "$IDENTITY"} -o BatchMode=yes -o ServerAliveInterval=15 -b - "$USER_@$HOST" >/dev/null && exit 0; sleep 5; done; exit 1'
  local parts; parts=$(windows_parts "$tmp" "$dst")
  remote "cmd /c copy /y /b $parts C:\\winqa\\inst\\$dst"
  [ "$(remote_hash "$dst")" = "$sha" ] || { echo "upload of $dst failed hash check"; exit 4; }
  remote "powershell -NoProfile -Command \"Remove-Item -Recurse -Force C:\\winqa\\inst\\parts-$dst\""
  rm -rf "$tmp"
}
upload_installer "$PREV" prev-setup.exe "$PREV_SHA"
upload_installer "$CAND" candidate-setup.exe "$CAND_SHA"
tar --sort=name --mtime=@0 --owner=0 --group=0 -C "$REPO" -cf /tmp/winqa-repo.tar scripts/verify_windows_install.py scripts/installed_video_acceptance.py \
  scripts/windows_python_crt.py scripts/windows_desktop_crt.py scripts/verify_sensevoice.py scripts/verify_whisper_recovery.py \
  backend/assets/example/source.mp4 backend/assets/example/source.srt
TAR_SHA=$(sha256sum /tmp/winqa-repo.tar | cut -d' ' -f1)
[ "$(remote_hash ../repo.tar)" = "$TAR_SHA" ] || "${SCP[@]}" /tmp/winqa-repo.tar "$USER_@$HOST:C:/winqa/repo.tar"
remote 'tar -xf C:\winqa\repo.tar -C C:\winqa\repo'
fi

if want 2; then
step "2. 구 설치와 사용자 데이터 정리(멱등)"
remote "$PS C:\\winqa\\ps\\clean.ps1" && record clean ok || record clean FAIL
remote "$PS C:\\winqa\\ps\\env.ps1 -PrevInstaller C:\\winqa\\inst\\prev-setup.exe -CandInstaller C:\\winqa\\inst\\candidate-setup.exe"
pull clean.json; pull env.json
fi

if want 3; then
step "3. 이전 정식 버전 클린 설치  $PREV_VERSION 후 대화형 데스크톱에서 시작"
remote "$PS C:\\winqa\\ps\\seed_privacy.ps1"
remote "$PS C:\\winqa\\ps\\install.ps1 -Installer C:\\winqa\\inst\\prev-setup.exe -Label prev -ExpectVersion $PREV_VERSION" && record install_prev ok || record install_prev FAIL
remote "$PS C:\\winqa\\ps\\launch.ps1 -Label prev" && record launch_prev ok || record launch_prev FAIL
remote "$PS C:\\winqa\\ps\\ui_probe.ps1 -Label prev" >/dev/null
remote "$PS C:\\winqa\\ps\\runpy.ps1 C:\\winqa\\py\\winqa_probe.py seed" && record seed_prev ok || record seed_prev FAIL
pull_all
fi

if want 4; then
step "4. 구버전 실행 중 + 잔존 python이 _asyncio.pyd를 점유하는 상황 모사, 후보를 무인 덮어쓰기 설치  $VERSION"
remote "$PS C:\\winqa\\ps\\install.ps1 -Installer C:\\winqa\\inst\\candidate-setup.exe -Label upgrade -ExpectVersion $VERSION -Marker '$MARKER' -LockLeftover -Interactive" && record upgrade ok || record upgrade FAIL
pull install-upgrade.json
fi

if want 5; then
step "5. 후보 버전 시작 후 버전/헬스/Celery/설정/프리체크/업데이트 매니페스트/프로젝트 목록 확인"
remote "$PS C:\\winqa\\ps\\launch.ps1 -Label candidate" && record launch_candidate ok || record launch_candidate FAIL
remote "$PS C:\\winqa\\ps\\ui_probe.ps1 -Label candidate" >/dev/null
remote "$PS C:\\winqa\\ps\\runpy.ps1 C:\\winqa\\py\\winqa_probe.py check --label candidate --expect-version $VERSION --updater-url $UPDATER_URL" && record check_candidate ok || record check_candidate FAIL
fi
if [ "$FAILURE" = 1 ] && want 6; then
  step "6. 실패 이벤트 필드와 프리체크 폴백(로컬 loopback fixture / 닫힌 포트, 비용 없음)"
  remote "$PS C:\\winqa\\ps\\runpy.ps1 C:\\winqa\\py\\winqa_probe.py failure" && record failure_probe ok || record failure_probe FAIL
fi
if want 6; then
remote "$PS C:\\winqa\\ps\\ui_probe.ps1 -Label after-probes" >/dev/null
remote "$PS C:\\winqa\\ps\\stop.ps1 -Label candidate" && record stop_candidate ok || record stop_candidate FAIL
fi
want 6 && pull_all

if [ "$SMOKE" = 1 ] && want 7; then
  step "7. CI와 같은 설치 후 스모크: 내장 Python으로 verify_windows_install.py --launch-desktop 실행"
  A=""; [ "$WITH_ASR" = 1 ] && A="-WithAsr"
  remote "$PS C:\\winqa\\ps\\smoke.ps1 -LaunchDesktop $A" && record smoke ok || record smoke FAIL
  remote "$PS C:\\winqa\\ps\\stop.ps1 -Label smoke" >/dev/null
fi

if [ "$REAL" = 1 ]; then
RP="$PS C:\\winqa\\ps\\runpy.ps1 C:\\winqa\\py\\winqa_real.py"
if want 10; then
  step "10. 실제 모델: 모델 연결 저장 + 연결 테스트 + #266 빈 key 재저장 + 프리체크(key는 stdin으로만)"
  [ -n "$MODEL_API_KEY" ] || { echo "WINQA_MODEL_API_KEY가 없습니다"; exit 2; }
  [ -n "$MODEL_BASE_URL" ] && [ -n "$MODEL" ] || { echo "10단계에는 --model-base-url과 --model이 필요합니다(또는 WINQA_MODEL_BASE_URL / WINQA_MODEL)"; exit 2; }
  "${SCP[@]}" "$HERE/py/winqa_real.py" "$USER_@$HOST:C:/winqa/py/winqa_real.py"
  remote "$PS C:\\winqa\\ps\\launch.ps1 -Label real" && record launch_real ok || record launch_real FAIL
  printf '%s\n' "$MODEL_API_KEY" | remote "$RP model --key-stdin --base-url '$MODEL_BASE_URL' --model '$MODEL' --provider '$MODEL_PROVIDER'" && record real_model ok || record real_model FAIL
fi
if want 11; then
  step "11. Whisper: 설치 전 가져오기가 프리체크에 막히는지 → 앱 자체 설치 라우트 사용 → 모델 다운로드"
  "${SCP[@]}" "$HERE/py/winqa_real.py" "$USER_@$HOST:C:/winqa/py/winqa_real.py"; "${SCP[@]}" "$HERE/ps/hf_mirror.ps1" "$HERE/ps/clean.ps1" "$USER_@$HOST:C:/winqa/ps/"
  if remote "$RP whisper"; then record real_whisper ok; else
    record real_whisper FAIL
    if [ "$HF_MIRROR" = 1 ]; then
      step "11b. 우회: HF_ENDPOINT=https://hf-mirror.com(사용자 수준) → 앱 재시작 → Whisper 모델 다시 다운로드"
      remote "$PS C:\\winqa\\ps\\hf_mirror.ps1 -On"
      remote "$PS C:\\winqa\\ps\\stop.ps1 -Label real-before-hf" >/dev/null
      remote "$PS C:\\winqa\\ps\\launch.ps1 -Label real-hf" && record launch_real_hf ok || record launch_real_hf FAIL
      remote "$RP whisper --label whisper-hfmirror" && record real_whisper_hfmirror ok || record real_whisper_hfmirror FAIL
    fi
  fi
fi
if want 12; then
  step "12. 로컬 영상(자막 없음, ${LOCAL_SECONDS}s) → Whisper 전사 → 실제 모델 출력 → 내보내기 + ffprobe"
  "${SCP[@]}" "$HERE/py/winqa_real.py" "$USER_@$HOST:C:/winqa/py/winqa_real.py"
  remote "$RP local --seconds $LOCAL_SECONDS" && record real_local ok || record real_local FAIL
fi
if want 13 && [ -n "$BILI_URL" ]; then
  step "13. Bilibili 링크 가져오기 → 진행 → 출력   $BILI_URL"
  remote "$RP link --url '$BILI_URL'" && record real_link ok || record real_link FAIL
fi
if want 14; then
  step "14. 홈/프로젝트 목록에 멈춘 processing 없음, 스크린샷, 앱 중지"
  remote "$RP final" && record real_final ok || record real_final FAIL
  remote "$PS C:\\winqa\\ps\\ui_probe.ps1 -Label real" >/dev/null
  remote "$PS C:\\winqa\\ps\\stop.ps1 -Label real" >/dev/null
  remote "$PS C:\\winqa\\ps\\hf_mirror.ps1 -Off" >/dev/null
fi
fi

step "8. 로그 수집(민감 정보 제거)"
remote "powershell -NoProfile -Command \"Remove-Item -Recurse -Force C:\\winqa\\out\\media,C:\\winqa\\out\\real\\media -ErrorAction SilentlyContinue\""
# 예전에는 여기서 `powershell -Command -`로 stdin에서 여러 줄 if 블록을 실행했다. 끝에 빈 줄이 없으면 PowerShell이 실행하지 않는다(stdin 모드의 알려진 동작,
# 가장 가능성 높은 원인). 오류는 catch/2>/dev/null에 삼켜져 app-logs가 비어서 돌아왔다.
# -File로 ps/collect_logs.ps1을 실행하도록 바꿨다(공유 읽기 방식으로 백엔드와 데스크톱 셸 로그를 복사해 app-logs.zip으로 묶고 collect-logs-final.json을 쓴다)
remote "$PS C:\\winqa\\ps\\collect_logs.ps1 -Label final" || echo "WARN: collect_logs.ps1 failed"
pull_all
mkdir -p "$OUT/app-logs"
if [ -f "$OUT/app-logs.zip" ]; then
  python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$OUT/app-logs.zip" "$OUT/app-logs" && rm -f "$OUT/app-logs.zip"
fi
[ -n "$(ls -A "$OUT/app-logs")" ] || echo "WARN: app-logs is empty; see $OUT/collect-logs-final.json"
# 민감 정보 제거: 키, Bearer, 사용자 디렉터리
find "$OUT" -type f \( -name '*.log' -o -name '*.json' -o -name '*.err' -o -name '*.txt' \) -print0 | xargs -0 -r sed -i -E \
  -e 's/(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{6,}/\1sk-***/g' -e 's/(Bearer )[A-Za-z0-9._-]+/\1***/g'
rm -rf "$OUT/media" "$OUT/real/media"
WINQA_MODEL_API_KEY="$MODEL_API_KEY" python3 "$HERE/redact.py" "$OUT"  # 환경 변수의 실제 key로 정확히 치환하고 앱의 마스킹 형태도 지운다

step "9. 요약"
sort -t= -k1,1 -u "$OUT/steps.txt" -o "$OUT/steps.txt" 2>/dev/null || true
python3 "$HERE/summarize.py" "$OUT" | tee "$OUT/summary.md"
grep -q FAIL "$OUT/steps.txt" && exit 1 || exit 0
