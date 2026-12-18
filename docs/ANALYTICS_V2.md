# AutoClip 비즈니스 분석 V2: 구현과 검수(이력)

> **2026-10-14: 이 페이지는 이력 설명이며 더 이상 기준이 아닙니다.** 현행 규격은 [analytics/TRACKING_PLAN.md](analytics/TRACKING_PLAN.md)입니다. `clips_exported` / `video_imported` / `api_key_configured`는 폐기 대상에 올랐고, 발송 중단일은 규격 §12를 봅니다.

갱신: 2026-09-21. 상태: v1.3.1에 병합됨. 계약 테스트와 빌드 검사 통과. 새 대시보드 쿼리는 준비됐지만, 실제 PostHog 수신과 비즈니스 전환 기준선은 따로 검수해야 하며 오프라인 테스트로 추정할 수 없습니다.

## 1. 확보한 이력 기준선

[비즈니스 상태와 이벤트 검수 대시보드](https://us.posthog.com/project/450605/dashboard/2117451); [고정 이력 기준선](https://us.posthog.com/project/450605/insights/Pc5JOGDb). 기존 My App Dashboard는 유지합니다.

기간: 베이징 시간 2026-08-22 00:00(포함)부터 2026-09-21 00:00(미포함)까지. 이 값은 익명 distinct_id 수이며 개발, 예시, 중복 설치를 제외하지 않았으므로 정확한 사람 수가 아닙니다.

| 기존 이벤트 | 횟수 | 익명 기기/저장소 신원 수 |
| --- | ---: | ---: |
| app_opened | 1,484 | 721 |
| video_imported | 964 | 400 |
| app_installed | 703 | 703 |
| api_key_configured | 308 | 150 |
| clips_exported | 64 | 18 |
| processing_failed | 43 | 14 |

기존 내보내기 이벤트에는 게시 내보내기 등의 경로가 빠져 있고, 가져오기 이벤트는 링크의 경우 접수만 뜻합니다. 18/400을 실제 영상 생성 전환율로 볼 수 없고, 실패 이벤트로 전체 작업 실패율을 계산할 수도 없습니다. 새 기준과 기존 기준을 이어 붙여 연속 성장 곡선으로 만들지 않습니다.

이번에 최근 7일 커버리지 쿼리에서 `app_version=1.3.0`의 실행, 가져오기, 설정, 기존 내보내기 이벤트도 확인해 이 버전에 보고 기록이 있음을 확인했습니다. 이것이 V2 정식 패키지 검수를 대신하지는 않습니다.

## 2. 이번 커버리지와 구현

- `posthog.ts`: 명시적 비즈니스 이벤트, schema/environment/runtime/entrypoint 표시, SDK 예외 격리, 통계 스위치. DOM autocapture, 성능 자동 수집, pageleave를 끄고 정규화한 페이지 경로 이벤트는 유지합니다. 화면 녹화는 켜지 않았습니다.
- `operations.ts`: 요청과 파일 수신 관측을 통일하며, 기존 API 성공/실패 의미는 바꾸지 않습니다. 빈 파일 응답은 다운로드 실패로 봅니다.
- `workflow.ts`: 크기가 제한된 로컬 작업 관찰 목록과 이벤트 중복 제거. 프로젝트/다운로드/내보내기 관찰 항목은 최대 50개, 7일 보관, 항목마다 보낸 이벤트 ID 최대 2,000개. 가득 차거나 만료되면 커버리지가 빠질 수 있으므로 전체 감사 로그로 보면 안 됩니다.
- `observer.ts`: 앱이 켜져 있고 통계가 켜져 있으면 15초마다 UI로 제출한 작업을 조용히 확인합니다. 요청은 순서대로, 매번 5초 제한. 최종 상태가 관찰된 프로젝트는 더 조회하지 않고, 다음 UI 재시도 때 다시 등록합니다. 네트워크 오류는 이번에 관찰하지 못했다는 뜻일 뿐이며 가짜 작업 실패를 만들지 않습니다.
- `api.ts`: 업로드, 빌리빌리(B站)/YouTube 다운로드 접수, 시작/재시도/단계 재시작, 모델 연결 테스트, 게시 내보내기, 클립/모음집/게시 파일 다운로드를 모두 새 이벤트에 연결했습니다.
- `lifecycle.ts`: 비활성화 상태에서는 첫 보고 표시를 더 쓰지 않습니다. 이후 이벤트를 위해 버전과 환경을 등록합니다. Mac의 CPU 아키텍처는 UA로 믿을 만하게 판단할 수 없어 unknown으로 표시합니다.

백그라운드에 외부 전송 채널을 새로 추가하지 않았으므로 UI를 닫으면 실시간 보고하지 않습니다. 다시 열면 로컬에 남아 있고 관찰 기간 안인 작업은 뒤늦게 관찰할 수 있습니다. 순수 CLI/MCP나 이 UI로 등록하지 않은 작업은 이번 커버리지에 들어가지 않습니다. 공유 서버에서 다른 진입점이 만든 같은 프로젝트 작업이 관찰 범위에 들어올 수 있으므로, 이 화면을 엄밀한 개인 처리 귀속이라고 부르지 않습니다.

기존 이벤트는 원래 발생 범위를 유지합니다. `processing_failed`는 원본 예외 텍스트를 더 싣지 않고 단계와 상태 코드만 남깁니다. 새 비즈니스 이벤트는 원본 영상 URL, 자막, 파일 이름, 사용자 프롬프트, 키, 원본 예외를 수집하지 않습니다. 사용자가 직접 보내는 기존 피드백은 별도 흐름이며 이 이벤트 필드 정의로 대체되지 않습니다.

## 3. 새 이벤트 기준

공통 속성: `schema_version=2`, `analytics_environment=development|production`, `runtime=desktop|web`, `entrypoint=ui`. 라이프사이클에서 `app_version/os/arch/app_locale`을 등록합니다. 초기화 초기에 버전을 아직 얻지 못한 이벤트는 버전이 빠질 수 있으니 커버리지 대시보드에서 확인해야 합니다.

| 이벤트 | 정확한 정의 | 주요 속성 |
| --- | --- | --- |
| import_requested / import_accepted / import_request_failed | 요청 시작 / API 접수 / API 거부 또는 요청 실패 | operation_id, source_type, request_duration_ms, error_code |
| import_finished | 업로드 바이트를 받았거나 링크 다운로드 작업의 최종 상태가 관찰됨. 받아쓰기나 분석 성공이 아님 | 업로드 stage=upload_received; 링크 import_id; project_id, outcome |
| processing_requested / processing_accepted / processing_request_failed | 사용자가 시작, 재시도, 단계 재시작을 요청 | project_id, operation_id, action, step |
| processing_task_observed | 등록 뒤 새로 만들어진 video_processing 유형 작업을 처음 관찰 | project_id, task_id |
| processing_started | running을 관찰했거나 실제 started_at이 있음. 시작을 관찰하지 못했고 타임스탬프도 없으면 만들어 내지 않음 | task_id, occurred_at, time_basis |
| processing_finished | 백엔드 작업 기록이 completed / failed / cancelled | task_id, outcome; 실제 타임스탬프가 있을 때만 duration_ms |
| publish_export_requested / publish_export_accepted / publish_export_request_failed | 게시 내보내기 요청 라이프사이클 | operation_id, project_id, preset, subtitles, title_card |
| publish_export_finished | 등록된 내보내기 job이 completed / failed로 관찰됨 | export_id, project_id, outcome |
| media_download_requested / media_download_accepted / media_download_request_failed | 파일 요청, 비어 있지 않은 Blob 응답, 요청/빈 응답 실패 | operation_id, project_id, artifact_type, error_code |
| media_download_received | 다운로드 요청이 비어 있지 않은 Blob을 받음 | 위와 같음, size_bytes; 게시 내보내기는 export_id 추가 |
| provider_test_requested / provider_test_accepted / provider_test_request_failed | 모델 연결 테스트의 HTTP 요청 결과 | provider, operation_id |
| provider_test_finished | HTTP 응답 안의 모델 연결 테스트 결과 | provider, outcome=success|failed |

**세 가지 성공은 반드시 나눕니다:** 백엔드 작업 완료, 파일 바이트 수신, 사용자가 클립을 쓸 만하다고 판단. 현재 `completed`는 유효한 클립을 만들었다는 증거가 아니고, `media_download_received`는 브라우저가 디스크에 썼거나 디코딩 가능하거나 사용자가 만족했다는 증거가 아닙니다. 가짜 `export_saved`는 추가하지 않았습니다.

`artifact_type`은 clip, collection, publish_clip, original입니다. 가치 대리 지표는 앞의 세 종류만 세고 원본 영상 다운로드는 뺍니다. 일반 브라우저로 파일 URL에 직접 접근하거나 플레이어 자체 다운로드는 API 이벤트 커버리지에 들어가지 않습니다.

작업 통계 단위는 백엔드 task_id이며, 프로젝트 수도 완전한 비즈니스 run도 아닙니다. 프로젝트 하나에 작업이 여러 개 있을 수 있습니다. 등록 시각 이후 만들어진 video_processing 작업만 관찰하고 이전에 끝난 프로젝트는 훑지 않습니다. 기기와 백엔드 시계가 대체로 맞아야 합니다. 기존 worker에 없는 started_at/completed_at은 알 수 없음으로 표시합니다. 기존 task_id를 재사용하는 흐름은 attempt 표시를 따로 추가해야 하며, 지금은 믿을 만한 새 시도로 세지 않습니다.

## 4. 중복 제거, 개인정보, 오프라인 경계

- 작업 관찰 이벤트는 작업 ID + 이벤트 유형으로 중복을 없애고 고정 `$insert_id`를 둡니다. 대시보드는 task_id로 중복을 없앱니다. 요청과 다운로드는 operation_id로 새 시도를 구분합니다.
- 통계를 끄거나 다시 켜면 관찰 목록을 비우고 진행 중인 이전 요청을 무효로 하며, 다시 켰다고 꺼져 있던 동안의 동작을 재생하지 않습니다.
- PostHog SDK가 큐에 넣었다고 서버가 이벤트를 받은 것은 아닙니다. 오프라인 전송은 SDK에 기대며, 지금은 전송을 확인할 수 있는 영속 outbox를 새로 두지 않았습니다. 갑자기 종료되면 이벤트를 잃을 수 있습니다. 정식 패키지 수신 검수와 커버리지 대시보드에서 확인해야 하며, 정확히 한 번 전송을 약속하지 않습니다.
- 게시 내보내기의 백엔드 job은 지금 메모리에 있습니다. 앱 백엔드가 재시작한 뒤 복구할 수 없는 job을 성공이나 실패로 꾸며 내지 않습니다. 끝에서 끝까지 신뢰성을 위해 다음 단계에서 job/attempt 상태를 영속화해야 합니다.
- 로컬 저장소 예외는 편집을 막지 않습니다. 재설치하거나 저장소를 지우면 익명 신원, 중복 제거 상태, 첫 실행의 의미가 바뀝니다.
- 개발 환경 이벤트는 디버깅에 쓸 수 있지만 비즈니스 대시보드는 반드시 production으로 걸러야 합니다. 정식 빌드의 수동 테스트는 별도 테스트 프로젝트나 명확한 테스트 표시를 써야 하며, production 필드만으로 제외하면 안 됩니다.

## 5. 대시보드와 주간 회고

첫 대시보드는 이력 기준선, 이벤트 커버리지, V2 비즈니스 신호를 함께 둡니다. 먼저 데이터를 믿을 수 있게 한 뒤 차트를 더 나눕니다.

저장된 분석: [최근 7일 버전/환경 커버리지](https://us.posthog.com/project/450605/insights/9WsQqENK), [V2 최근 7일 비즈니스 신호](https://us.posthog.com/project/450605/insights/MjbdVzZb). 해당 쿼리는 `docs/analytics/coverage.sql`과 `docs/analytics/business_signals.sql`에 저장했습니다. V2 쿼리는 이번에 실행에 성공했고 결과가 0행이며, 코드를 아직 배포하지 않은 단계에서 예상되는 상태입니다.

- **커버리지:** 최근 7일을 이벤트, schema, 환경, 버전별로 세고, 빈 필드와 기존/새 기준이 섞였는지 확인합니다.
- **비즈니스 신호:** 최근 7일 V2 production의 요청 실패, 작업 완료/실패/취소, 비어 있지 않은 파일을 받은 기기 수. 관찰 이벤트는 도착 시각을 쓰므로 뒤늦은 관찰이 날짜를 넘을 수 있어 실제 실행일과 같지 않습니다.
- **이후 유지율:** 첫 `media_download_received`를 시작점으로, 다른 날에 유효한 유형의 파일을 다시 받는 것. 7일 창이 다 차지 않은 cohort는 분모에 넣지 않습니다. 먼저 개수와 사용자 피드백을 봅니다.
- **품질:** 지금은 아직 사람이 표본 검사해야 합니다. 다음 묶음에서 사용자가 직접 주는 쓸 만함/조정 필요/쓸 수 없음 피드백을 넣으며, 모델 점수로 대신하지 않습니다.

매주 30분, 제품 질문 하나만 고릅니다: 가장 큰 막힘이 모델 설정, 소재 다운로드, 백그라운드 처리, 결과 사용 중 어디서 오는가? 수정 전후 같은 버전 기준의 기기 수와 작업 수를 보며, Star로 대신하지 않습니다.

## 6. 검증과 배포 검수

로컬 검사:

```sh
cd frontend
node --test tests/analytics.real-backend.cjs  # 백엔드 Python 환경 필요(AUTOCLIP_TEST_PYTHON); CI는 backend/tests/test_frontend_real_backend.py에서 실행
npm run typecheck
npm run lint
npm run build
```

테스트는 중복 조회, 재시작 복구, 이전 작업 제외, 새 task 재시도, 취소와 타임스탬프 누락, 스위치와 진행 중 요청, SDK/저장소 예외, 큐 용량, 빈 파일, 개인정보 필드, 그리고 실제 API 래퍼의 파일 다운로드 호출 경로 다섯 가지를 다룹니다.

이번 로컬 결과: 테스트 10개, typecheck, lint, build 모두 통과. 빌드는 여전히 기존의 큰 번들 크기와 Tauri 동적/정적 혼용 경고를 냅니다. 위 테스트는 실제 PostHog에 연결하지 않으며, 새 설치 패키지의 실기기 수신 검수도 하지 않았습니다.

`.github/workflows/ci.yml`에 같은 analytics contract tests를 넣었으므로 이후 커밋은 프런트엔드 검사와 함께 실행합니다. 이번에는 원격 CI를 푸시하거나 실행하지 않았습니다.

정식 배포 전에 아직 필요한 것:

1. 현재 운영 중인 1.3 브랜치와 작업 공간의 다른 미커밋 작업과 통합. 로컬 checkout이 뒤처져 있어 바로 패키징해 배포된 버전을 대신할 수 없습니다.
2. Windows/Mac 배포 패키지에서 각각 모델 테스트, 업로드, 링크 가져오기, 정상 처리, 모델 실패, 재시도, 게시 내보내기, 다운로드를 실행.
3. 별도 테스트 프로젝트나 명확한 검수 표시 아래에서 로컬 동작, 백엔드 상태, PostHog가 받은 이벤트를 대조. 중복 조회는 최종 상태 하나만 만들고, 통계를 끄면 수집하지 않아야 합니다.
4. 운영 패키지에 보고 설정이 있는지 확인한 뒤, 비즈니스 대시보드에서 7—14일 동안 새 기준선을 관찰하기 시작합니다. 이번 오프라인 단위 테스트로 운영 연결이 됐다고 말할 수 없습니다.

다음 묶음 우선순위: 통일된 run/attempt와 내보내기 job 영속화, 전송 확인이 가능한 outbox(통일된 개인정보 스위치), 배포 검증 표시, 쓸 만함 피드백, 그다음 순수 CLI/MCP 커버리지와 공식 사이트 유입 분석 확장. 새 데이터 웨어하우스는 당분간 들이지 않습니다.
