# 테스트와 릴리스 검수 워크플로

책임자: 구현자는 재현, 수정, 소스 검사를 맡고, 검수자는 최종 설치 패키지와 시나리오 기록을 맡으며, 릴리스 책임자는 증거를 대조한 뒤 정식 전환합니다. 개인 개발이라면 한 사람이 모두 맡을 수 있지만, 세 단계마다 증거를 따로 남기며 앞 단계로 뒤 단계를 대신할 수 없습니다.

## 1. 이번 회고와 검수 원칙

1.5.0에서 네 가지 빈틈이 드러났습니다. 옛 설정의 선택형 표지가 모델 설정 전체를 막았고, 재시도 인터셉터가 예산을 초기화해 한 번의 장애가 지속적인 요청으로 번질 수 있었으며, 클립 생성 실패 코드가 저장과 통계 경로를 끝까지 타지 않았고, 자동 클립 생성은 이미 출시됐는데 옛 대시보드 쿼리는 여전히 수동 흐름만 다뤘습니다. 기존 단위 테스트와 빌드는 이런 경계를 충분히 다루지 못했습니다. 백엔드 범용 lint도 실패해도 계속 진행하도록 설정되어 있어, 정의되지 않은 변수가 코드에 오래 남을 수 있었습니다.

이 절차는 사용자가 끝낼 수 있는 작업을 검수 단위로 삼습니다. 녹색 CI는 소스 검사 증거이고, 성공적인 실행은 설치 증거이며, 전체 경로를 거친 재생 가능한 파일이 전달 증거입니다. 모의 제공자는 프로토콜과 복구를, 실제 제공자는 서비스 호환성과 콘텐츠 결과를 검증하며, 각각 따로 기록합니다.

먼저 태그 없는 내부 설치 패키지의 제품 검수를 마친 뒤 공개 후보를 만듭니다. 내부에서 결함을 발견하면 같은 비공개 번호로 계속 고칩니다. Internal Acceptance의 변경 불가 영수증은 소스 SHA와 패키지 해시에 묶이며, tag 빌드에 영수증이 없거나 소스가 맞지 않으면 막힙니다. 태그 후 최종 패키지 검수와 관찰은 그대로 유지합니다. 원격 main은 이미 소스 계약, 백엔드, 프런트엔드, 두 가지 Docker 경로, Windows IOCP, Windows 미디어 회귀 등 일곱 가지 검사를 요구하며, 관리자도 똑같이 적용받습니다. main 강제 push와 삭제는 금지입니다. GitHub의 정식 전환 버튼을 손으로 누르면 여전히 릴리스 워크플로를 우회할 수 있으므로, 릴리스 책임자와 저장소 에이전트는 반드시 최종 설치 패키지 검수 요구를 따라야 합니다.

## 2. 문제에서 수정까지

| 단계 | 필수 작업 | 완료 증거 |
|---|---|---|
| 등급, 위치 파악 | 최신 버전/플랫폼/빌드, 피드백, Sentry 스택, PostHog 분모와 최종 상태; 모르는 것과 근본 원인을 구분 | 문제와 재현 조건; 원본 운영 자료는 로컬에만 보관 |
| 재현 | 임시 데이터 폴더에서 발생 조건을 만듦; 실제 키/사용자 소재 사용을 피함 | 수정 전 회귀 실패, 또는 실제 설치 패키지에서 명확히 재현 |
| 수정 | 최소 수정; 인접한 실패 경로 확인; 사용자가 복구 가능; 옛 데이터 보존 | 수정 후 같은 케이스 통과, 관련 회귀 통과 |
| 소스 검수 | 전체 통합 검사; diff review; 8개 언어 문구/이벤트 계약/CHANGELOG 갱신 | 명령, 커밋, 커밋하지 않은 변경, 검사 결과 |
| 내부 설치 패키지 | 태그 없는 브랜치의 Desktop Build; 두 플랫폼 빌드, 서명, 설치/업그레이드, 내장 런타임 검사 | 성공한 build run; 두 플랫폼 Actions artifacts + internal provenance |
| 태그 전 제품 검수 | 아래 표의 모든 필수 시나리오; 릴리스 변경마다 대응하는 결과; 실패하면 내부에서 계속 수정 | 커밋/패키지 해시와 맞는 기록; Internal Acceptance 성공 run |
| 공개 후보와 최종 패키지 검수 | 검수받은 소스만 태그 가능; exact tag CI; 최종 패키지 대조와 영향받은 시나리오 재검증 | tag 안의 내부 검수 run; 완전한 Release assets와 최종 증거 |
| 관찰, 정식 전환 | 표본이 있는 Pre-release 관찰; 막는 문제 없음 확인; 실명 재검토 | Release Acceptance 성공 run; 정식 전환 후 운영 환경 점검 |

고위험 수정에는 설정 마이그레이션, API 재시도, 모델 라우팅, 작업 상태, 데이터베이스, 런타임 설치, 파일 저장, 모니터링이 포함됩니다. review는 실제 호출하는 곳까지 따라가서 성공, 실패, 복구, 데이터 보존을 다뤄야 합니다. 일반 문구/스타일 변경은 영향 범위에 맞게 검사하며, 되돌릴 수 있는 작은 변경마다 단위 테스트를 쌓을 필요는 없습니다.

## 3. 소스 검사: 진입점 하나

격리된 checkout에서 `requirements.txt`와 `requirements-test.txt`(Ruff / NumPy 테스트 의존성 고정), 프런트엔드 `npm ci`와 진단 서비스 `npm ci --prefix packaging/services/diagnostics-api`를 설치합니다(서비스 SQL 회귀는 Node 22.22+ 내장 SQLite 사용; 필수 설치: 백엔드 테스트 `test_success_rate.py`가 node와 `frontend/node_modules/typescript`를 호출하므로, 없으면 바로 실패하며 skip되지 않음). 미디어 테스트에는 ffmpeg/ffprobe와 중국어 글꼴이 필요합니다. 그다음 실행합니다:

```bash
python scripts/quality_gate.py --report /absolute/local/evidence/quality.json
```

개발 중에는 `--group contracts`, `--group backend`, `--group frontend`를 붙여 부분 검증할 수 있습니다. 릴리스에는 모든 그룹을 실행해야 하고, 대상 tag의 CI도 한 번 더 돌려야 합니다. 로컬 Python 버전과 릴리스용 portable Python이 다르면 각각 기록합니다.

| 그룹 | 자동 차단 항목 |
|---|---|
| contracts | 버전 일치, 8개 언어 README/링크, 릴리스 검수 검증기의 음성 사례 회귀, 검토 차수 파일 이름과 주석, 목록 밖의 오류 코드 |
| backend | 미디어 테스트 의존성 준비, Python 정확성 lint(E9/F63/F7/F82), 모든 백엔드 pytest, 오프라인 편집 품질 제약 |
| frontend | ESLint, TypeScript, 모든 프런트엔드 테스트, 운영 빌드(테스트 중 sourcemap 업로드 금지) |
| diagnostics | 진단 Worker 타입 검사, 운영 D1 SQL 트랜잭션/롤백, 생성 응답 유실 정리와 새로고침 프로토콜 회귀(클라우드 호출 없음) |
| CI 추가 항목 | Windows IOCP/프로세스 트리/데스크톱 컴파일, 실제 YuNet 동시 검출과 SenseVoice 상태 파일, wheel 설치 후 구도/글꼴, 소스 시작과 정지, Docker 운영/개발 경로 |

runner는 임시 데이터베이스, 설정, 로그, 개인정보 끔 파일을 만들고, 물려받은 제공자 자격 증명과 모니터링 DSN/공개 수집 key를 비우며, Redis 주소를 격리합니다. 테스트는 mock이나 로컬 프로토콜 fixture를 써야 하며, 유료 모델 호출은 금지입니다. 실제 모델 호출은 제품 검수로 옮기고, 소재, 제공자, 모델, 비용 예산을 먼저 정합니다. runner는 실패 상태를 유지하며, 이후 성공으로 덮어쓰지 않습니다. 의존성이 없어도 실패로 칩니다. 종료 코드가 0이 아니면 통과라고 할 수 없습니다.

외부 Upload-Post HTTP 탐지는 기본으로 건너뜁니다(잘못된 key의 읽기 전용 응답만 확인, 게시하지 않음). 필요하면 `AUTOCLIP_LIVE_NETWORK_TESTS=1`로 따로 실행하고 네트워크 결과를 기록합니다. 소스 관문은 이 탐지를 항상 끄고 loopback 테스트를 씁니다. Windows IOCP의 다른 플랫폼 skip은 Windows job이 보완 검증하며, 통과로 볼 수 없습니다. runner는 이번 pytest의 JUnit 결과를 읽어 이 두 가지 건너뜀만 허용합니다. NumPy, OpenCV, ffmpeg, 글꼴 등이 없어 다른 케이스가 건너뛰어지면 전체 검사가 실패합니다. OpenCV는 테스트 의존성에만 들어가며, 실제 YuNet 회귀는 예시 인물과 빈 화면을 번갈아 검출합니다. 공유 검출기가 동시 실행 때 서로 다른 소재의 결과를 섞은 적이 있으므로, mock으로 이 회귀를 대신할 수 없습니다.

현재 범용 Ruff의 포맷/사용하지 않는 import 등 기존 문제는 여전히 advisory로 보고합니다. 실행 오류를 일으키는 정확성 규칙은 따로 차단합니다. 기존 스타일 문제는 나눠서 커밋하며, 긴급 패치에 대규모 정리를 섞지 않습니다.

macOS에는 Windows Job Object / Linux PDEATHSIG에 해당하는 부모 프로세스 강제 종료 제약이 없어, 기존 `test_pip_dies_when_backend_is_killed_hard`가 이 플랫폼에서 명시적으로 건너뛰는 것은 이 기능이 통과했다는 뜻이 아닙니다. 소스 gate는 같은 차수의 `test_pip_child_guard`에서 SIGTERM, 능동 취소, 정상 종료 정리 세 항목이 모두 실행되어 통과했을 때만, 이 항목과 Windows 요약 모듈이 import하는 같은 이름의 케이스를 건너뛰도록 허용합니다. 의존성 누락, 다른 이유, 대체 정리 증거가 없거나 실패하면 여전히 차단합니다. Windows/Linux의 강제 종료 회귀는 실제로 실행해야 하며, 두 플랫폼 설치 패키지 검수 요구는 그대로입니다.

로컬 미리보기 회귀에는 실제 Chrome 경로가 필요합니다(macOS는 `CHROME_BIN=/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`으로 설정 가능). wheel 설치 테스트는 POSIX에서 `python -m venv`와 같은 심볼릭 링크 인터프리터를 써서, 이동 가능한 인터프리터를 복사한 뒤 동적 라이브러리를 잃는 일을 피합니다. 그래도 소스 트리 밖에서 실제로 wheel을 설치하고 리소스를 불러와야 합니다. 손상된 오디오 fixture는 먼저 정상 MP4로 감싼 다음, 오디오 패킷 위치에 따라 끝부분 payload를 손상시켜, 컨테이너는 읽을 수 있게 두고 제품의 전체 파일 디코딩 검사가 실제로 발동하게 합니다.

Desktop Build는 통합 소스 CI 외에도 Windows Whisper 복구/실제 오프라인 전사, 그리고 세 플랫폼 SenseVoice 실제 설치, 모델 다운로드, 오프라인 전사를 통과해야 합니다. 원래 이 두 워크플로는 PR 경로에서만 실행되어 tag가 검증된 것으로 볼 수 없었습니다. 지금은 빌드의 의존성으로 재사용하며, 검증기가 대상 빌드 안의 실제 job을 대조합니다. 개발용 Python에서의 실제 전사도 최종 설치 패키지 제품 매트릭스로 보완 검증해야 합니다.

릴리스는 [서비스 제공자 엔드투엔드 관문](PROVIDER_E2E_GATE.md)도 통과해야 합니다: `desktop-build.yml`이 `candidate-gate` 다음에 `provider-e2e-gate.yml`을 호출하고, Release Acceptance는 `provider-e2e`를 required job으로 둡니다. Linux 화면 없는 백엔드로 고정 소재를 돌립니다. 로컬 mock(429 / 503 / 연결 끊김 / 백엔드 종료 포함)은 필수 통과 항목이며, 성공해야 할 회차의 ≥95%가 성공해야 합니다. PR / 브랜치 push는 mock만 돌리고 실제 제공자를 호출하지 않습니다. 야간에는 DeepSeek + Gemini의 2–3건만 돌립니다. 사전 배포 tag는 10건을 5곳에 나눕니다(곳마다 2건, ISO 주 단위로 순환). 실제 제공자는 Environment `provider-e2e`에 key가 있을 때만 실행합니다. `*_MODEL`이 없으면 `matrix.py`의 live 기본 모델을 쓰며, 제품 카탈로그 `backend/presets/provider_presets.json`은 live 기본 모델을 덮어쓰지 않습니다(Gemini는 `gemini-3.5-flash-lite`, 채팅 주소에 `/openai` 추가; DashScope는 `qwen-plus`). key가 설정되지 않았으면 건너뛰고 요약에 표시하며, 그 때문에 실패하지 않습니다. Live 판정은 fail-closed입니다: 어느 제공자라도 실패하거나, 보고서가 없거나/비었거나/해석할 수 없거나, 건수가 계획 매트릭스보다 적으면 반드시 빨간색입니다. 롤링 창(최근 5회, 20건을 채운 뒤 ≥95%)은 추가 관문이며, 표본이 부족할 때 이번 실패를 녹색으로 판정할 수 없습니다. 막아야 할 조합은 시작 전에 100% 막아야 하며 `billable_calls_before_failure = 0`이어야 합니다. 월 예상 비용 상한은 ¥300이고, 넘으면 live를 건너뛰고 경고합니다. 장애 주입의 기대 유형은 `UpstreamErrorType`을 씁니다([성공률 공유 계약](SUCCESS_RATE_CONTRACT.md) 참고). **fail-closed는 대조를 마쳤습니다. 88API 관문 주소는 `https://api.88api.ai/v1`, 기본값은 `deepseek-v4-flash`입니다. 단일 탐침은 통과했지만, 전체 릴리스는 여전히 계층별 live를 거쳐야 하며 이 탐침 하나만으로 통과시키지 마세요.** 이것으로 두 플랫폼 설치 패키지 실기기 검수를 대신할 수 없습니다.

최종 사용자가 선택형 ASR을 위해 컴파일 도구를 설치해서는 안 됩니다. Python 3.13에서는 editdistance의 상위 wheel이 없는데, 개발 CI는 자체 컴파일러가 있어 설치 패키지 실패를 가린 적이 있습니다. 데스크톱 빌드는 이제 같은 portable Python으로 네이티브 wheel을 미리 컴파일하고, 오프라인으로 설치해 불러오며, backend와 함께 제공합니다. 두 플랫폼의 설치 패키지 단계에서는 실제 SenseVoice 준비, 모델 다운로드, 오프라인 전사도 실행해, 소스 환경에서만 되는 일을 막습니다. 모델 네트워크 다운로드 실패는 여전히 빨간불이며, wheel 검사로 전체 준비를 대신하지 않습니다.

## 4. 최종 설치 패키지 필수 테스트 매트릭스

아래는 **Windows x64, macOS arm64 모두 필수 테스트**입니다. Windows ARM 가상 머신에서 x64 패키지를 돌리면 에뮬레이션임을 분명히 기록하며, 네이티브 x64 실기기라고 적을 수 없습니다. CI의 Windows 설치 스크립트는 내장 런타임과 프로토콜 증거를 보완하지만, 실제 데스크톱 UI와 실제 모델 검수는 여전히 필요합니다. 쓸 수 있는 Windows 환경이 없으면 NO-GO를 유지하고, 먼저 환경을 마련하거나 승인된 테스터의 증거를 받습니다.

| case ID | 시나리오와 통과 기준 |
|---|---|
| clean_install | 깨끗한 설치; 실제 UI를 엶; 첫 안내, 모델 설정, 종료/재시작 정상; 패키지 안 Python/ffmpeg 사용 |
| upgrade_legacy | 이전 정식 버전과 이번에 영향받은 버전에서 덮어쓰기 업그레이드; 옛 프로젝트/키 유지; 잘못된 표지, 설정되지 않은 선택 구성 요소가 모델 설정을 막지 않음; SQLite 점유에서 복구 가능; 옛 백엔드 종료 |
| model_settings | 분석/시각/ASR/표지를 독립적으로 설정하고 저장; 재시작해도 그대로; 잘못된 key/주소는 설명되고 고칠 수 있음; 끝없는 Loading/요청 없음 |
| local_with_subtitles | 직접 만들었거나 허가받은 말하기 영상과 SRT → 원클릭 클립 생성 → 대상 플랫폼용 완성 영상; 실제 분석 서비스를 거침; 자막, 소리, 제목, 완전한 내용 경계 확인 |
| local_without_subtitles | 자막 없는 음성 소재; 선택한 Whisper/SenseVoice/클라우드 ASR이 준비된 뒤 실제 전사하고 클립 생성; 구성 요소가 준비되지 않았으면 제때 안내; 설치/다운로드 중단 후 복구 가능; 이번 버전과 관련된 ASR 경로를 하나씩 보완 테스트 |
| link_import | YouTube 또는 빌리빌리(B站) 실제 링크 → 다운로드 진행률 → 자막/전사 → 클립 생성; 대상 플랫폼/다운로더를 수정했으면 두 사이트 모두 테스트; 실패하면 재시도 진입점 유지 |
| visual_generation | 게임/말하기 없는 소재 → 실제 시각 서비스 → 클립 생성; 프레임 전송 동의, 길이/내용 결과 검증; 설정하지 않았거나 승인을 취소하면 명확한 결과 |
| failure_recovery | 지속적인 500/429/시간 초과/오프라인 주입; 요청 예산은 제한되고, 쓰기 요청은 자동으로 재전송하지 않으며, 작업은 running을 벗어남; 고친 뒤 재시도 성공; 기존 완성 영상/프로젝트 유지; 연결이 끊긴 뒤 UI를 다시 엶 |
| output_delivery | 미리보기와 네이티브 저장; 파일이 비어 있지 않고, ffprobe의 길이/화면비/음성·영상 트랙이 올바름; 전체 파일 디코딩 오류 없음; 처음/중간/끝을 눈으로 재생; 표지, 자막, 엔딩, ZIP 배포 묶음, 중국어/공백 경로가 올바름; 저장 실패 시 불완전한 결과물 없음 |
| privacy_telemetry | 통계/크래시 보고를 끄면 새 요청 없음; 검증 빌드의 자동 클립 생성 성공/실패 최종 상태, 통제된 오류 코드, flow 연결, 중복 관찰 제거가 실제로 저장됨; 해당 쿼리에 반드시 studio_generation_finished 포함 |

패키지의 SHA-256은 반드시 Release에서 내려받은 파일에서 가져옵니다. 플랫폼마다 시스템, 기기/가상화, portable Python, 제공자/모델(key 제외), 입력 소재 종류, 비용을 기록합니다. 오프라인 loopback 전체 파이프라인을 "실제 모델 통과"로 적을 수 없습니다. 기존 case의 방법과 적법한 소재는 재사용할 수 있습니다. 패키지를 바꾸거나, 빌드를 다시 하거나, 코드를 바꾸면 영향받은 단언만 다시 실행합니다. 이미 실제로 통과했고 영향받지 않은 단언은 아래 영향 승계 계약에 따라 원 실행 증거를 유지합니다. 현재 설치 패키지, 빌드, 검수 영수증의 신원은 항상 다시 정확히 대조합니다. 끝내지 않은 시나리오를 재사용으로 통과라고 채울 수 없습니다.

Privacy/telemetry는 독립된 validation 빌드와 격리된 데이터 폴더를 씁니다(프런트엔드 `VITE_TELEMETRY_VALIDATION=true`; 통제된 백엔드 프로세스는 `AUTOCLIP_BUILD_ENVIRONMENT=validation`을 쓰고 테스트 scope를 명확히 표시, [모니터링 설명](analytics/STUDIO_MONITORING.md) 참고). 같은 커밋의 보충 증거이며, **최종 운영 설치 패키지를 대신하지 않습니다**. 데스크톱 실행기는 production/development를 주입하므로, 검수 때 실제 이벤트 라벨을 확인해야 합니다. 운영 패키지는 버전 표시와 수집 끔을 확인하고, validation은 최종 수집을 확인합니다. 검수 이벤트를 운영 성공률에 섞지 마세요.

1.5.9 패키징 회귀는 두 플랫폼에서 각각 한 번씩 실행합니다. 확인을 마친 세로형 수동 하이라이트 프로젝트에서 복구해, 원래 방안 선택, 초안, 편집 저장, 내보내기 작업, 화면 속 템플릿과 자막을 대조합니다. 원래 방안이 클래식이거나 귀속할 수 있는 과거 선택이 없으면, 먼저 원래대로 내보내기를 검증한 뒤 편집 페이지에서 디자인 템플릿을 골라 두 완성 영상을 대조합니다. 새 프로젝트는 영어 말하기와 중국어 시청자로 전체 패키징을 검증하고, 템플릿 렌더링, 구조화된 패키징, 번역문을 각각 기록합니다. 또 격리된 서비스로 패키징 스트림이 응답 헤더 전이나 응답 본문 중간에 멈추게 해서, 실제 요청 횟수, 소요 시간, 종료 기록, 번역문 또는 원문 유지, 화면 안내를 각각 대조합니다. 저하 케이스가 통과해도 전체 패키징 케이스는 따로 통과해야 합니다.

홈 화면 실패 복구 회귀: 후보 클립 4개가 모두 20초보다 짧은, 수동 확인을 마친 기존 프로젝트를 엽니다. 프로젝트 목록에 실제 개수와 최소 길이가 보여야 합니다. 「다시 만들기(重试制作)」를 누른 뒤 목록에 머물고, 같은 소재는 지난번에 확인한 목표, 분석 방식, 화면비를 그대로 씁니다. 빠르게 연달아 눌러도 한 번만 제출됩니다. validation에서 새 production 영수증이 flow를 이어 쓰고, 실패한 부모 attempt를 가리키며, 기존 `studio_production_finished` 기준으로 중복이 제거되는지 확인합니다. 초벌 선별 단계에서 실패한 프로젝트는 재시도 후에도 방안을 처음처럼 확인해야 합니다.

업그레이드 회귀에는 Step 1과 옛 20초 프로필을 유지한 프로젝트를 씁니다. 15초 연속 자막 후보는 현재 10초 하한에 따라 클립이 생성되어야 합니다. 확인을 마친 링크 프로젝트에서는 로컬 원본 영상을 옮기고 함께 온 자막은 남긴 상태로, 카드 재시도가 다시 내려받고 원래 방안을 이어 써야 합니다. 한도 소진은 가져오기, 확인, 재시도 진입점 모두에서 한도 원인을 보여 줘야 하며, 주소가 같고 앞부분이 같은 테스트 키 두 개는 따로 판정합니다.

진단 검수는 격리된 폴더에서 먼저 로컬에 저장한 뒤 제출하는지, 중복 저장과 대기열이 꽉 찼을 때 조각 정리, 저장 성공 시 폴더 표시, 디스크 실패 시 재시도 가능을 검증합니다. 트랜스코딩 중에도 홈 화면은 새로고침할 수 있어야 합니다. 재시작하면 끝나지 않은 업로드와 삭제를 이어서 합니다. 서버 오프라인 fixture로 새 진단 생성과 정기 정리가 겹치게 해서, 새 파일은 남고 기한이 지난 귀속 없는 파일은 정리되는지 대조합니다. 릴리스 전에는 [다중 Agent 회귀 방지와 외부 의존성 목록](MULTI_AGENT_GUARDRAILS.md)에 따라 운영 진단 수신 서비스와 PostHog 대시보드도 대조해야 합니다.

자동 제작이 버전 생성 전에 실패했을 때의 복구 검수는, 실제 결과 페이지에서 재시도 진입점을 확인하고, 전제 조건을 고친 뒤 원래 소재와 고른 플랫폼을 그대로 써서 클립 생성을 마쳐야 합니다. validation 수집은 같은 flow의 서로 다른 attempt의 실패와 성공을 유지해야 하며, 각 시도의 중복 관찰은 한 번만 저장되어야 합니다.

1.5.7 E5 / 실행 환경 필드 회귀: 격리된 폴더에서 첫 실행, 기존 `analytics.json`이 있는 재시작, 백엔드 포트 지연, 첫 신원 쓰기 실패를 검증합니다. PostHog와 백엔드 Sentry의 익명 UUID는 같아야 합니다. 늦게 도착한 신원은 실행 환경 변수를 덮어쓰고 worker에 적용되어야 합니다. Mac arm64의 첫 화면/실행 이벤트에는 반드시 `os=macos, arch=aarch64`가, Windows x64에는 `windows, x86_64`가 있어야 합니다. [release_validation.sql](analytics/release_validation.sql)의 첫 화면 범위 쿼리를 실행하며, 누락/unknown이면 통과하지 않습니다. 분석을 끄면 Sentry에 user가 실리지 않고, 크래시 보고를 끄면 보내지 않습니다. 페이로드에 키, 전체 URL, 개인 경로, 제목, 본문이 나오면 안 됩니다. 첫 설치에서 프런트엔드가 UUID를 만들기 전의 백엔드 오류는 user가 없어도 되며, 필드를 채우려고 다른 기기 신원을 만들 수 없습니다. 소스 회귀로 두 플랫폼 최종 패키지의 실제 수집을 대신할 수 없습니다.

1.5.7 자동 완성 영상 자막 입히기(#353 / #367 / #426 / #431): 설정 → 앱에서 「자동 완성 영상 자막 입히기(自动成片压字幕)」를 끔 → 새로 가져오기 → 가로형과 두 가지 세로형 템플릿 완성 영상 모두 자막이 입혀지지 않음. 제목은 표지에만 있고, 완성 영상에 큰 제목, 거리 화제, 오프닝 제목 카드가 새겨지지 않음 → 완성 영상 하나의 편집에서 자막을 다시 켜고 다시 내보내면 완성 영상에 자막이 나옴 → 이번 성공도 클립 생성 성공률에 들어감.

모든 수정과 새 기능은 `regressions`에도 넣고, issue/변경 ID, 발생 조건, 실제 플랫폼, 예상과 결과를 적어야 합니다. happy path 하나로 릴리스 노트 전체가 통과했다고 볼 수 없습니다. 첫 클립 생성 시간, 비용, 화면비, 언어, 자막 동기화, 자르는 지점, 패키징 품질은 소재별로 기록해야 하며, 성능 주장은 이전 버전과 같은 조건으로 비교해야 합니다.

자동 클립 생성의 validation 쿼리 템플릿은 [release_validation.sql](analytics/release_validation.sql)에 있습니다. 하나씩 실행하고 버전을 바꿉니다. flow나 실패 코드가 없으면 조사해야 합니다. 새 흐름을 출시할 때는 실제 대시보드도 함께 갱신해야 하며, 저장소에 SQL만 추가하고 운영 모니터링을 다뤘다고 선언할 수 없습니다.

운영 대시보드 02/03/04에는 자동 클립 생성 최종 상태가 보완되었습니다. 전달, 실패 구성, 예시 이후 실제 렌더링이 모두 `studio_generation_finished`를 다룹니다. 이벤트, 기기, 비어 있지 않은 flow, 비어 있지 않은 artifact는 따로 셉니다. 자동 생성에 파일별 artifact ID가 없으면 variant 속성 누적값을 중복 제거된 파일 수로 볼 수 없습니다. 과거 실패 코드는 비워 두고, partial은 따로 셉니다. 대시보드 수정으로 옛 이벤트를 소급해 채울 수 없고, 새 설치 패키지의 수집이 통과했다고 증명할 수도 없습니다.

## 5. 검증 가능한 검수 기록

### 태그 전 내부 검수

먼저 태그 없는 후보 브랜치에서 배포할 버전 번호를 준비한 뒤, 두 플랫폼 Desktop Build를 실행합니다. 기존 공개 번호는 새 내부 빌드에 쓸 수 없습니다. 다른 코드가 이미 공개된 버전의 모니터링/패키지 신원에 섞이는 것을 막기 위함입니다. Actions 다운로드 폴더에는 두 플랫폼의 패키지와 서명, 그리고 `internal-desktop-provenance` artifact 안의 `internal-build-provenance.json`이 있어야 합니다. 이때는 Release를 만들지 않습니다.

```bash
python scripts/internal_acceptance.py init \
  --version X.Y.Z --commit FULL_40_CHAR_SHA --build-run-id BUILD_RUN_ID \
  --assets /absolute/local/internal-assets \
  --manifest /absolute/local/internal-acceptance/internal-acceptance.json
```

기록은 처음에 전부 pending입니다. 두 플랫폼에서 모든 필수 테스트 매트릭스와 각 수정을 마친 뒤, 시나리오, 회귀의 실제 완료 시간, 증거, 환경, blockers, 실명 재검토를 채웁니다. 회귀는 구체적인 플랫폼도 기록해야 합니다. 새로 실행한 시간은 이 내부 빌드 완료 이후여야 합니다. 승계한 단언은 원래 실행 시간을 유지하고, 현재 빌드 이후의 재검토 시간을 따로 기록합니다. 알 수 없는 주요 흐름 실패, 빠진 시나리오, CI로 제품 검수를 대신함, 패키지/소스 불일치는 모두 통과할 수 없습니다.

사람이 검토하고 민감 정보를 지운 뒤, 내부 manifest와 요약을 독립 증거 브랜치에 커밋합니다. 예: `docs/internal-builds/COMMIT/`. 보고서를 커밋하려고 검수받은 소스 SHA를 바꾸지 마세요. **Internal Acceptance**를 실행하고 소스 SHA, 내부 build run ID, manifest 경로를 입력합니다. Actions 패키지를 다시 내려받아 모든 해시, provenance, 빌드 checks, 두 플랫폼 시나리오, 회귀와 재검토를 검증하고, 변경 불가한 `internal-acceptance` artifact를 만듭니다. 태그를 찍거나 배포하지는 않습니다.

승인받은 버전만 위 workflow가 성공한 뒤 annotated tag를 만들 수 있습니다. 태그는 검수받은 소스 커밋을 가리켜야 하고, 주석에 독립된 한 줄 `Internal-Acceptance-Run: RUN_ID`가 있어야 합니다. tag의 Desktop Build는 영수증이 성공한 Internal Acceptance에서 왔는지, 버전과 전체 소스 SHA가 완전히 같은지 검사하며, 없거나/실패했거나/맞지 않으면 빌드 배포를 막습니다. 코드, 의존성 선언, 버전이 바뀌면 현재 패키지와 소스를 다시 빌드/연결하고 영향받은 단언을 재검증해야 합니다. 바뀌지 않았고 이미 통과한 단언은 영향 승계 계약에 따라 재검토할 수 있습니다. 옛 전체 검수 영수증으로 현재 소스 영수증을 위장할 수 없습니다. 독립 검수 도구/증거 브랜치만 갱신했다면, 그 때문에 고정된 제품 소스를 고치거나, 제품을 다시 빌드하거나, 이미 통과한 시나리오를 비우지 않습니다.

### 영향 범위와 원 실행 증거 승계

기본은 `evidence_mode=execution`입니다: 원래의 현재 빌드 이후 완료 시간 요구를 유지합니다. 승계할 때는 manifest에 `evidence_contract: "impact-inheritance/v1"`을 명시하고, 해당 통과 행에는 `evidence_mode: "inherited"`를 씁니다. `completed_at`은 원 기록의 실제 완료 시간과 같아야 하며, 새로 추가하는 `reviewed_at`은 현재 빌드 이후의 실명 재검토 시간입니다. 재검토 시간을 실행 시간에 넣을 수 없습니다. 영향받지 않았고 이미 통과한 단언만 승계할 수 있습니다. 모든 필수 테스트 case의 통과 기준은 여전히 모두 다뤄야 하며, 원래 `pending/failed/unknown/skipped`와 처음부터 없던 경로는 계속 차단합니다.

행의 `evidence`는 민감 정보를 지운 JSON 검토 기록을 가리키며, 필드는 다음과 같습니다(모든 파일은 여전히 bundle 루트 기준 상대 경로이며, 절대 경로나 `..`를 쓸 수 없음):

| 필드 | 반드시 유지/검증할 내용 |
|---|---|
| `contract`, `reviewer`, `reviewed_at`, `reason` | 계약 이름, 실명, 행과 같은 재검토 시간, 구체적인 영향 범위와 다시 실행하지 않는 근거 |
| `target` | 현재 `commit/build_run_id/assets/platforms/label`과 정확히 일치; label은 `플랫폼/case` 또는 `regression ID` |
| `origin` | `{path,sha256}`가 실제 원 실행 기록을 가리킴: `status=passed`, 원래 `commit/build_run_id/assets/platforms/label/completed_at/assertions`, 그리고 `build/provenance/evidence` 세 해시 참조 |
| 원래 `build/provenance` | 원래 successful Desktop Build raw JSON의 `id/head_sha/path/status/conclusion/updated_at`; 원래 provenance의 schema1, commit/run/assets. `origin.assets`는 원래 provenance 안의 leaf assets 매핑을 쓰며, provenance 자신의 해시는 포함하지 않음 |
| `diff` | 해시 참조 JSON: `from_commit/to_commit/diff_sha256`; 뒤의 것은 실제 `git diff --no-ext-diff --no-textconv --binary OLD CURRENT --`의 원본 바이트 SHA256과 맞아야 하며, 모든 변경을 포함 |
| `dependencies` | 비어 있지 않은 `{path,sha256}` 목록; 승계 단언의 의존 파일은 두 실제 Git source 객체에서 바이트가 같아야 하며, 바뀐 모듈을 영향받지 않았다고 선언하는 것은 금지 |
| `runtime_evidence` | 해시 참조로 구체적인 원래/현재 설치 런타임, 의존성, 빌드 매개변수의 동등성 검토 기록; 소스가 같다고 런타임 증명을 대신할 수 없음 |
| `required_assertions/inherited_assertions/affected_assertions/fresh` | 전체 case 통과 기준의 단언 ID; 승계 ID는 이전에 통과했어야 하고 affected와 겹치지 않음; fresh 해시 참조 기록은 현재 target의 실제 통과 실행과 원본 증거여야 하며, 현재 build 이후, review 이전에 완료; 승계와 fresh는 중복 없이 required를 정확히 덮음 |

`fresh`의 각 JSON에는 `status=passed`, `target`과 같은 다섯 신원 필드, 실제 `completed_at/assertions`, `{path,sha256}` 원본 `evidence` 참조가 들어갑니다. 영향받은 단언에는 반드시 이번 차수의 새 증거가 있어야 합니다. 새 증거는 이번 차수의 같은 실제 완성 영상에 대한 표시/문구 검사를 재사용할 수 있으며, 문구 필터 때문에 전체를 다시 전사·인코딩할 필요는 없습니다. 원래의 개별 시나리오/단언 묶음이 확실히 통과했다면, 옛 전체 매트릭스에 다른 pending이 남아 있어도 그 묶음을 승계할 수 있습니다. 끝나지 않은 case 전체를 자동으로 passed로 바꿀 수는 없습니다. 진실성, 의존 범위의 완전성, 모든 case 통과 기준은 실명 검수자가 책임집니다. 기계 검증은 완전성과 일관성을 확인할 뿐, 임의의 내용 사실을 자동으로 증명하지 않습니다.

원래 증거는 파일마다 바이트와 시간을 그대로 유지하며, 모든 origin/build/provenance/raw/runtime/diff/fresh 파일을 새 bundle에 보관합니다. 옛 파일은 출처 접두어를 붙여 이름을 바꿀 수는 있지만 내용/해시를 바꿀 수는 없습니다. basename `acceptance.json`, `receipt.json`은 현재 주 기록용으로 남겨 둡니다. 원래 운영 비공개 자료는 여전히 로컬에만 두며, 공개할 수 있는 것은 사람이 검토한 민감 정보 제거 실제 요약뿐이고, 원 실행 신원을 위조할 수 없습니다.

Internal과 Release는 같은 행 검증 로직을 씁니다. 현재 whole build, 모든 패키지/provenance/업데이트 서명, 필수 테스트 매트릭스, blockers, 실명 승인은 여전히 필요합니다. 관찰 기록은 현재 tag 빌드 이후의 실제 실행과 두 플랫폼 표본이어야 하며, 승계할 수 없습니다(트래픽이 적은 Pre-release에 고정된 시간만큼 대기를 강제할 필요는 없으며, 두 플랫폼 최종 패키지 모두 실제 표본을 내고 blocker가 없으면 정식 전환으로 넘어갈 수 있습니다. 전환 후 T+2h / T+24h에 실제 대규모 트래픽을 감시합니다). 옛 schema1 일반 release regression 요약은 기존 규칙을 유지합니다. inherited regression을 한 번이라도 쓰면, 완전한 origin, 단언, 시간 계약도 만족해야 합니다.

Internal/Release/Promote의 `actions/checkout`은 source_commit/tag가 아니라 **dispatch ref**를 씁니다. 검토를 마친 gate 변경, 자체 테스트, 민감 정보 제거 증거를 독립 도구/증거 브랜치에 커밋하고, 세 단계 모두 같은 감사된 ref를 명확히 고릅니다. 입력하는 제품 source와 패키지 run은 바뀌지 않습니다. Git 소스 객체를 쓸 수 없으면 검증이 실패하므로, 그 ref를 준비할 때 origin/current 객체를 읽을 수 있게 해야 합니다. 검수 도구만 바꿨다면 제품을 다시 빌드하지 않고, 이미 통과한 모든 제품 case를 다시 실행하게 하지도 않습니다. schema1 내부 영수증은 현재 제품의 commit/assets/run을 유지하고, manifest와 gate 파일 해시, Actions의 실제 validator commit을 덧붙입니다. 고정된 제품의 tag receipt 검증은 호환성을 유지합니다.

### 책임자 면제

제품 책임자는 실행하지 않은 단언을 안고 배포하고, 문제가 나면 앞으로 고치기로 명시적으로 결정할 수 있습니다. 이때 manifest 최상위에 `owner_waiver: {name, reason, approved_at}`(실명, 이유, 현재 빌드 이후의 시간)를 쓰고, 실행하지 않은 시나리오, 회귀, 관찰에는 `status: "waived"`와 행마다 `waiver_reason`을 씁니다. `waived`는 절대 `passed`와 같지 않습니다. `pending/failed/skipped`는 여전히 차단하고, 이미 실행한 행은 원래 규칙대로 검증하며, Internal Acceptance 영수증은 모든 면제 행을 나열합니다. 면제는 책임자만 해당 세션에서 승인할 수 있고, 에이전트가 스스로 추가할 수 없습니다. 릴리스 기록에는 면제 범위와 출시 후 지켜볼 신호를 적어야 합니다.

### 태그 후 최종 패키지와 관찰

후보 빌드를 마친 뒤, Release에서 모든 assets를 로컬 폴더로 내려받습니다. 빈 템플릿을 만듭니다:

```bash
python scripts/release_acceptance.py init \
  --tag vX.Y.Z --commit FULL_40_CHAR_SHA --build-run-id BUILD_RUN_ID \
  --release-type hotfix --assets /absolute/local/release-assets \
  --manifest /absolute/local/acceptance/acceptance.json
```

템플릿은 전부 pending입니다. 실제 결과에 따라 `platforms`, `regressions`, `blockers`, `observation`, `approval`을 채웁니다. 각 시나리오의 `evidence`는 같은 폴더 안의 비어 있지 않은, 민감 정보를 지운 Markdown/JSON 등의 기록입니다. 자세한 기록 파일 하나를 함께 쓸 수는 있지만, 시나리오마다 결과를 적어야 하며 "테스트를 실행함"을 통과로 볼 수 없습니다. 시간은 시간대가 포함된 ISO 형식을 씁니다.

원본 스크린샷, 사용자 소재, 모델 응답, 운영 모니터링 내보내기는 로컬에만 둡니다. 증거 요약에서는 키, 기기의 개인 경로, 신원을 뺍니다. 사람이 검토하고 민감 정보를 지운 뒤, `acceptance.json`과 필요한 요약만 `docs/releases/vX.Y.Z/`에 넣어 커밋합니다. 기계 검증은 완전성과 일관성을 검증할 수 있을 뿐, 검수자가 내용의 진실성을 책임지는 것을 대신할 수 없습니다.

Pre-release의 핵심 역할은 **정식 전환 전 안전 격리 관문**입니다(최종 서명 패키지 검증을 마치기 전에는 앱 내 자동 업데이트와 공식 사이트에 배포하지 않음). 6시간 / 4시간 대기는 더 이상 강제하지 않습니다. 두 플랫폼 모두 현재 tag 빌드 완료 후 최소 한 대의 실제 기기와 하나의 완전한 완료 흐름이 있어야 합니다. 이벤트 0건으로 문제가 없다고 증명할 수 없습니다. 관찰 기록에는 표본 범위, 기기와 flow 중복 제거 기준, 자동 생성 성공/실패/저장 상황, 주요 Sentry code/phase, 최신 피드백, 옛 버전과의 비교, 표본 부족에 따른 한계가 들어갑니다. 원인을 모르는 주요 흐름 실패는 blocker로 두며, passed로 적을 수 없습니다. 일부 받아들일 수 있는 저하에는 명확한 범위, 복구 경로, 검수 결과가 있어야 합니다. Latest로 정식 전환해 실제 자동 업데이트 트래픽을 받은 뒤에는 **T+2h**에 빠른 피해 차단 점검을, **T+24h / T+48h**에 성공률 회고를 해야 하며, 고위험 대형 기능은 우선 Feature Flag로 점진 배포합니다.

Desktop Build는 배포 전에 `build-provenance.json`을 자동으로 만들어 소스 커밋, run ID, 최종 파일 해시를 기록합니다. 해시를 손으로 다시 적어도 다른 패키지가 이 빌드로 위장할 수 없습니다.

**Release Acceptance** 실행: tag, 그 tag의 성공한 Desktop Build run ID, 커밋한 manifest 경로를 입력합니다. 소스/빌드 job, 버전, 빌드 provenance와 모든 asset 해시, 업데이트 주소/서명, 두 플랫폼 시나리오, 수정, 관찰 표본, 시간 순서, blocker 없음, 실명 재검토를 검사한 뒤, 변경 불가한 `release-acceptance` Actions artifact를 저장합니다.

**Promote / Halt Release**의 promote를 실행할 때는 성공한 Acceptance run ID를 반드시 넘겨야 합니다. 현재 tag, Release assets, build 상태를 다시 가져와 검증해, 검수 이후 패키지가 바뀌지 않았음을 확인합니다. 증거가 없으면 흐름이 실패합니다. halt는 검수 관문의 제약을 받지 않지만, 되돌아갈 대상으로 명확한 좋은 버전이 필요합니다.

## 6. 정식 전환 후와 장애 종결

릴리스 책임자는 Release latest, 두 플랫폼 다운로드/서명, latest.json 버전/주소, 공식 사이트를 대조합니다. 새 버전에 실제 운영 표본이 생기면 자동 생성 최종 상태와 저장, 오류 코드/최신 피드백을 확인합니다. 주요 흐름 집중 실패, 업그레이드 손상, 데이터 위험을 발견하면 업그레이드 확대를 멈추고, [릴리스 체크리스트](../RELEASE_CHECKLIST.md)에 따라 halt한 뒤 앞으로 고칩니다. 이미 업그레이드한 사용자는 updater로 자동 다운그레이드할 수 없습니다.

여기서는 점검 지점만 정하며, 새 정기 작업을 몰래 만들거나 경고 수신자를 바꾸지 않았습니다. 지속적인 모니터링이 꼭 필요하면 작업 승인을 받은 뒤 기존 플랫폼 경고/데스크톱 heartbeat를 설정합니다. issue를 닫으려면 배포된 버전과 그 피드백 조건의 확인이 있어야 합니다. 옛 Whisper "설치되었지만 쓸 수 없음" 보고는 새로운 구성 요소 누락 이벤트로 검수를 대신할 수 없습니다.

운영 결함이 생길 때마다 세 가지 기록을 채웁니다: 원래 관문이 왜 놓쳤는지, 이제 어떤 자동/설치 케이스가 잡을 수 있는지, 어떤 실제 패키지에서 검증했는지. 소스 검사 실패는 먼저 고칩니다. 설치 검수 실패는 후보로 유지합니다. 배포 후 사고를 릴리스 빈도를 늘려 덮지 마세요.

## 7. 진입점

- 저장소 실행 규칙: [AGENTS.md](../AGENTS.md)
- 통합 소스 검사: [quality_gate.py](../scripts/quality_gate.py), [CI](../.github/workflows/ci.yml)
- 서비스 제공자 엔드투엔드 관문: [PROVIDER_E2E_GATE.md](PROVIDER_E2E_GATE.md), [provider-e2e-gate.yml](../.github/workflows/provider-e2e-gate.yml)
- 내부 빌드와 태그 전 검수: [Desktop Build](../.github/workflows/desktop-build.yml), [internal_acceptance.py](../scripts/internal_acceptance.py), [Internal Acceptance](../.github/workflows/internal-acceptance.yml)
- 검수 검증기: [release_acceptance.py](../scripts/release_acceptance.py), [Release Acceptance](../.github/workflows/release-acceptance.yml)
- 정식 전환/철회: [Promote / Halt Release](../.github/workflows/promote-release.yml)
- 이번 차수 후보와 빈틈: [1.5.3 검수 기록](RELEASE_1_5_3.md); 과거 후보: [1.5.2](RELEASE_1_5_2.md), [1.5.1](RELEASE_1_5_1.md)
