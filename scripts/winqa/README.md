# Windows 설치 패키지 자동 검수 harness(명령줄 부분)

Linux/macOS 컴퓨터에서 SSH로 **전용** Windows 검수 컴퓨터(실기기나 가상 머신 모두 가능, 예: Windows Server 2025 / Windows 11)를 움직여,
[docs/RELEASE_CHECKLIST.md](../../docs/RELEASE_CHECKLIST.md) 3.2 "Windows"에서 **명령으로 검증할 수 있는** 부분을 한 번 돌리고 증거 폴더를 남깁니다.
방식은 `.github/workflows/desktop-build.yml`의 `smoke-windows-x64` / `scripts/windows_upgrade_smoke.ps1`과 같고,
차이는 실제 Windows 컴퓨터, 실제 대화형 데스크톱에서 실행한 앱이며, 이전 버전이 정말로 실행 중이라는 점입니다(남은 프로세스를 흉내 내는 것만이 아님).

> 저장소에는 호스트, 계정, 비밀번호, SSH 개인 키, 모델 주소, API key를 하나도 두지 않습니다. 모두 환경 변수 / 인자에서 읽습니다.
> 증거 폴더는 기본적으로 저장소 밖에 씁니다. 원본 증거(스크린샷, 로그, JSON)는 커밋하지 말고, 사람이 검토하고 민감 정보를 지운 요약만 커밋합니다.

## 전제

- 검수 컴퓨터에 OpenSSH Server가 켜져 있고 당신의 공개 키가 그 계정에 등록돼 있습니다. SSH는 키로 로그인합니다(`BatchMode=yes`, 비밀번호를 묻지 않음).
- 검수 컴퓨터에서 `WINQA_USER`가 **로그인된 대화형 데스크톱**을 갖고 있어야 합니다(RDP 창을 열어 두면 됨, 로그아웃하지 않음). 로그인한 사람이 없으면 스크립트는 session 0에서 바로 실행으로 물러나며,
  결과에 `mode=direct-session0`이 찍히고 화면 관련 결론은 성립하지 않습니다.
- 저장소 checkout은 후보 패키지와 같은 커밋이어야 합니다(기본값은 이 저장소 루트. CI 스모크 스크립트와 예시 소재를 여기서 검수 컴퓨터로 복사).
- **매번 실행할 때 먼저 AutoClip을 제거하고 사용자 데이터를 지웁니다**(`%APPDATA%\AutoClip`, `%LOCALAPPDATA%\com.autoclip.desktop`, 설치 폴더, 임시 스모크 폴더).
  그러니 검수 컴퓨터에 다른 것을 두지 않습니다.

## 환경 변수

| 변수 | 필수 | 설명 |
|---|---|---|
| `WINQA_HOST` | 예 | 검수 컴퓨터 주소(IP 또는 호스트 이름) |
| `WINQA_USER` | 예 | 검수 컴퓨터 Windows 계정(대화형 데스크톱에 로그인돼 있어야 함) |
| `WINQA_SSH_IDENTITY` | 아니요 | SSH 개인 키 **파일 경로**. 없으면 ssh-agent / `~/.ssh/config` 사용 |
| `WINQA_REPO` | 아니요 | 저장소 checkout, 기본값은 이 저장소 루트 |
| `WINQA_EVIDENCE_ROOT` | 아니요 | 증거 루트 폴더, 기본값 `${TMPDIR:-/tmp}/autoclip-winqa` |
| `WINQA_MODEL_API_KEY` | `--real`일 때 | 실제 모델 key. ssh stdin으로만 검수 컴퓨터의 Python에 넘기며 명령줄에 넣거나 디스크에 쓰지 않음. 증거는 `redact.py`가 정확히 가림 |
| `WINQA_MODEL_BASE_URL` / `WINQA_MODEL` / `WINQA_MODEL_PROVIDER` | `--real`일 때 | 10단계에서 저장하는 모델 인터페이스, 모델 이름, 제공자(`--model-base-url` / `--model` / `--model-provider`로도 가능) |

## 실행 방법

```bash
export WINQA_HOST=<검수 컴퓨터 주소> WINQA_USER=<Windows 계정>
scripts/winqa/run_winqa.sh \
  --prev      /path/AutoClip.Desktop_<이전 정식 버전>_x64-setup.exe \
  --candidate "/path/AutoClip Desktop_<후보>_x64-setup.exe" \
  --version   <후보 버전 번호>
# 선택: --prev-version X.Y.Z  --marker 'resources\backend\...'(새 버전에만 있는 파일)
#       --with-asr  --no-smoke  --no-failure  --out DIR
# 이어서 실행: --out <기존 증거 폴더> --from-step N [--to-step M]
```

실제 모델 시나리오(10–14단계)는 **모델 비용이 생기므로** 릴리스 책임자의 승인을 받은 뒤 돌립니다:

```bash
read -rs WINQA_MODEL_API_KEY && export WINQA_MODEL_API_KEY   # shell 기록에 남기지 않음
scripts/winqa/run_winqa.sh ... --real --model-base-url <인터페이스 주소> --model <모델> [--model-provider dashscope] \
  [--bili-url <빌리빌리 공개 짧은 영상>] [--hf-mirror] --from-step 10 --to-step 14
```

설치 패키지는 해시로 비교하며, 검수 컴퓨터 `C:\winqa\inst`에 이미 있고 해시가 같으면 다시 보내지 않습니다. 네트워크가 나쁘면 12조각으로 나눠 `sftp reput`으로 이어서 보냅니다.

## 단계와 증거

| 단계 | 내용 | 증거 파일 |
|---|---|---|
| 0–1 | 로컬 준비, 스크립트 / 설치 패키지 / CI 스모크에 쓰는 저장소 파일 업로드 | `inputs.json` |
| 2 | 환경(시스템 버전, WebView2, 가상화, 패키지 해시) + 멱등 정리 | `env.json` `clean.json` |
| 3 | 이전 버전을 깨끗이 설치하고 대화형 데스크톱에서 실행, 데이터 만들기(충돌 보고 끄기, 가짜 key 연결, 20초 프로젝트) | `install-prev.json` `launch-prev.json` `seed.json` |
| 4 | 이전 버전 **실행 중** + 남은 python이 `_asyncio.pyd`를 잡은 상태에서, 사용자 세션에서 후보를 조용히 덮어 설치 | `install-upgrade.json` |
| 5 | 후보 실행. `/health` 버전, 설정, 업그레이드 뒤 데이터 유지, 사전 점검, updater 목록, Celery 없음 | `launch-candidate.json` `check-candidate.json` |
| 6 | 실패/폴백 탐침(loopback 가짜 모델, 비용 0): 1차 선별 500이면 자막 경로로 폴백, 분석 전부 500이면 `failure_stage`/`http_status`/`route` 포함, 연결 안 되는 포트 | `failure.json` |
| 7 | CI와 같은 스모크: 패키지 안 Python으로 `scripts/verify_windows_install.py --launch-desktop` 실행 | `smoke.json` `windows-smoke.json` |
| 8 | 앱 로그 수집(`ps/collect_logs.ps1`: 백엔드와 데스크톱 셸 로그) 후 민감 정보 가림 | `app-logs/`, `collect-logs-final.json` |
| 9 | 요약 | `summary.md` `windows-rows.draft.json` |
| 10–14(`--real`) | 실제 모델 연결 + #266; Whisper 설치/모델 다운로드; 로컬 자막 없는 영상으로 영상 만들기; 빌리빌리 링크 가져오기; 프로젝트 목록 최종 상태 | `real/*.json` |

`windows-rows.draft.json`은 `scripts/internal_acceptance.py`의 행 형식으로 만듭니다. 자동 항목은 정말 통과했을 때만 passed로 쓰고, 화면 항목은 pending으로 둡니다.
`summarize.py`의 회귀 행 id는 버전을 따르며, 버전마다 그 버전의 CHANGELOG에 맞춰 조정합니다.

## 아직 사람 / 화면이 필요한 부분

스크립트가 passed를 줄 **수 없는** 것: 첫 안내와 설정 화면의 실제 저장/재시작, 실제 모델로 영상을 만든 뒤 미리보기와 기본 저장 내보내기(처음/중간/끝을 직접 확인), 
가져오기 화면의 차단과 복구 진입점 화면 표시, YouTube(검수 컴퓨터에 프록시 필요), 시각 생성, 실패 뒤 화면의 재시도 진입점, 개인정보 모니터링(validation 빌드 필요),
첫 화면 카드 상태. VM에서 화면이 없는 항목(WebView2 화면)은 사람이 스크린샷을 보고 확인하며, 기록에 "가상 머신"과 시스템 버전을 적습니다.

## 파일

- `run_winqa.sh`: 진입점(제어 컴퓨터에서 실행).
- `ps/*.ps1`: 검수 컴퓨터 `C:\winqa\ps`에 업로드. ASCII만 씁니다(Windows PowerShell 5.1은 BOM 없는 파일을 ANSI로 읽음).
  `common.ps1`의 `Start-Interactive`는 일회용 예약 작업(`LogonType Interactive`)으로 로그인된 사용자의 데스크톱에서 앱을 실행합니다.
- `py/winqa_probe.py`: `seed` / `check` / `failure`, 패키지 안 Python으로 실행하며 127.0.0.1만 호출합니다.
- `py/winqa_real.py`: `model` / `whisper` / `local` / `link` / `final` 실제 시나리오. key는 stdin에서만 읽습니다.
- `summarize.py`: 증거 폴더 → `summary.md` + `windows-rows.draft.json`.
- `redact.py`: `WINQA_MODEL_API_KEY` 기준으로 증거 속 key와 앱이 가린 형태를 정확히 바꿉니다.
