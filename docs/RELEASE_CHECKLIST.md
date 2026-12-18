# AutoClip 릴리스 절차

> 2026-09-29부터 모든 릴리스는 이 문서대로 진행합니다. 배경: 9-22부터 9-27까지 6일 동안 5개 버전을 냈고, 매 버전이 실기기 검수 없이 바로 모든 사용자에게 배포되었으며,
> 핫픽스가 또 새 문제를 만들었습니다. 원칙은 **모아서, 검수하고, 먼저 소수에게, 그다음 모두에게**로 바뀌었습니다.
> 먼저 태그 없는 내부 설치 패키지를 빌드하고 두 플랫폼 제품 검수를 마친 뒤, 통과해야 공개 태그를 만듭니다. 빌드와 Release 본문은 `desktop-build.yml`이 자동으로 처리합니다. 2026-10-02부터 [전체 테스트 검수 워크플로](docs/TESTING_ACCEPTANCE.md)에 따라 검증 가능한 증거를 남기며, 정식 전환은 반드시 Release Acceptance를 통과해야 합니다. 체크리스트에 체크한 것만으로는 검수 통과가 아닙니다.

## 0. 먼저 문제 등급 나누기

문제를 발견하면 먼저 등급을 정합니다. 등급에 따라 바로 릴리스할지가 정해집니다.

| 등급 | 어떤 경우 | 처리 방법 |
|---|---|---|
| **S1 우선 핫픽스** | 설치 불가, 실행 불가, 업그레이드 실패, 데이터 손실, 보안 취약점, 흔한 업그레이드 설정이 핵심 진입점을 막거나 주요 흐름이 집중적으로 실패 | 즉시 조사하고 피해를 막은 뒤 최소 패치를 준비합니다(4절 참고). 검수 통과 후 배포하며, 시한이 품질 기준을 대신할 수 없습니다 |
| **S2 이번 주 정기 버전** | 특정 조건에서 어떤 기능이 실패하지만 우회 방법이 있음 | 고쳐서 main에 합치고, 목요일 정기 버전과 함께 배포합니다 |
| **S3 계획에 편성** | 사용 경험 문제, 문구, 드문 경계 상황 | Roadmap에 넣고, 따로 릴리스하지 않습니다 |

대부분의 사용자 피드백은 S2입니다. S2를 S1처럼 처리하면 버전 수가 걷잡을 수 없이 늘어납니다.

## 1. 주기와 버전 번호

- **정기 버전은 주당 최대 1개**이며, 목요일에 버전을 자르는 것을 권장합니다. main에 배포할 것이 없으면 내지 않으며, 버전 수를 채우려고 릴리스하지 않습니다.
- **핫픽스 버전은 S1에만** 냅니다. 주당 1개 제한을 받지 않지만, 그 문제를 고치는 최소 변경만 담습니다.
- 버전 번호: `X.Y.Z+1`은 호환성 수정에 씁니다. 1.5.1, 1.5.2, 1.5.3은 검수를 통과하지 못한 사전 배포로 남깁니다. 다음 후보는 소스에서만 번호를 준비하며, 공개 태그와 정식 배포에는 세션 승인이 필요합니다. 내부 수정이나 반복 빌드로는 공개 버전 번호를 올리지 않습니다. 새 기능은 이후 정기 버전에 따로 넣고, 수정 기간에는 새 기능을 합치지 않습니다.
- 같은 tag는 절대 다시 찍지 않습니다. 문제가 있으면 다음 패치 번호를 씁니다.

## 2. 주중(main에 병합)

- [ ] **CI 전부 녹색 + PR 설명에 「어떻게 검증했는지(怎么验的)」가 적힌** PR만 병합합니다. 외부 PR은 `HANDOFF.md` 3절 원칙대로 처리합니다.
- [ ] 병합하는 PR마다 `CHANGELOG.md`의 `## [未发布]`에 한 줄을 남깁니다. 사용자가 읽을 내용으로 쓰고, 내부 구현은 쓰지 않습니다.
- [ ] 주간 보고(`scripts/weekly_digest.py`)의 자주 나오는 문제는 0절에 따라 등급을 정합니다.

## 3. 정기 버전

### 3.1 버전 자르기 전(수요일)
- [ ] main CI 녹색: `gh run list --branch main --limit 1`
- [ ] `python scripts/bump_version.py --check` 버전 번호 일치
- [ ] 로컬 통합 검사: `python scripts/quality_gate.py --report /absolute/local/evidence/quality.json`; 커밋과 커밋하지 않은 변경을 기록합니다
- [ ] `CHANGELOG.md [未发布]`를 끝까지 읽습니다: 사용자 대상이고, issue / PR과 대응되며, 내부 경로 / 키가 없어야 합니다. 앱 내 업데이트 팝업용으로 간결한 `### 要点`을 따로 씁니다(`#### 中文`과 `#### English`를 포함, 각각 3–5개의 순수 사용자 대상 짧은 항목, 내부 구조/서명 프로토콜/Sentry/CI/PR 번호는 쓰지 않음, `write_updater_manifest.py`가 `latest.json`에 씁니다)
- [ ] 서비스 제공자 실측 등급: PostHog 자격 증명이 있으면 `python scripts/provider_quality_report.py`를 실행해, 최근 14일 기기 단위 성공률과 성공 소요 시간 p50으로 `backend/presets/provider_quality.json`을 대조합니다. 자격 증명이 없으면 스크립트는 HogQL만 출력하며 릴리스를 막지 않습니다

### 3.2 태그 전: 내부 빌드와 두 플랫폼 제품 검수
- [ ] `bump_version.py X.Y.Z --commit`으로 공개 전 후보 버전을 준비하되 **tag는 찍지 않습니다**. 이후 수정도 이 비공개 번호를 계속 씁니다
- [ ] 전체 소스 검사와 PR CI 통과, 전체 커밋 SHA를 고정하고 후보 브랜치를 push합니다
- [ ] 그 브랜치에서 **Desktop Build**(`workflow_dispatch`)를 실행하고 macOS / Windows를 함께 선택합니다. Actions artifacts만 만들고 Release는 만들지 않습니다. 이미 공개된 버전 번호나 기존 태그는 거부됩니다
- [ ] 빌드와 설치/업그레이드 검사 전부 녹색. 두 플랫폼 패키지, 서명, `internal-desktop-provenance`를 내려받아 소스 SHA, run ID, 모든 패키지 해시를 대조합니다
- [ ] `scripts/internal_acceptance.py init`을 실행해 전부 pending인 내부 기록을 만듭니다. 아래 매트릭스와 각 수정을 하나씩 완료하고, 실제 모델, 비용, 환경과 제약을 실제대로 기록합니다
- [ ] 수정이 영향을 준 단언만 다시 실행합니다. 이미 통과했고 영향받지 않은 단언은 [영향 승계 계약](docs/TESTING_ACCEPTANCE.md#영향-범위와-원-실행-증거-승계)에 따라 원래 출처/패키지 해시/실행 시간을 유지하고 현재 재검토 시간을 따로 기록합니다. 독립 gate/증거 브랜치 변경은 고정된 제품을 다시 빌드하지 않습니다
- [ ] pending / failed / skipped 시나리오나 설명되지 않은 주요 흐름 실패가 있으면 내부에서 계속 수정, 재빌드, 재검수하며 **tag를 찍지 않습니다**
- [ ] **검수에서 발견한 문제는 tag 전에 반드시 수정하고 재검증합니다**: 새 내부 패키지에서 원래 재현 단계대로 다시 검수를 통과해야 하며, 「알려진 문제」로 tag에 가져갈 수 없습니다

두 플랫폼 모두 [필수 테스트 매트릭스](docs/TESTING_ACCEPTANCE.md#4-최종-설치-패키지-필수-테스트-매트릭스)를 실행합니다. 아래 기본 항목과 마이그레이션, 자막 없음/시각, 실패 복구, 저장/패키징, 개인정보 모니터링을 포함합니다. 내부 패키지 SHA-256, 전체 커밋, 시스템과 런타임을 기록하고, 민감 정보를 지운 결과는 `docs/internal-builds/COMMIT/internal-acceptance.json`과 요약에 넣으며, 원본 스크린샷/로그는 로컬에 둡니다:

- [ ] **Windows**(다운로드의 약 80%, 생략 불가)
  - [ ] 이전 정식 버전에서 **덮어쓰기 업그레이드**: 설치 중 파일 사용 중 오류가 없고, 실행 후 설정과 프로젝트가 남아 있음
  - [ ] 깨끗한 설치: 실행되고, 설정 페이지에서 모델을 저장할 수 있음
  - [ ] 로컬 영상 가져오기 → 클립 생성 → 미리보기 → 내보내기
  - [ ] YouTube 또는 빌리빌리(B站) 링크 가져오기 → 진행률이 움직임 → 클립 생성
- [ ] **macOS**: 위 네 항목과 같음(공증을 마치기 전까지는 첫 실행 시 여전히 우클릭으로 열어야 함)
- [ ] 이번 버전 CHANGELOG의 모든 수정을 최소 한 대의 기기에서 직접 확인함

#### Windows 실기기가 없을 때(현재 상황)

Windows 검수는 세 층으로 나뉩니다. 앞의 두 층은 반드시 통과해야 하고, 세 번째 층은 화면과 실제 네트워크를 보완합니다.

1. **CI 자동 스모크(필수, tag 빌드에서 자동 실행, 통과하지 않으면 Release가 나오지 않음)**: `desktop-build.yml`의 `smoke-windows-x64`가 깨끗한 windows-latest에서
   이전 정식 버전 설치 → 구버전 `resources\backend`에 오래된 파일 하나, `%APPDATA%\AutoClip`에 사용자 데이터 감시 파일 하나를 둠 → 남은 백엔드가 `_asyncio.pyd`를 점유한 상황을 모의 → 이번 빌드를 무음 덮어쓰기 설치
   (오래된 파일은 반드시 지워지고, 사용자 데이터 감시 파일은 반드시 남아 있어야 함) → 설치 폴더에 들어 있는 Python으로 `scripts/verify_windows_install.py` 실행
   (내장 ffmpeg로 클립 생성, 중국어 파일 이름, yt-dlp가 ffmpeg를 찾음, 데스크톱 백엔드 시작, 출처 보호). 최근 2주 Windows 피드백의 주요 고장 지점을 다루지만,
   **화면은 볼 수 없고**, 실제 링크도 내려받지 않습니다.
2. **Mac의 Windows 가상 머신 또는 승인된 테스터(제품 검수 필수)**: Parallels Desktop / VMware Fusion + Windows 11 ARM(x64 설치 패키지는 ARM판 Windows에서 에뮬레이션으로 실행 가능),
   또는 UTM(무료). 스냅샷을 하나 떠서 「깨끗한 기기」로 쓰고, 릴리스할 때마다 스냅샷을 복원한 뒤 위 네 항목을 진행합니다. 화면, WebView2, 실제 다운로드를 눈으로 볼 수 있는 유일한 곳입니다.
   에뮬레이션 환경의 성능과 일부 드라이버 동작은 실기기와 다르므로, 기록에 「ARM 가상 머신」이라고 적습니다.
   전용 Windows 테스트 VM(예: 클라우드의 Windows Server / Windows 11, SSH 활성화)에서 [`scripts/winqa/`](scripts/winqa/README.md)의 검수 harness(`run_winqa.sh`)를 돌릴 수도 있습니다:
   0–9단계는 비용 없음(환경 → 정리 → 이전 버전 설치 → 데이터 생성 → 실행 중 덮어쓰기 업그레이드 → 인터페이스 검사 → 실패 탐침 → CI와 같은 스모크 → 로그 → 요약);
   10–14단계는 `--real`을 붙여 실제 모델 시나리오를 실행합니다(비용 발생, 승인 필요, key는 stdin으로만 전달, 증거는 자동으로 민감 정보 제거). 수정 후에는 `--from-step/--to-step`으로 영향받은 단계만 다시 실행합니다.
   출력되는 `summary.md` / `windows-rows.draft.json`은 internal_acceptance 행의 증거 출처로 씁니다. 호스트, 계정, key는 환경 변수로만 전달하고 저장소에 쓰지 않습니다.
   화면 항목(WebView2 화면, 설정 페이지, 내보내기)은 여전히 사람이 확인해야 하며, 기록에 「가상 머신」과 시스템 버전을 적습니다.
3. **Pre-release 테스터(권장)**: 승인을 받아 테스터에게 연락하고, 적법한 소재로 필수 테스트 매트릭스에 따라 결과와 패키지 해시를 기록합니다. "잘 된다"는 한마디로는 검수를 대신할 수 없습니다.

2층 증거가 없으면 **NO-GO**를 유지합니다. 관찰 기간을 늘리거나 면책 문구를 써도 Windows 제품 검수를 대신할 수 없으며, 정식 전환하지 않고 모든 사용자에게 배포하지 않습니다.

### 3.3 내부 검수 통과 후: tag 찍기 → Pre-release
- [ ] 사람이 검토한, 민감 정보를 지운 내부 manifest와 요약을 독립 증거 브랜치에 커밋합니다. 검수받은 소스 커밋은 그대로 두며, 보고서를 커밋한다고 빌드 신원이 바뀌면 안 됩니다
- [ ] **Internal Acceptance** 실행: 소스 전체 SHA, 내부 Desktop Build run ID, 커밋한 manifest 경로. 두 플랫폼 모든 시나리오, 수정, 현재 패키지 해시, 새로 실행했거나 영향받은 단언의 새 증거, 원 실행의 영향 승계 증명, 시간과 실명 재검토를 대조합니다. Internal/Release/Promote 모두 같은 감사된 dispatch ref에서 gate를 실행합니다
- [ ] Internal Acceptance가 성공하고 사용자가 이 버전을 승인한 뒤, **검수받은 원래 커밋**에 주석 태그를 만듭니다. 주석에는 반드시 독립된 한 줄 `Internal-Acceptance-Run: RUN_ID`가 있어야 합니다. 검수 후에 다시 bump하거나 수정을 합치지 않습니다
- [ ] 태그를 push합니다. tag의 Desktop Build가 위의 변경 불가 검수 영수증을 대조하며, 없거나 커밋이 맞지 않으면 패키징과 Pre-release를 막습니다
- [ ] exact tag CI, 두 플랫폼 빌드, Windows 설치/업그레이드와 런타임 전부 녹색. **Provider E2E Gate**(mock 필수 통과; tag의 live는 10건을 5곳에 나눔, Environment `provider-e2e`에 key가 있을 때 실행, key가 없으면 보고서에 건너뜀으로 표시; 롤링 창이 성공 기대 표본 20건을 채우지 못하면 한 번의 성공률로 막지 않음) 통과. Release는 Pre-release이며, 모든 DMG / EXE / wheel / ZIP / updater / 서명 / provenance가 갖춰져 있어야 합니다
- [ ] 정식 빌드 패키지 해시와 내부 패키지를 대조합니다. 최종 패키지도 필수 테스트 매트릭스대로 증거를 남겨야 합니다. 재빌드/패키지 교체가 생기면 영향받은 시나리오를 다시 실행하며, 내부 패키지 기록의 시간만 바꿔 최종 패키지 검수로 위장할 수 없습니다

이때 앱 내 업데이트와 공식 사이트는 이 후보를 아직 배포하지 않습니다. Pre-release를 직접 내려받은 사람만 설치할 수 있습니다. 태그 후 대조와 관찰은 두 번째 관문이며, 태그 전 내부 제품 검수를 대신할 수 없습니다.

### 3.4 정식 전환 전 상태 점검(검증되면 바로 전환, 6h/4h 대기를 더 이상 강제하지 않음)
- [ ] Sentry: 현재 버전 빌드 이후 오류 수 / 영향 사용자 수에 새로운 고빈도 오류가 없음
- [ ] 앱 내 피드백(`from-app` issue)에 같은 문제가 몰려 나오지 않음
- [ ] 최종 서명 패키지의 두 플랫폼 실기기 검증에서 S1이 보고되지 않음
- [ ] 두 플랫폼 모두 현재 tag 빌드 완료 후 실제 기기와 최소 1개의 완전한 완료 흐름이 있음. 중복 제거, 버전, 표본 수, 관찰 시간, 제약을 요약에 적으며, 이벤트 0건을 "문제 없음"으로 적을 수 없음
- [ ] *(정식 전환 후 실제 트래픽 감시)*: Latest로 Promote한 뒤 **T+2h**에 Sentry / `from-app`을 빠르게 점검(P0가 있으면 즉시 `halt`)하고, **T+24h / T+48h**에 PostHog 성공률을 되짚어 봅니다. 큰 신기능은 PostHog Feature Flag로 점진 배포합니다

### 3.5 정식 전환: 모든 사용자에게 배포
- [ ] Actions → **Release Acceptance** → tag, 그 tag의 build run ID, 커밋한 민감 정보 제거 검수 manifest 경로. 성공할 때까지 기다립니다
- [ ] Actions → **Promote / Halt Release** → `tag=vX.Y.Z`, `action=promote`, `acceptance_run_id=이전 단계의 성공 run ID`
  → 이 버전이 latest가 되고, 앱 내 업데이트 배포가 시작되며, 공식 사이트도 함께 바뀝니다
- [ ] 성공률 배포 시각: 이 단계의 Promote를 실행한 사람이 해당 버전의 GitHub Release를 열고 `published_at`(UTC, `YYYY-MM-DDTHH:MM:SSZ` 형식)을 복사합니다. PostHog 프로젝트 `450605`의 클립 생성 성공률 대시보드에서, 각 insight 안 `docs/analytics/success_rate.sql`의 해당 버전 매개변수(`{release_1_5_7}` / `{release_1_5_8}` / `{release_1_5_9}`)를 `'YYYY-MM-DD HH:MM:SS'`로 바꿉니다: `T`와 `Z`를 빼고, 날짜와 시간 사이를 공백으로 바꾸고, UTC를 유지하고, 바깥에 작은따옴표를 붙입니다(`version_releases`에서 그 버전 행의 `released_at_text`). 아직 배포 시각을 얻지 못했다면 빈 문자열 `''`을 넣으며, 이 버전의 이벤트는 우선 전부 집계에서 빠집니다. 날짜를 추측하지 말고, 이 시각을 저장소에 다시 쓰지 마세요. 1.5.6 이하는 이 표에 없으므로 채우지 않습니다
- [ ] 고정 글 #96의 버전 번호와 「이번 버전에서 고친 것(这版修了什么)」을 갱신합니다
- [ ] 이번 버전에서 고친 issue: 「vX.Y.Z에서 수정되었습니다. 업그레이드해 주세요」라고 답한 뒤 닫습니다. 중복 issue는 하나의 추적 issue로 합친 뒤 함께 닫습니다
- [ ] `HANDOFF.md` 머리 부분 상태를 맞춥니다

## 4. 핫픽스(S1)

1. **문제가 난 tag**에서 브랜치를 땁니다. 검증되지 않은 변경이 따라오지 않도록 main에서 따지 않습니다:
   ```bash
   git switch -c codex/hotfix-1.5.1 v1.5.0
   ```
2. 이 문제 하나를 고치는 최소 변경만 넣고, 이 문제를 재현하는 회귀 테스트를 하나 추가합니다.
3. hotfix 브랜치에서 review합니다. 소스 검사와 CI가 녹색이 되면 태그 없는 후보를 준비하고, 먼저 3.2에 따라 내부 두 플랫폼 검수와 Internal Acceptance를 마친 뒤 3.3에 따라 검수받은 커밋에 태그를 찍습니다. 필요한 품질/릴리스 관문은 가져오되, 다른 런타임 정리는 섞지 않습니다.
4. 같은 수정 묶음을 **main에 cherry-pick 또는 병합**해서, 다음 정기 버전이 문제를 다시 가져오지 않게 합니다.
5. 3.3 두 플랫폼 기준선과 이번 회귀 + 3.4 정식 전환 전 두 플랫폼 실제 표본 점검 + 3.5 Acceptance와 정식 전환(전환 후 T+2h 감시)을 거칩니다. hotfix도 핵심 시나리오를 건너뛰지 않습니다.

## 5. 나쁜 버전이 이미 모든 사용자에게 배포됐을 때

순서대로 합니다:

1. **피해 차단, 먼저 새 사용자가 더 업그레이드하지 않게 하기**: Actions → **Promote / Halt Release** → `tag=나쁜 버전`, `action=halt`, `fallback_tag=이전의 좋은 버전`.
   나쁜 버전은 Pre-release로 되돌아가고, 좋은 버전이 다시 latest가 되며, 앱 내 업데이트와 공식 사이트도 되돌아갑니다.
2. **알림**: 나쁜 버전의 Release 본문 맨 위와 #96에 「vX.Y.Z에 알려진 문제가 있습니다: …, 업그레이드를 미뤄 주세요 / 이미 업그레이드했다면 vX.Y.Z+1을 기다려 주세요」라고 적습니다.
3. **앞으로 고치고, 되돌리지 않기**: Tauri 업데이터는 이미 업그레이드한 사용자를 다운그레이드하지 않으므로, 4절에 따라 패치 버전을 내서 그들의 문제를 해결할 수밖에 없습니다.
4. **피드백 정리**: 같은 문제의 issue를 하나의 추적 issue로 합치고, 패치 버전이 정식 전환된 뒤 한꺼번에 답하고 닫습니다.
5. **회고 한 줄**: CHANGELOG나 `docs/RELEASE_X_Y.md`에 「이번에 왜 막지 못했는지」를 적고, 해당 테스트나 스모크 검사 항목을 보완해서 같은 종류의 문제가 같은 곳에서 다시 새지 않게 합니다.

## 6. 하지 않는 것

- Pre-release를 건너뛰고 바로 모든 사용자에게 배포하지 않습니다. 핫픽스도 건너뛰지 않습니다.
- 내부 제품 검수를 통과하지 못하면 tag를 찍지 않고, 최종 패키지 검수를 통과하지 못하면 정식 전환하지 않습니다. 내부에서 문제를 발견하면 같은 비공개 후보를 계속 고치며, 버전 번호를 올려서 진행하지 않습니다.
- 같은 이름의 tag를 다시 찍지 않고, 네 곳의 버전 번호를 손으로 고치지 않으며(스크립트 사용), Release 본문을 손으로 쓰지 않습니다(CHANGELOG에서 생성).
- `gh release edit`이나 GitHub 웹 버튼으로 Acceptance를 우회하지 않습니다. promote는 현재 패키지 해시와 빌드를 다시 검사하므로, 옛 기록으로 새 패키지를 통과시킬 수 없습니다.
- 핫픽스 브랜치에는 새 기능을 합치지 않습니다. 버전 자르는 날에도 새 기능을 합치지 않습니다.

## autoclip-mcp 배포

정식 릴리스가 **Promote / Halt Release**(`action=promote`)를 거치면, 워크플로가 GitHub Latest로 정식 전환한 뒤 **해당 `mcp-v<version>` 태그를 자동으로 만들고 `.github/workflows/publish-pypi.yml`을 실행합니다**. PyPI의 `uvx autoclip-mcp`와 데스크톱 버전이 항상 맞도록 하기 위함입니다(`promote`이고 Release가 draft/prerelease가 아닐 때만 실행, `mcp-v<version>`이 이미 있으면 멱등하게 건너뜀). 따로 다시 배포해야 하면(예: `.post1`) `mcp-v<version>`을 손으로 push할 수 있습니다. 이 태그는 `pypi` environment를 거치며, `mcp-v*`에서만 배포할 수 있습니다. Desktop Build와 릴리스 워크플로의 tag 필터는 `v*`로, `v`로 시작하는 태그만 맞고 `mcp-v*`는 맞지 않습니다. 따라서 데스크톱 `v*` 태그는 PyPI로 배포되지 않으며, 그 워크플로들에서 `mcp-v*`를 따로 제외할 필요도 없습니다.

PyPI 버전은 제품 버전의 post 릴리스일 수 있습니다(제품 `1.5.7`, 패키지 `1.5.7.post1`). 데스크톱 버전 번호는 따라 바꾸지 않아도 됩니다. `README.md`에 `<!-- mcp-name: io.github.zhouxiaoka/autoclip-mcp -->`가 있어야 하며, 루트 `server.json`의 `name`과 같아야 합니다. PyPI에 올린 뒤 관리자가 자기 컴퓨터에서 `mcp-publisher login github`(GitHub 기기 로그인)과 `mcp-publisher publish`를 실행합니다. CI는 `mcp-publisher`를 실행하지 않습니다.

## 관련 파일

| 용도 | 위치 |
|---|---|
| 버전 번호 통일 + CHANGELOG 롤링 | `scripts/bump_version.py` |
| 소스 품질 통합 진입점 | `scripts/quality_gate.py`, `.github/workflows/ci.yml` |
| 전체 시나리오, 증거와 책임 | `docs/TESTING_ACCEPTANCE.md`, `AGENTS.md` |
| 검수 검증 + Actions 증거 | `scripts/release_acceptance.py`, `.github/workflows/release-acceptance.yml` |
| Release 본문 생성 | `scripts/release_notes.py`(`desktop-build.yml`의 `release` job이 호출) |
| 태그 전 제품 검수 | `scripts/internal_acceptance.py`, `.github/workflows/internal-acceptance.yml`; 성공 영수증이 커밋과 내부 패키지 해시에 묶임 |
| 빌드 및 Pre-release 배포 | `.github/workflows/desktop-build.yml`(tag `v*`로 실행; `workflow_dispatch`는 플랫폼 하나만 골라 시험 빌드 가능, 배포하지 않음) |
| autoclip-mcp를 PyPI에 배포 | `.github/workflows/publish-pypi.yml`(`promote-release.yml`이 정식 전환 때 자동으로 `mcp-v*`를 찍고 실행, `mcp-v*`를 손으로 push할 수도 있음, `pypi` environment 사용) |
| 정식 전환 / 철회 | `.github/workflows/promote-release.yml` |
| 앱 내 업데이트 주소 | `src-tauri/tauri.conf.json` → `plugins.updater.endpoints`(`releases/latest/download/latest.json`) |
| 패키징 스크립트 | `scripts/build_macos_arm.sh`, `scripts/build_windows_x64.sh` |
| 주간 피드백 보고 | `scripts/weekly_digest.py` |
| 현재 상태 / 할 일 | `HANDOFF.md` |
| 클립 생성 성공률 배포 시각 하한 | `docs/analytics/success_rate.sql`의 `{release_1_5_7}` / `{release_1_5_8}` / `{release_1_5_9}`. Promote한 사람이 GitHub Release `published_at`(UTC)을 PostHog insight에 넣고, 저장소에 다시 쓰지 않음 |
