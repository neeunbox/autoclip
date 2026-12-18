# AutoClip 이벤트 추적 규범(Tracking Plan)

Kris 검토용 규범 문서입니다. 1.5.7부터 이 문서 체계로 이벤트 추적을 통일합니다. 먼저 등록하고, 그다음 전송합니다. 필드와 열거값은 0단계 계약(#354, merge `8f49726`, main에 반영됨)만 참조합니다: `backend.core.upstream_errors`, `backend.core.llm_telemetry`, `frontend/src/analytics/successRateContract.ts`. 분류나 마스킹을 또 한 벌 복사하지 않습니다. 이후 코드는 이 세 곳을 직접 import합니다.

**이 PR은 문서만 제출합니다.** 순수 추적 코드는 별도 PR로 열고, 이 규범이 확정된 뒤에 고치고 병합합니다. 이미 열린 전송 PR은 `[WIP]`로 표시하고 크게 고치지 않습니다.

**이 문서가 이벤트 추적의 유일한 기준입니다.** [`docs/ANALYTICS.md`](../ANALYTICS.md)와 [`docs/ANALYTICS_V2.md`](../ANALYTICS_V2.md)는 2026-09의 과거 설명이며, 북극성 지표는 더 이상 `clips_exported`가 아닙니다. 쿼리, 대시보드, 검증, 새 이벤트는 모두 이 문서 + [`event_inventory.json`](event_inventory.json)을 기준으로 합니다.

관련 문서:

- 분류와 마스킹: [`docs/SUCCESS_RATE_CONTRACT.md`](../SUCCESS_RATE_CONTRACT.md), [`backend/core/upstream_errors.py`](../../backend/core/upstream_errors.py), [`backend/core/llm_telemetry.py`](../../backend/core/llm_telemetry.py), [`frontend/src/analytics/successRateContract.ts`](../../frontend/src/analytics/successRateContract.ts)
- 라인 A 전송 설명: `docs/analytics/LLM_TELEMETRY.md`(순수 추적 PR #361과 함께, 규범 확정 후)
- **이 규범의 기계 판독용 목록:** [`event_inventory.json`](event_inventory.json)(이벤트 이름, 상태, legacy 매핑). `scripts/check_tracking_inventory.py`가 이 목록을 검증합니다.
- **생산자 카탈로그:** `docs/analytics/event_catalog.json`(#361과 함께). 반드시 이 목록에서 생성하거나 CI에서 이 목록과 대조해야 합니다. 미등록, 필수값 누락, 금지값이 있으면 검증 테스트가 실패해야 합니다. 두 파일이 어긋나면 실패입니다.
  런타임 사본은 `backend/core/event_catalog.json`에 있으며, Python package data로 wheel에 포함되어 배포되고 backend 폴더와 함께 데스크톱·Docker 패키지에도 들어갑니다. `test_event_catalog_package.py`가 이 파일과 여기 카탈로그가 바이트 단위로 같은지 검증하고, 저장소 밖에서 wheel을 설치한 뒤 로드도 확인합니다. 카탈로그를 고칠 때는 두 JSON을 함께 맞춰야 합니다.
- 대시보드 SQL 초안: [`success_rate.sql`](success_rate.sql)

먼저 §1–§5(규칙, 퍼널, 발생 시점), §10–§11(개인정보 필수 규칙 / 마스킹 / 스위치 끔), §6–§7(집계 기준과 대시보드)를 보고, 그다음 §8(전체 점검)과 §12(전환 계획 / 1.5.7 마무리)를 봅니다. §8의 삭제/이름 변경은 **#361 순수 추적 PR에서 실행하지 않습니다**. 전환기에는 유지하고(쿼리는 과거 값을 계속 매핑), **1.5.7에서 반드시 마무리합니다**: 단일 `os` / `outcome`, `app_version`만 보고, QA/MCP/피드백 공통 봉투, 옛 이벤트는 전송 중지 또는 `legacy=true` 표시. `feedback_submitted`는 `user_submitted` 예외이며 `text`/`contact`를 허용합니다.

---

## 1. 원칙

1. **먼저 등록, 그다음 전송.** 새 이벤트는 반드시 이 문서 + `event_catalog.json`에 적고, 8개 언어와 무관한(추적에는 UI 문구가 없음) 검증 테스트를 갖춰야 합니다. 등록되지 않은 이벤트 이름은 생산자에 나타나면 안 됩니다.
2. **열거값, 개수, 불리언, 무작위 token만 보냅니다.** key, 전체 URL, 프롬프트, 자막/전사문, 영상 제목, 파일 이름, 사용자 이름이 들어간 로컬 경로, 내부 프로젝트/작업 ID는 보고하지 않습니다. `base_url`은 host만 남기고, 로컬/내부망은 `local`로 기록합니다. 자세한 내용은 §10–§11. schema 검증이 반드시 이런 값을 막아야 합니다. **예외:** `feedback_submitted`는 `user_submitted`이므로 사용자가 쓴 `text`와 선택 항목 `contact`를 담을 수 있습니다(§10 참고). `ingest_app_feedback.py`가 이를 바탕으로 Issue를 엽니다.
3. **최종 상태와 요청을 구분합니다.** 버튼 클릭은 성공이 아닙니다. 백엔드 접수는 `*_accepted`, 실제 완료는 `*_finished`를 씁니다. 브라우저에서 다운로드를 누른 것은 디스크 저장이 아닙니다.
4. **실패에는 반드시 신원이 있습니다.** 실패한 run 단위 이벤트에는 `error_code` + `failure_stage`가 필수입니다. 모델 실패는 `upstream_error_type`을 추가로 답니다(사이트 거부, 소재가 너무 짧음/오디오 트랙 없음 등은 상위 오류가 아닙니다).
5. **같은 익명 ID.** 프론트엔드 PostHog는 webview localStorage에 익명 UUID를 영구 저장하고, 데스크톱 백엔드가 준비되면 `PUT /settings/analytics-identity`로 앱 데이터 폴더의 `analytics.json`에 원자적으로 씁니다. 실패하면 제한 횟수만큼 재시도합니다. Tauri는 다음 시작 때 기존 UUID를 `AUTOCLIP_ANONYMOUS_DEVICE_ID`로 백엔드에 넘기고, webview bootstrap에도 같은 ID를 줍니다. 백엔드는 공유 파일을 우선하고 환경 변수를 대비책으로 씁니다. 늦게 도착한 ID는 Sentry 전역 scope를 갱신하고, 전송 직전에 다시 읽습니다. UUID만 받고 제목, 비밀 키, 이메일, 경로, 본문은 받지 않습니다. 분석 스위치가 꺼져 있으면 맞추지 않습니다(§10.1).
6. **운영과 검수를 분리합니다.** 업무 대시보드는 `analytics_environment=production`이면서 대상 `app_version`인 것만 봅니다. validation은 따로 나열하고 전환율에 넣지 않습니다.

---

## 2. 이름 규칙

### 2.1 이벤트 이름

```
<domain>_<object>_<verb>
```

- **domain**: `app` / `setup` / `provider` / `studio` / `asr` / `llm` / `mcp` / `feedback` / `social`
- **object**: 관찰 대상(`generation`, `import`, `download`)이며 내부 함수 이름이 아닙니다
- **verb** 닫힌 집합:

| verb | 의미 | 언제 보내나 |
| --- | --- | --- |
| `opened` / `installed` / `updated` / `viewed` / `presented` / `shown` | 노출 또는 생애주기 | 실제 표시/시작 후 |
| `requested` | 사용자가 시작했거나 클라이언트가 요청을 보냄 | 호출을 보낼 때 |
| `accepted` | 서버가 접수(대기열/디스크 저장), 작업은 미완료 | HTTP 성공 응답이 오고 작업이 생성됨 |
| `request_failed` | 요청 자체가 실패(미접수) | 4xx/5xx/네트워크, 백그라운드 작업 없음 |
| `finished` | 한 번의 시도가 최종 상태에 도달 | 성공, 실패, 부분 성공 모두 보냄 |
| `checked` | 탐침/검증이며 사용자 주 경로의 최종 상태가 아님 | ASR 준비, QA, 설정 검증 |
| `selected` / `rated` / `shared` | 명시적 선택 또는 평가 | 사용자 동작 |

금지:

- 과거형 혼용(`imported`와 `import_finished` 공존)
- 단계 이름만 쓰기(`processing_failed`)
- 「다운로드 실행」을 `clips_exported`라고 부르기
- 같은 동작에 verb 두 벌(`provider_test_finished`와 `provider_connection_test_finished`)

### 2.2 요청 3종 세트

비동기 작업: `<name>_requested` → `<name>_accepted` → 관찰 후 `<object>_finished`.

동기 호출: `<name>_requested` → `<name>_finished`(`outcome`으로 결과 구분). `*_accepted`를 새로 만들지 않습니다.

### 2.3 `outcome` 기준(쿼리는 `success` / `error` / `partial`로 통일)

**쿼리 규범값**(대시보드, HogQL, 성공률은 모두 먼저 규범화한 뒤 계산):

| 규범값 | 의미 |
| --- | --- |
| `success` | 이번 시도 성공 |
| `error` | 이번 시도 실패 |
| `partial` | 부분 성공(출력에 완성 클립과 실패한 변형이 함께 있음) |
| `recommended` / `auto_started` / `manual` / `fallback` | `studio_screen_finished` 전용, 출력 성패가 아님 |
| `blocked` | experience 전용(설정/안내에 막힘) |
| `skipped` | 검증을 건너뜀 |

**생산자 현황과 전환:**

| 생산자가 지금 보내는 값 | 규범화 결과 | 생산자를 언제 고치나 |
| --- | --- | --- |
| Studio `completed` | `success` | **1.5.7**부터 생산자는 `success`만 보냄. 그전에는 과거 쿼리와 함께 매핑 |
| Studio / experience `failed` | `error` | 위와 같음 |
| `llm_request_finished` `success` / `error` | 이미 규범값 | 유지 |
| `provider_test_finished` `success` / `failed` | `success` / `error` | 이 이벤트는 **1.5.7**에서 전송 중지 또는 `legacy=true` 표시 |
| experience `completed` / `failed` / `blocked` | `success` / `error` / `blocked` | **1.5.7**에서 `completed`→`success`로 변경 |
| `provider_validation_finished.result` `success` / `failed` / `skipped` | 이것은 `result`이지 `outcome`이 아님 | 유지 |

쿼리 매핑(과거 + 전환기):

```sql
multiIf(
  properties.outcome IN ('completed', 'success'), 'success',
  properties.outcome IN ('failed', 'error'), 'error',
  properties.outcome
) AS outcome_canon
```

§6.1 분자는 `outcome_canon = 'success'`를 씁니다(과거 `completed` 포함). `success`와 `completed`를 두 번 더하지 않습니다. MCP 도구 결과는 불리언 `ok`를 쓰고, 두 번째 outcome 체계를 만들지 않습니다.

---

## 3. 공통 속성

모든 업무 이벤트(`$` 시스템 이벤트 제외)는 누가, 어느 버전, 어느 시스템, 어느 세션인지 답할 수 있어야 합니다.

| 속성 | 출처 | 규칙 | 필수 |
| --- | --- | --- | --- |
| `distinct_id` | PostHog 익명 ID, 백엔드는 `analytics.json`을 읽음 | Sentry `user.id`와 같음. email / IP 금지 | 예(SDK 자동, 백엔드는 명시 전달) |
| `app_version` | 프론트엔드 `VITE_APP_VERSION`, 백엔드 `AUTOCLIP_APP_VERSION` 또는 `backend.__version__` | `MAJOR.MINOR.PATCH`, `v` 접두사 없음. 버전을 `version`에 다시 쓰는 것은 **금지**(MCP / `app_installed` 전환기는 §4.4 참고) | 예 |
| `os` | 생애주기 super property, 백엔드 `event_catalog.detect_os()` | `macos` / `windows` / `linux` / `unknown`**만 허용**. `darwin`→`macos`, `win32`→`windows`. 쿼리는 §4.4 참고 | 예(프론트엔드 register, 백엔드가 보충) |
| `arch` | Tauri가 프론트엔드 스크립트보다 먼저 네이티브 아키텍처를 주입, 백엔드는 native env / `platform.machine()` 사용 | `arm64`→`aarch64`, `amd64` / `x64`→`x86_64`. `aarch64` / `x86_64` / `unknown`만 보냄. 브라우저가 Mac 아키텍처를 확실히 알 수 없으면 `unknown` 허용. PostHog loaded 때 os/arch를 동기 등록하고, 업무 capture에서 다시 붙이며, 버전 비동기 조회를 기다리지 않음 | UI와 백엔드 공통 봉투는 예, 과거/우회 이벤트는 비어도 됨 |
| `session_id` | PostHog `$session_id`(프론트엔드), 백엔드는 아직 세션 없음 | 프론트엔드는 SDK에 맡기고 따로 만들지 않음. 백엔드 이벤트는 `distinct_id` + 시간 창으로 근사 | 프론트엔드는 예, 백엔드는 비어도 됨 |
| `session_number` | `app_opened` 전용 | 이 기기의 시작 횟수이며 세션 ID가 아님 | 이 이벤트만 |
| `analytics_environment` | 빌드 때 주입 | `production` / `development` / `validation` | 예 |
| `runtime` | 전송 측 | `desktop` / `web` / `python` | 예 |
| `schema_version` | 생산자 | 공통 봉투, 현재 `2` | 예 |
| `studio_schema_version` | Studio 이벤트 | 현재 `2` | Studio 이벤트 필수 |
| `experience_schema_version` | 안내/설정 이벤트 | 현재 `1` | experience 이벤트 필수 |
| `success_rate_schema_version` | 성공률 이벤트 | `1` | 성공률 이벤트 필수 |
| `entrypoint` | 프론트엔드 | `ui`, MCP는 따로 `mcp` | 프론트엔드는 예 |

연결 token(선택, `t-[a-z0-9-]{10,100}` 형식):

| token | 무엇을 잇나 |
| --- | --- |
| `flow_id` | 같은 프로젝트의 가져오기부터 출력/다운로드까지 |
| `operation_id` | 한 번의 API의 requested와 결과 |
| `attempt_id` | 한 번의 업무 시도(v4 최종 상태는 백엔드 AttemptReceipt의 `attempt_id`를 씀, 재시도하면 새로 발급) |
| `artifact_id` | 같은 내보내기 작업의 완성 클립 |

내부 `project_id` / `run_id` / `job_id`를 새 이벤트 속성으로 쓰는 것은 금지합니다. 옛 legacy 이벤트에 이미 있으면 소급해 채우지도, 퍼뜨리지도 않습니다.

**우회 경로도 같은 봉투를 씁니다.** QA(`studio_qa_checked`), MCP(`mcp_tool_called` / `mcp_job_finished`)는 더 이상 `/capture/`에 맨 POST를 하면 안 됩니다. 백엔드는 항상 `envelope_properties()`(`app_version` / `os` / `analytics_environment` / `runtime` / `schema_version`)를 덧씌운 뒤 `distinct_id`를 더합니다. #361에서 이미 `llm_emit`에 봉투를 붙였습니다. QA / MCP / 피드백 공통 봉투는 **1.5.7 필수 과제**입니다(§12.1 T4).

**피드백은 사용자가 직접 제출하는 것이지 우회 경로 유출이 아닙니다.** `feedback_submitted`는 `text` / 선택 항목 `contact`를 담을 수 있고, `/capture/`로 보낼 수 있으며, 익명 통계 스위치를 보지 않습니다(key가 없을 때만 GitHub로 대체). **1.5.7부터 `/capture/` 페이로드에 같은 봉투 필드가 반드시 있어야 합니다.** 화면에서 먼저 PostHog를 거친 뒤 GitHub에 공개된다는 것(이메일은 비공개)을 반드시 알려야 합니다. 안내 문구는 #361에 있습니다. `feedback_opened` / `feedback_dismissed`는 여전히 진단 이벤트이며 본문을 담지 않습니다.

`legacy=true`: 옛 경로 이벤트(§8.2)는 1.5.7에서 전송을 멈추거나, 모든 이벤트에 이 불리언을 답니다. Studio / 설정 / 라인 A 새 이벤트에는 달면 안 됩니다. #361은 옛 이벤트를 고치지 않으며, 1.5.7 정리 PR에서 표시를 추가하거나 전송을 멈춥니다. 표시가 다 갖춰지기 전까지 쿼리는 이벤트 이름 목록을 씁니다.

---

## 4. 열거값

### 4.1 `failure_stage`

한 번의 **run**(생성 또는 제작 확정)이 어느 단계에서 멈췄는지. 실패 시 필수.

| 값 | 의미 |
| --- | --- |
| `screening` | 가져오기 후 1차 선별(다운로드, 추천 포함) |
| `dispatch` | 작업 제출/스케줄링 |
| `ingest` | 소재 읽기, 사이트 다운로드 |
| `subtitle` | 전사/자막 |
| `analyze` | 텍스트 모델 분석(개요/점수 등) |
| `vision` | 비전 모델 |
| `outline` / `timeline` / `scoring` / `title` / `clustering` | 콘텐츠 파이프라인 하위 단계(있으면 세부값으로) |
| `production` | 제작 확정 후의 콘텐츠 생산(하위 단계를 구분할 수 없을 때) |
| `render` | 내보내기/패키징 |
| `other` | 위의 어느 것에도 맞지 않음 |

별칭(쓸 때만 규범화하고 별칭은 보고하지 않음): `INGEST→ingest`, `ANALYZE/HIGHLIGHT/analysis→analyze`, `EXPORT/DONE/rendering→render`, `visual_analysis→vision`.

### 4.2 `upstream_error_type`

**모델 HTTP 상위(upstream)**만 설명합니다. 구현과 안내는 0단계 계약을 보고, 여기서 값을 따로 만들지 않습니다. 분모 규칙은 성공률 **v4**입니다(§6.1, `event_catalog.json` → `attribution.success_rate_v4`, [`success_rate.sql`](success_rate.sql)과 일치).

| 값 | 전체 기준 분모 | 제품 기준 분모 |
| --- | --- | --- |
| `invalid_key` | **제외**(사용자: 키 오류/만료) | **제외** |
| `insufficient_quota` | **제외**(사용자: 잔액/한도) | **제외** |
| `permission_denied` | **제외**(사용자: 그룹/모델 권한) | **제외** |
| `model_not_found` | 포함(v4는 제품 실패로 셈: 기본/추천 모델은 쓸 수 있어야 함) | 포함 |
| `bad_endpoint` | 포함(v4는 제품 실패로 셈: 주소 검증이 앞에서 막았어야 함) | 포함 |
| `rate_limited` | 포함(제품이 백오프해야 함) | 포함 |
| `upstream_unavailable` | 포함(5xx) | 포함 |
| `timeout` | 포함 | 포함 |
| `connection` | 포함 | 포함(`error_code = connection`일 때만 제품 기준에서 제외, §4.3 참고) |
| `output_truncated` | 포함 | 포함 |
| `unknown` | 포함 | 포함 |

`source_blocked`(빌리빌리(B站) 403, 또는 비공개 / 지역 제한 / 사람 인증), `source_not_found`(링크가 없거나 삭제됨), `source_too_short`, `source_no_audio`를 `upstream_error_type`으로 표시하지 **마세요**.

### 4.3 `error_code`와 귀속

Studio `error_code`는 기존 닫힌 집합(`STUDIO_ERROR_CODES`)을 그대로 씁니다. 성공률 **v4**는 성공하지 않은 attempt를 모두 세 분류 중 하나로 귀속합니다(`success_rate.sql` 그림 3의 `attribution` 열):

| 귀속 | 포함 | 전체 기준 분모 | 제품 기준 분모 |
| --- | --- | --- | --- |
| `user_both`(`user_hard`) | `outcome = cancelled`; `error_code ∈ (authentication, llm_auth_invalid, invalid_key, insufficient_quota, llm_not_configured, cancelled, user_cancelled)`; `upstream_error_type ∈ (invalid_key, insufficient_quota, permission_denied)` | **제외** | **제외** |
| `user_product_only`(`user_x`) | `error_code ∈ (connection, source_too_short, source_no_audio, source_unreadable, source_blocked, source_not_found)` | 포함 | **제외** |
| `product` | 나머지 전부, **명시적으로 포함**: `frame_extract_failed`(로컬 프레임 추출 실패), `store_lock_timeout`(로컬 프로젝트 저장소 잠금 대기 시간 초과, 로컬 원인이며 사용자가 고칠 수 없고 서비스 제공자 탓으로 기록하지 않으며 모델 `timeout`이 아님), `whisper_not_installed`, `service_restarted`, `model_not_found`, `bad_endpoint`, 그리고 `unexpected`, `rate_limited`, `timeout`, `provider_error`, `invalid_response`, `transcription_empty`, `render` 등 | 포함 | 포함 |

`outcome_canon = success`는 모두 성공으로 세고 오류 필드는 무시합니다. 쿼리에서는 `error_code` + `upstream_error_type`을 위 표로 매핑하고, 이벤트에 자유 텍스트 귀속을 또 보내지 않습니다. 기계 검증은 `event_catalog.json` → `attribution.success_rate_v4`(`overall_excluded_*`, `product_extra_excluded_error_codes`, `product_failure_codes`, `flow_definition`)만 씁니다. 같은 파일의 `user_caused_error_codes` / `user_caused_upstream_types` / `environment_error_codes`는 v4 이전 기준이며 기록용으로만 남기고, 성공률에 다시 쓰면 **안 됩니다**.

`degrade_reason`(`enums.degrade_reason`)은 실패 코드가 아니라 성공한 출력에 붙습니다: `vision_unavailable_subtitle_fallback`, `vision_invalid_subtitle_fallback`, `frame_extract_subtitle_fallback`(AUTO 1차 선별에서 로컬 프레임 추출이 실패해 자막 경로로 전환), `source_too_long_subtitle_route`(소재가 120분을 넘어 비전 검사 전에 바로 자막 경로로 감). 이들은 성공률 제외 목록에 들어가지 않고 실패로도 세지 않습니다. 분포는 `success_rate.sql` 그림 6 참고. `frame_extract_failed`는 `product_error_codes`에 있으며 분모에 포함됩니다.

### 4.4 `os`와 `app_version`(유일한 값)

**`os`는 다음만 허용:** `macos` / `windows` / `linux` / `unknown`.

| 과거 값 | 규범값 |
| --- | --- |
| `darwin` | `macos` |
| `win32` | `windows` |
| `macos` / `windows` / `linux` | 그대로 |
| 기타 / 빈 값 | `unknown` |

쿼리(전환기 + 과거):

```sql
multiIf(
  properties.os IN ('darwin', 'macos'), 'macos',
  properties.os IN ('win32', 'windows'), 'windows',
  properties.os = 'linux', 'linux',
  'unknown'
) AS os_canon
```

전송: lifecycle super property와 #361 `envelope_properties()`는 이미 규범값을 보냅니다. 이전 내부 테스트 패키지의 `workflow.safeStudioProperties`와 `template_telemetry.OPERATING_SYSTEMS`는 `darwin`/`win32`를 보낼 수 있습니다. **이번 1.5.7 버전에서는 모든 생산자가 `macos` / `windows` / `linux`만 보내며**(감지하지 못할 때만 `unknown`), `darwin`/`win32`는 금지입니다. #361은 기존 대시보드가 깨지지 않도록 이미 있는 `darwin`/`win32`를 고치지 않습니다. 옛 1.5.7 테스트 패키지와 정식 패키지의 성공률 경계는 §6의 배포 시각 하한 `{release_1_5_7}`입니다.

**버전은 `app_version`만 보고합니다.** `version`은 과거 별칭이며, 쿼리는 `coalesce(nullIf(properties.app_version, ''), nullIf(properties.version, ''))`입니다. `app_installed` / `app_opened` / MCP는 **1.5.7**에서 맨 필드 `version` 전송을 멈춥니다.

---

## 5. 전체 퍼널과 핵심 이벤트

퍼널은 아래 표의 **핵심 이벤트**만 인정합니다. 진단 이벤트(모델 단건, QA, 템플릿 미리보기)는 전환 분모에 넣지 않습니다.

```
설치/열기 → 서비스 제공자 설정과 검증 → 가져오기 → 1차 선별 → 출력 → 내보내기/다운로드 → 재방문
```

### 5.1 설치 / 열기

| 이벤트 | 필수 | 설명 |
| --- | --- | --- |
| `app_installed` | `app_version`, `os` | 이 기기에서 첫 시작. 설치 수의 대리 지표이며 스토어 다운로드 수가 아님 |
| `app_opened` | `app_version`, `os`, `session_number` | 매번 시작. DAU / 재방문 분모 |
| `app_updated` | `from_version`, `to_version` | 버전 변경 |

### 5.2 서비스 제공자 설정과 검증

| 이벤트 | 필수 | 설명 |
| --- | --- | --- |
| `setup_presented` | `placement`, `trigger` | 첫 화면에서 내 영상 편집하기(「剪自己的视频」)를 눌러 선택기를 열었을 때만 안내 노출로 기록. 예시만 보는 것은 `example_project_viewed`. `placement`에는 `home_setup`과 가져오기 영역 대체 카드 `import_card`가 있음 |
| `setup_action` | `placement`, `action` | `later` / `open_settings` / `one_click` / `connect_recommended`(스폰서 원클릭 받기, 그리고 기타(「其他」)에서 실측 기본 서비스 제공자 연결. action + provider만 기록하고 URL / key는 기록하지 않음) |
| `setup_step_done` | `placement`, `step` | 가져오기 영역 3단계 카드의 각 단계 완료. `step` = `provider` / `key` / `connect`. 비밀 키와 URL은 기록하지 않음 |
| `import_blocked` | `reason` | 설정하지 않아 가져오기에서 막힘 |
| `provider_configuration_save_requested` / `_finished` | `provider`, `outcome`(finished) | 설정 저장. 원클릭으로 여러 용도를 설정해도 저장은 한 번으로 세고, 연결 탐침은 계정별로 셈 |
| `provider_connection_test_requested` / `_finished` | `provider`, `outcome`(finished) | 기존 연결 테스트 |
| `provider_validation_finished` | `provider`, `result` | **라인 B 주 이벤트**: 실제로 보낸 검증 요청을 집계. 저장 때 일치하는 결과를 재사용하면 이벤트를 추가하지 않고, 샘플 시험 실행은 사용자가 직접 시작함. `result`=`success`/`failed`/`skipped`. 실패 시 `upstream_error_type`, `base_url_host`를 담음. 1.5s 안에 완전히 같은 결과는 한 번만 보냄. 저장과 연결 테스트 자체는 샘플링하지 않음 |

### 5.3 가져오기

| 이벤트 | 필수 | 설명 |
| --- | --- | --- |
| `asr_readiness_checked` | `provider`, `blocked`, `has_subtitle` | 데스크톱 화면에서 `provider` / `code` / `has_subtitle` / `blocked`가 바뀔 때 보내고, 같은 상태의 반복 탐침은 보내지 않음. 백엔드가 가져오기를 접수할 때도 각각 한 번 보냄. `code`가 있으면 담음 |
| `studio_import_requested` | `source_type`, `material_origin` | 사용자 제출 |
| `studio_import_accepted` | 위와 같음 | 백엔드가 프로젝트를 만듦 |
| `studio_import_request_failed` | `error_code` | 프로젝트를 만들지 못함 |

### 5.4 처리 단계

| 이벤트 | 필수 | 설명 |
| --- | --- | --- |
| `studio_screen_finished` | `outcome` | 1차 선별 끝. 실패 시 `error_code`+`failure_stage` 필수 |
| `llm_request_finished` | `provider`, `kind`, `outcome`, `duration_ms` | **진단**, 모델 호출마다. 실패 시 `upstream_error_type`, `failure_stage`, `http_status`를 담음. 같은 서비스 제공자에서 후보를 바꿀 때 `degrade_count`를 담음 |

단계 세부는 run의 `failure_stage`로 보고, pipeline step마다 finished 이벤트를 새로 만들지 않습니다.

### 5.5 출력

자동 출력과 제작 확정은 두 개의 제품 경로이며, **둘 다 한 번의 출력 시도로 셉니다**.

| 이벤트 | 필수 | 설명 |
| --- | --- | --- |
| `studio_confirm_requested` / `_accepted` | `analysis_mode` | 제작 확정 경로 전용 |
| `studio_generation_finished` | `outcome` | 자동 출력 최종 상태: `success` / `partial` / `error`. 선택 항목 `trigger`(`initial` / `retry` / `variant_retry`, 백엔드 영수증에서 가져옴). 열거값에 아직 `append_platform`이 있지만 1.5.7은 이 값을 만들지 않음: 플랫폼 추가는 1.5.9로 미룸. **M1**은 추가로 `source_duration_sec`, `platform_count`, `is_first_success_device`(이 기기에서 이전에 generation 성공이 없음, 실패여도 보냄), `attempt_index_on_device`(이 기기 기준 1부터, attempt_id 기준 멱등)를 보냄. `eta_initial_min` / `resumed_from` / `retry_kind`(X2: `same`|`switch_model`|`after_install`)는 카탈로그에 비어도 되는 값으로 등록됨. 프론트엔드 재시도 경로는 이미 `retry_kind`를 보냄 |
| `studio_production_finished` | `outcome` | 제작 확정 최종 상태 |

실패 시 둘 다 `error_code`, `failure_stage`가 반드시 있어야 합니다. 모델 실패는 `provider`, `base_url_host`, `upstream_error_type`, `http_status`, `billable_calls_before_failure`를 더합니다. 신원은 **이번 run에서 실제로 호출한 것**을 기준으로 하며, 설정 화면에 마지막으로 저장된 값을 쓰지 않습니다.

다중 대상 시도(R23 #228)에 실패 원인이 여러 개면 `error_code` / `upstream_error_type`은 주 원인(제품 쪽 우선, 같은 종류면 가장 먼저 실패한 것)이고, 나머지 원인은 선택 필드 두 개에 넣습니다. 두 최종 상태 이벤트 모두 담을 수 있으며 `event_catalog.json`의 `optional_properties`에 등록되어 있습니다:

| 필드 | 설명 | 허용 값 목록 | 형식 |
| --- | --- | --- | --- |
| `secondary_error_codes` | 나머지 실패 대상의 `error_code`, 실패 순서대로 | `enums.studio_error_code`에 `http_4xx`/`http_5xx` 추가. 목록에 없으면 `unknown` | 영문 쉼표로 이음, 최대 3개, 공백 없음, 예 `authentication,timeout` |
| `secondary_upstream_error_types` | 앞 필드와 같은 위치의 `upstream_error_type` | `enums.upstream_error_type`. 없거나 목록에 없으면 빈 값 | 영문 쉼표로 이음, 앞 필드와 길이가 같음, 예 `invalid_key,` |

이 두 필드는 진단용이며 성공률 분모 기준에 **들어가지 않습니다**. 화면 안내에 쓰는 `secondary_failure_stages`는 분석 기록에만 있고 보고하지 않습니다.

같은 프로젝트가 연속 두 번 실패하고 마지막 두 번의 `error_code`가 같으면(`workspace.generation.repeat_failure`) 실패 화면의 주 버튼이 진단 패널을 엽니다. 제안 id는 닫힌 집합이며 문구가 아닙니다.

| 이벤트 | 필수 | 설명 |
| --- | --- | --- |
| `diagnose_opened` | `error_code`, `suggestion` | 진단 열기. `suggestion` ∈ `switch_model` / `install_transcription` / `change_material` / `keep_window` / `none` |
| `diagnose_action` | `action` | 사용자가 제안이나 예시를 누름. `action` ∈ `switch_model` / `install_transcription` / `change_material` / `example` |

### 5.6 내보내기 / 다운로드

| 이벤트 | 필수 | 설명 |
| --- | --- | --- |
| `studio_export_requested` / `_accepted` | — | 렌더링 제출 |
| `studio_export_finished` | `outcome` | 렌더링 최종 상태 |
| `studio_download_requested` | `download_mode` | 사용자가 파일을 요청 |
| `studio_download_saved` | `download_mode` | **네이티브 디스크 저장 성공만** |
| `studio_download_failed` | `error_code` | 네이티브 저장 실패 |

브라우저 다운로드는 `requested`만 있으며 전달 성공으로 볼 수 없습니다.

### 5.7 재방문

`user_returned`를 따로 만들지 않습니다. 리텐션은 `app_opened`로 봅니다:

- D1 / D7: 설치 후 1 / 7일째에 다시 `app_opened`가 있는지
- 출력 후 재방문: 처음으로 `studio_generation_finished|studio_production_finished`이면서 `outcome_canon=success`인 이후 7일 안에 다시 `app_opened`가 있는지

### 5.8 발생 지점(파일 + 함수)

전송 계층은 반드시 catch해야 합니다. 추적 실패가 제품 동작을 바꾸면 안 됩니다. 스위치가 꺼져 있거나 key가 없으면 아래 함수는 호출될 수 있지만 **네트워크 요청을 보내면 안 됩니다**(§10.1 참고).

| 이벤트 | 언제 | 파일 | 함수 |
| --- | --- | --- | --- |
| `app_installed` / `app_opened` / `app_updated` | 데스크톱 시작, 설치는 한 번만 보냄 | `frontend/src/analytics/lifecycle.ts` | `trackLaunch` |
| `setup_presented` / `setup_action` | 안내가 실제로 표시됨 / 사용자가 나중에, 설정하러 가기, 스폰서 원클릭 받기를 누르거나 기타(「其他」)에서 실측 기본 서비스 제공자를 연결 | `frontend/src/features/settings/FirstRunSetup.tsx`, `frontend/src/features/studio/ImportSetupCard.tsx` → `experience.ts` | `trackExperience` |
| `setup_step_done` | 가져오기 영역 설정 카드에서 서비스 제공자 선택, 비밀 키 입력, 빠른 연결 저장을 마침 | `frontend/src/features/studio/ImportSetupCard.tsx` → `experience.ts` | `trackExperience` |
| `import_blocked` | 서비스 제공자를 설정하지 않아 가져오기에서 막힘 | `frontend/src/features/studio/CreativeImport.tsx` | `trackExperience('import_blocked', …)` |
| `settings_section_viewed` | 설정 구역 열기 | `frontend/src/pages/SettingsPage.tsx` | `trackExperience` |
| `provider_configuration_save_*` / `provider_connection_test_*` | 설정 화면 저장 / 연결 테스트 | `frontend/src/analytics/experience.ts` | `beginExperience` |
| `provider_validation_finished` | 저장 전 실제 작은 요청의 최종 상태(라인 B 연결). 같은 결과는 1.5s 안에 반복하지 않음 | `frontend/src/analytics/experience.ts`, 백엔드 `backend/core/llm_emit.py`(예약) | `trackProviderValidation` / `emit_provider_validation_finished` |
| `asr_readiness_checked` | 가져오기 화면 탐침 상태 변화, 그리고 백엔드가 가져오기/1차 선별을 접수 | 프론트엔드 `CreativeImport.tsx` → `studio.ts`, 백엔드 `backend/services/studio/jobs.py` | `trackAsrReadiness` / `emit_asr_readiness_checked`(`inspect_project`) |
| `model_discovery_*`(`trigger=edit`) | 연결 필드가 실제로 바뀐 뒤 1.5s, 화면마다 최대 한 쌍. 방금 불러온 문서를 다시 발견하는 것은 edit가 아님 | `frontend/src/features/settings/useModelSettings.ts` → `experience.ts` | `beginDebouncedEditDiscovery` |
| `model_settings_load_*` | 화면마다, 불러온 문서마다 최대 한 쌍. 실패해도 보냄 | 위와 같음 | `claimModelSettingsLoad` |
| `$pageview` | 브라우저 라우트가 바뀔 때만 보냄. Tauri / `tauri.localhost`는 보내지 않음. 자동 pageview는 꺼 둠 | `frontend/src/analytics/posthog.ts` | `trackPageview` |
| `studio_import_requested` / `_accepted` / `_request_failed` | 사용자가 가져오기 제출 | `frontend/src/analytics/studio.ts` | `observeStudioOperation('studio_import', …)` |
| `studio_screen_finished` | 관찰기가 1차 선별 최종 상태를 봄 | `frontend/src/analytics/workflow.ts` | `WorkflowTracker.observeStudio` |
| `llm_request_finished`(text) | `LLMProvider.call`이 반환하거나 예외를 던질 때마다 | `backend/core/llm_providers.py` → `llm_emit.py` | `LLMProvider.__init_subclass__` 래핑 → `observe_provider_call` → `request_finished` |
| `llm_request_finished`(vision) | `vision_call`이 끝날 때마다 | `backend/services/studio/intelligence.py` | `vision_call` → `emit_vision_request` |
| `degrade_count`(요청 단위 + run 단위) | 같은 서비스 제공자에서 다음 후보로 바꿀 때 +1 | `backend/core/llm_manager.py` → `llm_emit.py` | `note_same_provider_degrade` → `increment_degrade_count`. R1의 강등 루프는 이 훅만 호출 |
| run 단위 필드(기존 출력 최종 상태에 붙이고 이벤트 이름은 바꾸지 않음) | `studio.json`에 실패/부분 성공 신원을 씀 | `backend/services/studio/store.py` | `write` → `_ensure_failure_identity` + `_attach_run_telemetry`, 컨텍스트 `llm_emit.track_run` |
| `studio_generation_finished` / `studio_production_finished` | 관찰기가 출력 최종 상태를 봄(snapshot의 run 필드를 읽음) | `frontend/src/analytics/workflow.ts` + `observer.ts` | `observeStudio` / `startWorkflowObserver` |
| `studio_confirm_*` | 사용자가 제작 확정 | `frontend/src/analytics/studio.ts` | `observeStudioOperation('studio_confirm', …)` |
| `studio_export_*` | 렌더링 제출/완료 | `studio.ts` + `workflow.ts` | `observeStudioOperation` / `observeStudio` |
| `studio_download_requested` / `_saved` / `_failed` | 사용자가 파일 요청, **네이티브 디스크 저장일 때만** saved를 보냄 | `frontend/src/analytics/studio.ts` | `studioDownloadRequested` / `observeStudioDownload` |
| `studio_qa_checked` | 렌더링 프로세스가 QA를 마침 | `backend/services/studio/qa/telemetry.py` | `emit_checked`(봉투를 덧씌워야 함) |
| `studio_rescreen_*` / `studio_plan_update_*` | 재선별 / 계획 수정 | `frontend/src/features/studio/api.ts` | `observeStudioOperation` |
| `studio_draft_create_*` / `studio_draft_save_*` / `studio_draft_duplicate_*` | 초안 | 위와 같음 | `observeStudioOperation` |
| `studio_rewrite_*` | 다시 쓰기(instruction 본문은 보고하지 않음) | 위와 같음 | `observeStudioOperation` |
| `studio_analysis_preferences_*` | 분석 선호 | 위와 같음 | `observeStudioOperation` |
| `studio_framing_install_*` / `studio_framing_install_finished` | 프레이밍 런타임 | `api.ts` + `observer.ts` | `observeStudioOperation` / `emitOnce` |
| `studio_platform_append_*` / `studio_platforms_selected` | 플랫폼 추가 / 선택 | `api.ts` / `studio.ts` | `observeStudioOperation` / `trackQuickOutputPlatforms` |
| `studio_post_save_*` | 게시 문구 저장(본문은 보고하지 않음) | `api.ts` | `observeStudioOperation` |
| `studio_variant_*` / `studio_cover_*` / `studio_auto_frame_*` | 변형 / 표지 / 프레이밍 | `api.ts` + `workflow.ts` | `observeStudioOperation` / `observeStudio` |
| `output_branding_save_*` | 설정 화면 엔딩 스위치 | `frontend/src/features/settings/OutputBrandingSetting.tsx` | `beginExperience` |
| `feedback_opened` / `feedback_dismissed` / `feedback_submitted` | 피드백 열기/닫기와 제출 | `frontend/src/analytics/feedback.ts` | `trackFeedbackOpened` / `Dismissed` / `submitFeedback`. 제출은 사용자가 직접 쓰는 기능: `text` / 선택 항목 `contact`를 담고, `/capture/`로 보낼 수 있으며, 통계 스위치를 보지 않음. 화면에서 PostHog를 거친다고 알려야 함 |
| `mcp_tool_called` / `mcp_job_finished` | MCP 도구 | `backend/services/mcp_telemetry.py` | `record` / `_emit`(봉투를 덧씌워야 함, `version`→`app_version`) |
| Sentry `user.id` = PostHog `distinct_id` | 프론트엔드가 익명 ID를 받은 뒤 | `frontend/src/analytics/posthog.ts` → `PUT /settings/analytics-identity` → `qa/telemetry.py` → `sentry_setup.py` | `publishAnonymousId` / `remember_distinct_id` / `sync_anonymous_user`, 프론트엔드 `setAnonymousUser` |

`llm_request_finished`, run 단위 필드, `asr_readiness_checked`, 신원 맞추기, schema 검증은 라인 A 순수 추적 PR이 연결해야 할 부분입니다. 연결 위치는 이 표를 기준으로 하며 다른 입구를 만들면 안 됩니다. `prompt` / `input_data` / 전사 본문은 호출된 함수 안에만 두고 전송 계층에 넘기면 안 됩니다.

---

## 6. 핵심 지표 기준

기준 **v4**. 기간은 고정 UTC 날짜 매개변수 `{date_from}`(포함) / `{date_to}`(미포함)을 씁니다(어떤 버전을 보고할 때는 보통 배포일부터 7일). 필터:

```
analytics_environment = production
runtime = desktop                      -- 주 지표, web은 따로 나열 가능
person_id NOT IN COHORT {internal_cohort_id}
-- version_releases에 있는 버전은 배포 시각 하한(포함)을 추가:
--   timestamp >= toDateTime(released_at, 'UTC')
-- 1.5.7의 released_at은 매개변수 {release_1_5_7}. Promote를 실행한 사람이 GitHub Release
-- published_at(UTC, YYYY-MM-DDTHH:MM:SSZ)을 'YYYY-MM-DD HH:MM:SS'로 바꿔 PostHog insight에 넣고,
-- 저장소에는 쓰지 않음. 빈 문자열이면 그 버전은 일단 전부 제외.
-- 1.5.6 이하는 표에 없음.
```

필터에 `app_version`을 고정해 쓰지 않습니다. 버전별로 볼 때는 [`success_rate.sql`](success_rate.sql) 그림 5를 씁니다(`app_version`마다 한 줄, 시도별 / 흐름별, 전체 / 제품, partial-delivery 비율. 흐름은 마지막 attempt의 버전으로 묶음). 표 `version_releases`에 있는 버전은 정식 배포 이후(배포 시각 포함)의 이벤트만 집계합니다.

`partial`은 출력 미성공으로 셉니다(분자는 `outcome_canon=success`만 인정). 따로 **partial-delivery 비율** = `partial` 횟수 / 제품 기준 분모를 나열합니다.

분모가 0이면(드문 날짜, 버전 또는 빈 기간) 모든 비율은 NULL을 반환합니다(`nullIf(분모, 0)`). NaN이나 0을 반환하지 않습니다. 운영 대시보드(PostHog insight)는 병합 후 이 저장소 SQL로 동기화합니다. 동기화 전에는 운영 중인 옛 SQL이 분모 0일 때 여전히 NaN을 보일 수 있습니다. 예시→실제 출력 전환(`production_results.sql` 04)은 예시 기기와 실제 출력 양쪽 모두 내부 cohort(641509, 현재 빈 명단이라 결과는 같음)를 제외합니다.

### 6.1 성공률(v4, 2026-10-16. 주 지표, 목표 ≥95%)

기계 판독 기준: `event_catalog.json` → `attribution.success_rate_v4`. SQL: [`success_rate.sql`](success_rate.sql)(둘은 반드시 일치해야 하며 테스트가 있음).

- **한 번의 시도(attempt)** = `studio_generation_finished` / `studio_production_finished`를 `attempt_id`로 중복 제거한 뒤 마지막 한 줄(`attempt_id`가 없는 과거 행은 이벤트 uuid로 셈). 재시도는 새 attempt입니다.
- **한 번의 흐름(flow)** = `retry_of`를 따라 재시도 사슬의 뿌리까지 거슬러 올라가(최대 4단계) 뿌리 attempt의 `flow_id`를 흐름 키로 씁니다. 결과는 그 흐름 / 재시도 사슬의 **마지막** attempt를 씁니다(최종 결과 기준). "마지막"의 정렬 키는 `(attempt_sequence, leaf, ts)`입니다: 먼저 최종 상태 이벤트의 `attempt_sequence`(백엔드 영수증 `sequence`, 프로젝트 안에서 엄격히 증가, #419. 번호가 없으면 0으로 보며, 번호가 있는 attempt는 항상 옛 attempt 뒤에 옴), 다음으로 `leaf`(`retry_of` 사슬 끝 = 더 이상 재시도되지 않은 것), `ts`(관찰 시각)는 동점 처리에만 쓰며, 이벤트가 순서 없이 도착해도 결과는 바뀌지 않습니다(R25 #346). **옛 데이터(#419 이전, `attempt_sequence` 없음)**: attempt가 하나인 흐름과 `retry_of` 사슬이 온전한 흐름은 평소처럼 계산하며 결과는 변경 전과 같습니다. 같은 flow에 attempt가 여러 번 있는데 어느 것이 마지막인지 사슬로 증명할 수 없는(사슬 끝이 여러 개) 흐름은 알 수 없음으로 기록하고, 그림 1 / 그림 5의 흐름 분자·분모에 넣지 않으며 `unknown_flows`로 따로 출력합니다. attempt 단위 성공률은 영향을 받지 않습니다(R26 #362). `retry_of` = 재시도된 attempt의 `attempt_id`(실패 상태의 다시 시도(「重试」) 버튼이 만듦). **#416과의 관계**: #416의 SQL은 `coalesce(retry_of, '')`를 쓰고 `attempt_sequence`가 없으면 0으로 봅니다. `retry_of`가 없으면 최종 상태마다 각자 flow가 되어 사슬로 잇지 않고 오류도 내지 않으므로, #416은 RC에 단독으로 병합할 수도 있고 #419보다 먼저 병합할 수도 있습니다. 이 PR에서 처음으로 `retry_of`와 `attempt_sequence`를 보냅니다. 그 전까지 흐름 비율은 시도별 비율과 같으며(각자 flow), 「재시도 사슬의 마지막」이 아닙니다. 대시보드에서 재시도 사슬의 마지막을 쓰려면 이 PR이 병합된 뒤의 `success_rate.sql`을 씁니다.
- **한 사람** = `person_id`(`distinct_id` / 기기가 아님).
- **기간** = 고정 UTC 날짜 매개변수 `{date_from}`(포함) / `{date_to}`(미포함). 더 이상 `now() - 7d`를 쓰지 않습니다.
- **필터** = `analytics_environment = production`, `runtime = desktop`, 내부 cohort `{internal_cohort_id}` 제외(450605는 641509). 표 `version_releases`에 있는 버전은 배포 시각 하한을 추가합니다: `{release_1_5_7}`은 Promote를 실행한 사람이 SQL을 붙여 넣을 때 채웁니다. GitHub Release `published_at`(UTC, `YYYY-MM-DDTHH:MM:SSZ` 형태)을 `'YYYY-MM-DD HH:MM:SS'`로 씁니다(`T`와 `Z`를 빼고, 그 시각 포함). 빈 문자열이면 그 버전은 전부 집계하지 않습니다. 1.5.6 이하는 표에 없습니다.
- **전체 성공률** 분모는 명확한 사용자 행동만 제외합니다: `outcome = cancelled`; `error_code ∈ (authentication, llm_auth_invalid, invalid_key, insufficient_quota, llm_not_configured, cancelled, user_cancelled)`; `upstream_error_type ∈ (invalid_key, insufficient_quota, permission_denied)`.
- **제품 성공률**은 전체 기준에서 추가로 제외합니다: `error_code ∈ (connection, source_too_short, source_no_audio, source_unreadable, source_blocked, source_not_found)`.
- 두 기준 모두 **제품 실패**로 세는 것(제외 안 함): `whisper_not_installed`, `service_restarted`, `model_not_found`, `bad_endpoint`.
- 각 기준마다 **시도별**과 **흐름별** 두 비율을 보고합니다. `outcome_canon = success`는 모두 성공으로 세고 오류 필드는 무시합니다.

서비스 제공자별로 나눌 때는 이벤트의 `provider`(이번 run의 카탈로그 slug)를 쓰며, 「마지막으로 저장한 provider」로 근사하는 것은 **금지**합니다.

### 6.1a M1 분석 차원(한 번에 성공 / 한 번도 성공 못 함 / provider별)

`studio_generation_finished`(M1부터)는 이 기기 차원을 담아 그림 7–9와 릴리스 비교에 씁니다:

| 필드 | 의미 |
| --- | --- |
| `source_duration_sec` | 정산 시점의 `plan.source_duration`을 초 단위 정수로 |
| `platform_count` | 이번 요청의 플랫폼 수(원래 요약에 있었고, 카탈로그에 추가 등록) |
| `is_first_success_device` | 이 기기에서 이 attempt **이전**에 generation 성공이 한 번도 없음. 실패/partial이어도 보냄 |
| `attempt_index_on_device` | 이 기기 generation 최종 상태의 1부터 시작하는 순번. `attempt_id` 기준 멱등(`generation-device-attempts.json`, `terminal-outbox.json`과 같은 폴더) |

**한 번에 성공 비율** = 기간 안에 `attempt_index_on_device = 1`이 있는 기기 중 그 첫 attempt의 `outcome`이 성공인 비율. **한 번도 성공 못 함 비율** = 기간 안에 출력 최종 상태가 있는 기기 중 기간 안에 성공이 한 번도 없는 비율. provider별 기기 성공률은 그림 9 / F1 새로고침 스크립트를 봅니다(제품 기준 제외 항목은 그림 1의 `user_x`와 같음).

`eta_initial_min`(R1), `resumed_from`(R3: `none`|`subtitle`|`step1`…`step4`)은 콘텐츠 파이프라인 이어서 실행 시 generation에 쓰여 `studio_generation_finished`와 함께 보내집니다. `retry_kind`(X2: `same` / `switch_model` / `after_install`)는 프론트엔드 `studioApi.retry` / `retryOutputVariant`가 `studio_rescreen` / `studio_variant_retry`와 함께 보내며, `studio_generation_finished`에 비어도 되는 값으로 등록되어 있습니다.

### 6.2 사람별 첫 출력 성공률

`person_id`별로 기간 안의 첫 **유효** attempt(해당 기준: 전체 / 제품)를 가져와, `success`면 분자 +1. 유효 attempt가 없는 사람은 분모에 넣지 않습니다.

「성공한 적 있는 사람 수 / 앱을 연 사람 수」를 이 지표로 내세우지 마세요. 그것은 활성화이지 첫 출력 성공률이 아닙니다.

### 6.3 퍼널(보조, 6.1을 대신하지 않음)

같은 `person_id`, 고정 UTC 기간 `{date_from}` / `{date_to}`(§6.1과 같음), 단계 사이에 대기를 요구하지 않습니다:

1. `app_opened`
2. `provider_validation_finished`이면서 `result=success`(1.5.7 라인 B 출시 전에는 임시로 `provider_connection_test_finished`이면서 `outcome_canon=success`)
3. `studio_import_accepted`
4. `studio_screen_finished`이면서 `outcome ∈ (recommended, auto_started, manual)`
5. 출력 최종 상태 `outcome_canon=success`
6. **저장(save)**: `studio_download_saved`(네이티브 다운로드 디스크 저장, `artifact_id` 포함) 또는 `studio_export_finished`이면서 `outcome_canon=success`(`artifact_id` 포함). 브라우저 안 다운로드, `studio_download_failed`, `artifact_id`가 없는 행은 저장으로 세지 않습니다. `person_id`별로 한 번 셉니다.

단계별 전환은 퍼널 차트로 보고, 진단 이벤트를 주 퍼널에 끼워 넣지 않습니다.

---

## 7. PostHog 성공률 대시보드 설정

새 대시보드를 만들며, 이름은 **AutoClip｜1.5.7 출력 성공률**을 권장합니다. 2026-09-30 Studio V2 대시보드의 과거 기준은 바꾸지 않습니다. 프로젝트: `450605`.

공통 필터(모든 insight에 추가, v4):

- 이벤트 속성 `analytics_environment = production`, `runtime = desktop`
- 내부 cohort `{internal_cohort_id}` 제외(450605는 641509)
- 날짜: 고정 UTC 구간 `{date_from}` / `{date_to}`, 차트 제목에 적음. 이동 7일은 쓰지 않음
- `version_releases`: 1.5.7은 `{release_1_5_7}` 및 그 이후 이벤트만 집계. Promote를 실행한 사람이 GitHub Release `published_at`(UTC, `YYYY-MM-DDTHH:MM:SSZ`)을 `'YYYY-MM-DD HH:MM:SS'`로 바꿔 insight에 붙여 넣음. 빈 문자열이면 이 버전은 일단 전부 제외. 1.5.6 이하는 표에 없음
- `app_version` 필터는 넣지 않고, 버전별로는 그림 11(`success_rate.sql` 그림 5)을 봄

| # | 그림 | Insight 유형 | 이벤트 | 필터 / 분해 | 공식 또는 읽는 법 |
| --- | --- | --- | --- | --- | --- |
| 1 | 일별 시도별 / 흐름별 성공률(전체 + 제품) + partial-delivery 비율 | SQL insight | `studio_generation_finished` + `studio_production_finished` | `success_rate.sql` 그림 1 | attempt 중복 제거, flow는 `retry_of`를 따라 마지막 attempt를 씀, 분모는 §4.3 v4 |
| 2 | 사람별 첫 출력 성공률 | SQL insight | 위와 같음 | `success_rate.sql` 그림 2 | `person_id`(`distinct_id` 아님)별 첫 유효 attempt |
| 3 | 서비스 제공자별 시도별 성공률 | SQL insight, `provider`로 그룹 | 위와 같음 | 그림 1의 base / c에 `provider` 추가 | 이벤트의 run `provider` slug. 설정 화면 provider를 쓰지 않음 |
| 4 | `failure_stage` × `error_code` × 귀속별 | SQL insight | 실패한 출력 최종 상태(attempt 중복 제거) | `success_rate.sql` 그림 3 | 표. `unexpected`는 `llm_request_finished`로 파고들어야 함 |
| 5 | `upstream_error_type`별 | Trends | `llm_request_finished` | `outcome=error`, breakdown `upstream_error_type`, `provider` | 진단용, 6.1 분모가 아님 |
| 6 | 설정→실행 가능 | Funnel | `app_opened` → `provider_validation_finished` (`result=success`) → `studio_import_accepted` | 운영 + 버전 | 라인 B 출시 후 주로 봄 |
| 7 | 가져오기→출력 | Funnel | `studio_import_accepted` → `studio_screen_finished` → 출력 `outcome_canon=success` | `material_origin=user` | 실제 소재, sample 제외 |
| 8 | 출력→디스크 저장 | Funnel | 출력 `outcome_canon=success` → `studio_download_saved` | `download_mode=native` | 브라우저 다운로드는 넣지 않음 |
| 9 | D7 재방문 | Retention | `app_opened` | 시작 이벤트 `app_installed` 또는 첫 출력 성공 | 첫째 열 D1, 일곱째 열 D7 |
| 10 | 수집 상태 | Trends | 핵심 이벤트 목록 | event별로 열 나눔 | 수집이 없으면 먼저 동의/배포를 확인하고, 제품 실패로 판단하지 않음 |
| 11 | 버전별 성공률 | SQL insight | 그림 1과 같음 | `success_rate.sql` 그림 5 | `app_version`마다 한 줄, 그림 1과 같은 기준 |
| 12 | 한 번에 성공 비율 | SQL insight | 위와 같음 | `success_rate.sql` 그림 7(M1) | 기간 안에 `attempt_index_on_device = 1`이 있는 기기 중 그 첫 attempt가 성공한 비율 |
| 13 | 한 번도 성공 못 함 비율 | SQL insight | 위와 같음 | `success_rate.sql` 그림 8(M1) | 기간 안에 출력 최종 상태가 있지만 기간 안에 성공이 한 번도 없는 기기 비율 |
| 14 | provider별 기기 성공률 | SQL insight | 위와 같음 | `success_rate.sql` 그림 9(M1) | F1 `provider_quality_report`와 같은 형태. F1 JSON은 바꾸지 않음 |

그림 1–4, 11–14의 HogQL은 [`success_rate.sql`](success_rate.sql)을 봅니다(v4: attempt 중복 제거, flow는 `retry_of`를 따라 마지막 attempt, `person_id`, 고정 UTC 기간, 내부 cohort 매개변수, 전체/제품 두 기준, partial-delivery 비율, 버전별). 이 SQL은 CI에서 DuckDB로 합성 데이터에 실제로 실행됩니다(`backend/tests/test_success_rate.py`). 두 벌이 어긋나지 않도록 이 문서에는 SQL을 더 복사하지 않습니다.

검토용 SQL 사본은 `docs/analytics/success_rate.sql`에 둡니다(이 규범과 함께 반영). 운영 대시보드를 만든 뒤 insight 링크를 이 절에 다시 적으며, [`dashboards-20260930/README.md`](dashboards-20260930/README.md)를 본뜹니다.

---

## 8. 기존 이벤트 점검과 이전

점검 범위: `origin/main`의 프론트엔드 `captureBusinessEvent` / `posthog.capture` / `observeStudioOperation` / `observeOperation` / `beginExperience` / `emitOnce` / `events.ts` wrapper, 백엔드 `qa.telemetry` / `mcp_telemetry` / `llm_emit`. `template_telemetry`는 속성만 만듭니다. Tauri/`src-tauri`에는 추적이 없습니다. `$pageview`, `$identify`, PostHog `survey *`는 업무 카탈로그에 넣지 않습니다. 전체 목록은 [`event_inventory.json`](event_inventory.json)을 봅니다.

### 8.1 유지(퍼널이나 진단에 아직 필요)

| 이벤트 | 역할 | 조치 |
| --- | --- | --- |
| `app_installed` / `app_opened` / `app_updated` | 생애주기 | 유지. `os`는 macos/windows/linux만 보고 |
| `setup_*` / `import_blocked` / `settings_section_viewed` | 안내 | 유지 |
| `provider_configuration_save_*` / `provider_connection_test_*` / `model_settings_load_*` / `model_discovery_*` / `output_branding_save_*` | 설정 | 유지. 라인 B 이후에는 주로 `provider_validation_finished`를 봄 |
| `studio_import_*` / `studio_screen_finished` / `studio_confirm_*` / `studio_generation_finished` / `studio_production_finished` | 주 퍼널 | 유지. run 단위 필드 보충(라인 A / #361) |
| `studio_export_*` / `studio_download_*` | 전달 | 유지 |
| `asr_readiness_checked` / `llm_request_finished` / `provider_validation_finished` | 1.5.7 성공률 | 유지 |
| `studio_rescreen_*` / `studio_plan_update_*` / `studio_variant_*` / `studio_cover_*` / `studio_auto_frame_*` | 편집/재시도 | 유지, 주 퍼널에 넣지 않음 |
| `studio_draft_create_*` / `studio_draft_save_*` / `studio_draft_duplicate_*` / `studio_rewrite_*` | 초안/다시 쓰기 | 유지, 주 퍼널에 넣지 않음. 제목/instruction은 보고하지 않음 |
| `studio_analysis_preferences_*` / `studio_framing_install_*` / `studio_platform_append_*` / `studio_platforms_selected` / `studio_post_save_*` | Studio 설정과 패키징 | 유지, 주 퍼널에 넣지 않음 |
| `social_publish_*` | 게시 | 유지. `scheduled`/`inbox`는 success로 세지 않음 |
| `studio_qa_checked` / `studio_template_*` / `studio_output_rated` / `studio_output_shared` | 품질과 패키징 | 유지, 진단. QA는 봉투를 덧씌워야 함 |
| `mcp_tool_called` / `mcp_job_finished` | MCP | 유지, 독립 도메인. 봉투를 덧씌워야 함 |
| `feedback_opened` / `feedback_dismissed` / `feedback_submitted` | 피드백 | 유지. `feedback_submitted`는 사용자가 직접 제출: `text` / 선택 항목 `contact` 허용, `/capture/`로 보낼 수 있음. PostHog 안내 문구가 있어야 함 |
| `example_project_open_*` / `example_project_viewed` | 예시 | 유지. `material_origin=sample`은 실제 출력률에 넣지 않음 |
| `sponsor_link_opened` | 성장 | 유지, 성공률에 넣지 않음. 허용 목록 불리언 `has_tracking_param`을 붙여 외부 링크가 채널 귀속 매개변수를 담았는지 자체 점검 |
| `provider_connection_saved` | 성장 / 공급자 | 유지, 성공률에 넣지 않음. 공급자 연결을 추가하거나 저장할 때 발생하며 `provider`, `is_sponsor`, `sponsor_id`, `came_from_outlink`, `placement`(`home_setup` / `import_card` / `settings`), `base_url_host`만 보고. API Key / 전체 BaseURL / 개인 경로는 절대 담지 않음 |

### 8.2 중복 또는 이름 불일치(이전 / merge)

| 현황 | 문제 | merge / 쿼리 | 전송 중지 |
| --- | --- | --- | --- |
| `provider_test_requested/accepted/request_failed` + `provider_test_finished`(`api.ts` 옛 설정) | `provider_connection_test_*`와 중복, `accepted`가 하나 더 있음 | **`provider_test_*` 폐기**. `requested`→`provider_connection_test_requested`, `finished`→`provider_connection_test_finished`(`failed`→`error`). `accepted`/`request_failed`는 대응 verb가 없어 진단용으로만 씀 | **1.5.7** |
| `import_requested/accepted/request_failed` + `import_finished`(옛 `/projects/upload`) | `studio_import_*`와 병행 | 계속 보내면 `legacy=true` 표시. 퍼널은 `studio_import_*`만 씀 | **1.5.7** |
| `processing_requested/accepted/request_failed` + `processing_started/finished/task_observed` | 옛 콘텐츠 파이프라인, Studio `failure_stage`와 겹침 | 동결, `legacy=true` 표시. 성공률은 읽지 않음 | **1.5.7** |
| `processing_failed` | 단독 실패, run 신원 없음 | 쿼리에서 무시, no-op으로 변경 | **1.5.7**(앞당길 수 있으면 앞당김) |
| `media_download_*` vs `studio_download_*` | 다운로드 두 벌 | 새 전달은 `studio_download_*`만 봄. 옛 편집 화면이 계속 보내면 `legacy=true` 표시 | **1.5.7** |
| `publish_export_requested/accepted/request_failed` + `publish_export_finished`(`api.ts` 옛 게시 내보내기) | `studio_export_*` / `social_publish_*`와 병행, 규범에서 이전에 빠져 있었음 | **폐기.** 쿼리: `publish_export_requested`→`studio_export_requested`, `publish_export_finished`→`studio_export_finished`(`outcome`은 §2.3에 따름). 새 게시는 `social_publish_*`를 봄. `legacy=true` 표시 | **1.5.7** |
| `clips_exported` | 이름은 내보내기 성공 같지만 실제로는 옛 다운로드 실행 | 쿼리에서 무시, 북극성으로 쓰지 않음 | **1.5.7** |
| `video_imported` | `studio_import_accepted`와 중복 | 쿼리에서 무시 | **1.5.7** |
| `api_key_configured` | key를 저장하면 바로 보냄 | `provider_configuration_save_finished` + `provider_validation_finished`를 씀. 코드에 호출 지점이 이미 없음 | **1.5.7** wrapper 삭제 |
| `example_project_opened` | 너무 일찍 발생 | 이미 `example_project_open_*` / `example_project_viewed`로 대체됨. 코드에 호출 지점이 이미 없음 | **1.5.7** wrapper 삭제 |
| `outcome=completed` vs `success` | 성공 값 두 벌 | 쿼리는 §2.3 `outcome_canon`을 씀 | 생산자는 **1.5.7**부터 규범값만 보냄 |
| `os=darwin/win32` vs `macos/windows` | 시스템 이름 두 벌 | 쿼리는 §4.4 `os_canon`을 씀 | 생산자는 **1.5.7**부터 규범값만 보냄 |
| `version` vs `app_version` | 생애주기 / MCP가 아직 `version`을 담음 | `coalesce(app_version, version)` | **1.5.7** `version` 전송 중지 |
| `error_type` vs `upstream_error_type` | 라인 A 검증 훅이 한때 `error_type`을 썼음 | **`upstream_error_type`만 보고** | 이미 금지 |

`legacy=true`: 위 표의 이벤트는 1.5.7에서 전송을 멈추거나 모든 이벤트에 이 불리언을 답니다. Studio 경로에는 절대 달지 않습니다. #361은 옛 이벤트를 고치지 않습니다.

### 8.3 쓸모없거나 오해하기 쉬움(폐기)

| 이벤트 | 이유 | 전송 중지 | 코드 삭제 |
| --- | --- | --- | --- |
| `clips_exported` | 의미 오류 | 1.5.7 | 1.5.7 |
| `video_imported` | Studio 가져오기로 대체됨 | 1.5.7 | 1.5.7 |
| `processing_failed` | 단계 없음, 귀속 없음 | 1.5.7 | 1.5.7 |
| `api_key_configured` | 출력 가능 여부를 나타내지 못함 | 이미 안 보냄 | 1.5.7 |
| `example_project_opened` | 이미 대체됨 | 이미 안 보냄 | 1.5.7 |
| `provider_test_*` | `provider_connection_test_*`로 대체됨 | 1.5.7 | 1.5.7 |
| `publish_export_*` | `studio_export_*` / `social_publish_*`로 대체됨 | 1.5.7 | 1.5.7 |
| `import_*` / `processing_*` / `media_download_*`(옛 경로) | Studio로 대체됨 | 1.5.7 | 1.5.7 |

전송을 멈춘 뒤 대시보드는 `event not in (...)`으로 거릅니다. PostHog에서 폐기 이벤트를 숨깁니다. #361은 **삭제도 이름 변경도 하지 않습니다**.

### 8.4 빈 곳(이 규범이 채우라고 요구, 라인별로 반영)

| 빈 곳 | 담당 | 상태 |
| --- | --- | --- |
| 모델 단건 `llm_request_finished` | 라인 A #361 | 코드 작성 완료, 규범 확정 후 병합 |
| run 단위 provider/오류 신원 | 라인 A #361 | 위와 같음 |
| `asr_readiness_checked` | 라인 A #361 | 위와 같음 |
| Sentry / PostHog id 맞추기 | 라인 A #361 | 위와 같음 |
| `provider_validation_finished` 연결 | 라인 A가 예약, 라인 B가 호출 | 전송 함수 예약됨 |
| 백엔드 라인 A 이벤트에 봉투 보충 | 라인 A #361 | 필드 추가. 이미 있는 `darwin`/`win32`는 고치지 않음 |
| 이벤트 카탈로그를 이 목록과 대조 | 라인 A #361 + `check_tracking_inventory.py` | catalog가 inventory를 반드시 덮어야 함 |
| QA / MCP / 피드백 공통 봉투, `version`→`app_version` | 1.5.7 정리 PR | §12.1 T3 / T4 |
| feedback 안내 문구(PostHog를 거쳐 `text`/`contact` 전달) | #361 | Kris: 사용자가 직접 제출하는 것이며 개인정보 유출이 아님 |
| 옛 이벤트 전송 중지 또는 `legacy=true` 표시, 죽은 wrapper 삭제 | 1.5.7 정리 PR | §12.1 T5 |
| `os` / `outcome` / `app_version` 생산자 통일 | 1.5.7 정리 PR | §12.1 T1 / T2 / T3 |
| `backend_exit`(#1 이어서 실행) | 1.5.9 | 이번 버전에서는 보내지 않음 |
| 운영 대시보드 insight | 추적이 출시된 뒤 담당자가 만듦 | 이 문서 §7 |

---

## 9. 검증 계약

[`event_inventory.json`](event_inventory.json)은 이 규범의 기계 판독용 목록(단일 출처)입니다. #361의 `event_catalog.json`은 생산자 등록표입니다: 필드, `required`, `enums`, 개인정보 fixture는 catalog에 있고, **이벤트 이름과 status는 inventory와 반드시 일치해야 합니다**. `scripts/check_tracking_inventory.py`는 catalog가 있으면 양방향으로 대조하며, 어긋나면 실패입니다. `backend.__version__ >= 1.5.7`이면 같은 스크립트가 생산자도 훑어 §12.1의 다섯 가지 검수를 강제합니다.

다음 경우 검증 테스트는 반드시 실패해야 합니다:

1. 생산자에 **미등록** 업무 이벤트 이름이 나타남(`captureBusinessEvent`, `_post_event`, `qa.telemetry`의 `event` 필드).
2. 등록된 이벤트의 한 번 전송에 **필수 필드가 빠짐**(카탈로그의 `required`, `required_when` 포함).
3. 필드 값이 닫힌 집합(`enums`)에 없거나 타입이 맞지 않음.
4. 페이로드에 금지 **속성 이름** 또는 금지 **속성 값**이 있음(§10–§11). sanitize 뒤에도 이런 값이 남아 있거나, sanitize하지 않고 보내면 모두 실패입니다.

`event_catalog.json`의 `privacy`는 테스트가 바로 읽을 수 있어야 하며, 최소한 다음을 포함합니다:

```json
{
  "forbidden_keys": [
    "api_key", "authorization", "password", "prompt", "caption",
    "transcript", "transcription", "subtitle_text", "title", "video_title",
    "filename", "file_name", "file_path", "path", "base_url"
  ],
  "forbidden_substrings": [
    "sk-", "bearer ", "api_key=", "token=",
    "/Users/", "/home/", "C:\\Users\\", "C:/Users/"
  ],
  "forbidden_value_patterns": [
    "https?://\\S+/\\S+",
    "(?i)\\.(mp4|mov|mkv|webm|m4a|mp3|wav|srt|vtt|ass)$"
  ],
  "forbidden_value_samples": [
    "sk-abc123deadbeef",
    "/Users/xxx/Movies/talk.mp4",
    "C:\\Users\\xxx\\Videos\\interview.mov",
    "我的旅行vlog",
    "talk.mp4",
    "大家好今天我们来聊",
    "Write a viral title for:"
  ]
}
```

아래 fixture는 `validate_event("llm_request_finished", payload)`(또는 등록된 아무 이벤트)에서 **반드시 실패해야 합니다**. 정상 기준 페이로드는 열거값/개수만 담으며, 여기에 한 줄만 덧붙여도 빨간불입니다:

| # | 덧붙이는 것 | 막는 종류 |
| --- | --- | --- |
| 1 | `"api_key": "sk-abc123deadbeef"` | key(속성 이름 + 값) |
| 2 | `"authorization": "Bearer sk-abc"` | key |
| 3 | `"model": "sk-abc123deadbeef"` | 허용된 필드에 key가 나타남 |
| 4 | `"path": "/Users/xxx/Movies/talk.mp4"` | 사용자 이름이 들어간 로컬 경로(macOS) |
| 5 | `"file_path": "C:\\Users\\xxx\\Videos\\interview.mov"` | 사용자 이름이 들어간 로컬 경로(Windows) |
| 6 | 아무 문자열 값에 `/Users/xxx` 또는 `C:\\Users\\xxx`가 들어 있음 | 경로가 아무 필드에 스며듦 |
| 7 | `"title": "我的旅行vlog"` 또는 `"filename": "talk.mp4"` | 영상 제목 / 파일 이름 |
| 8 | `"caption": "大家好今天我们来聊"` | 전사 / 자막 |
| 9 | `"prompt": "Write a viral title for:"` | 프롬프트 |
| 10 | `"transcript": "大家好今天我们来聊"` | 전사 텍스트 |
| 11 | `"base_url": "https://api.openai.com/v1/chat/completions"` | 전체 URL. `base_url_host`만 허용 |
| 12 | `"base_url_host": "https://api.openai.com/v1"` | host 필드에 아직 scheme/path가 있음 |

테스트 위치: `scripts/check_tracking_inventory.py`, `backend/tests/test_event_catalog.py`, `frontend/tests/event-catalog.test.cjs`. 새 이벤트를 추가하면 이 문서, `event_inventory.json`, (#361부터) `event_catalog.json`과 테스트를 함께 고쳐야 합니다.

`$` 접두사, PostHog survey 이벤트, 그리고 테스트에서 일부러 쓰는 가짜 이름(`disabled`, `test`)은 카탈로그에 없으며 검사에서 제외합니다.

---

## 10. 개인정보 필수 요구 사항(PM / Kris)

보고 내용에는 절대 **key**, **사용자 이름이 들어간 로컬 경로**(`/Users/xxx`, `C:\Users\xxx`), **영상 제목 / 파일 이름**, **전사 텍스트**, **프롬프트**가 있으면 안 됩니다. `base_url`은 **host만 남깁니다**(로컬/내부망은 `local`로 기록). 이 다섯 종류의 값이 아무 속성 이름이나 아무 문자열 값에 나타나면 schema 검증은 반드시 실패해야 합니다.

제품은 기본적으로 추적을 켭니다. 사용자가 끄거나 빌드에 PostHog key가 설정되지 않았으면 **업무 이벤트는 단 하나도 네트워크로 나가면 안 됩니다**.

**`feedback_submitted` 예외(`user_submitted`, Kris, 2026-10-14):** 사용자가 보내기(「发送」)를 누르는 것은 그 말을 직접 우리에게 넘기는 것이지 몰래 수집하는 것이 아닙니다. 이 이벤트는 `text`와 선택 항목 `contact`를 담을 **수 있고**, `/capture/`에 POST할 **수 있으며**, 익명 통계 스위치를 **보지 않습니다**. `scripts/ingest_app_feedback.py`가 이 두 열을 읽어 GitHub Issue / Discussion을 자동으로 열며, 이 경로는 유지합니다. PostHog key가 없거나 네트워크가 실패할 때만 미리 채운 GitHub 페이지를 엽니다. 화면에 반드시 다음을 적어야 합니다: 내용과 연락처는 개발자에게 전송되어 답변과 GitHub Issue 생성에 쓰입니다. `feedback_opened` / `feedback_dismissed`는 본문을 담지 않습니다. 그 밖의 자동 수집 이벤트는 여전히 사용자 본문, 이메일, 자유 텍스트를 보고하면 안 됩니다.

### 10.1 스위치를 껐을 때의 동작

| 스위치 | 저장 위치 | 끈 뒤 |
| --- | --- | --- |
| 설정 화면 사용 분석(「使用分析」) | 프론트엔드 `setAnalyticsEnabled(false)` → `localStorage` 키 `autoclip.analytics.optOut=true` | `isAnalyticsEnabled()`가 false, `captureBusinessEvent`는 바로 return, `posthog.opt_out_capturing()`, flag 네트워크 중지, `syncSentryUser(null)`, `PUT /settings/analytics-identity`를 **더 이상 하지 않음**, 관찰기 `workflow.clear()` |
| `VITE_PUBLIC_POSTHOG_KEY` 미설정 | 빌드 | `initAnalytics`가 SDK를 초기화하지 않음, 네트워크 0 |
| `privacy.json`의 `analytics: false` | 데스크톱 데이터 폴더(충돌 보고와 같은 파일) | 백엔드 `qa.telemetry._analytics_allowed()` / MCP 전송 / `llm_emit._post_event` 모두 no-op |
| 충돌 보고는 별도 | `privacy.json` `crash_reports`, 프론트엔드 `autoclip.crashReports.optOut` | 분석 스위치와 독립. 분석이 꺼져 있을 때 Sentry가 PostHog id를 담아 업무 이벤트를 「보충 전송」해서도 안 됨 |

꺼져 있을 때 허용: 생산자 함수 호출, 로컬에서 마스킹 사전 계산, 테스트 fixture 작성. 금지: `us.i.posthog.com`(또는 자체 호스트)에 **업무** capture/identify/flag 전송, 보내지 않은 이벤트를 버퍼에 쌓았다가 나중에 보충 전송. 스위치를 켠 뒤에는 **그 이후** 이벤트만 수집합니다.

예외: 사용자가 보내기를 누른 `feedback_submitted`는 여전히 네트워크로 나갈 수 있으며(§10), 이 스위치를 보지 않습니다.

key가 없는 개발 빌드는 사용자가 끈 것과 똑같이 취급합니다: 운영 데이터를 오염시키지 않습니다.

### 10.2 보고에 절대 나오면 안 되는 것(필수)

| 종류 | 예 | 처리 방법 |
| --- | --- | --- |
| key | `sk-…`, `Authorization`, `Bearer`, `api_key=`, `token=` | 속성 이름은 버림. 아무 문자열 값에 이런 표시가 있으면 키 전체를 버리고 `validate_event` 실패 |
| 사용자 이름이 들어간 로컬 경로 | `/Users/xxx/Movies/talk.mp4`, `C:\Users\xxx\Videos\interview.mov`, `/home/xxx/…` | `path` / `file_path`를 보고하지 않음. 아무 값에 `/Users/`, `/home/`, `C:\Users\`, `C:/Users/`가 있으면 실패 |
| 영상 제목 / 파일 이름 | `我的旅行vlog`, `talk.mp4`, `interview.mov` | title/filename 필드 없음. 허용 목록이 자유 텍스트를 버림. 값이 미디어 확장자와 맞으면 실패 |
| 전사 텍스트 | 자막, 내레이션, `caption`, `transcript`, 「大家好今天我们来聊」 | `has_subtitle: bool`만 보고. 본문 키와 예시 문장은 반드시 실패 |
| 프롬프트 | `prompt`, 모델 system/user 원문, `Write a viral title for:` | `prompt` / `input_data`는 `LLMProvider.call` / `vision_call` 안에만 두고 전송 계층에 넘기지 않음 |
| 전체 URL | `https://api.openai.com/v1/chat/completions?key=…` | 속성 이름 `base_url`은 **금지**. `base_url_host`만 보고하며, 값은 host 또는 `local`만 가능 |

그 밖에 보고하지 않는 것: email, 구체적 IP(로컬/LAN → `local`), 모델 응답 원문, 내부 `project_id` / `run_id` / `job_id`(새 이벤트). Sentry는 `user.id` = `distinct_id`만 맞춥니다.

---

## 11. 필드별 마스킹 방법

구현은 반드시 #354로 병합된 helper를 호출하고, 두 번째 구현을 손으로 만들지 않습니다:

- 백엔드: `backend.core.llm_telemetry.hostname_of_base_url` / `sanitize_model` / `sanitize_*_properties`
- 프론트엔드: `frontend/src/analytics/successRateContract.ts`의 같은 이름 함수. Studio 이벤트는 추가로 `safeStudioProperties`를 거침
- 상위 분류: `backend.core.upstream_errors.classify_upstream_error`(열거값만 이벤트에 씀)

**주 전략은 허용 목록입니다.** 목록에 없는 키는 모두 버립니다. 이것이 제목, 파일 이름, 전사, 프롬프트를 막는 첫 번째 방어선입니다. 두 번째는 §9의 키 이름, 부분 문자열, 확장자, 예시 문장 검사입니다.

| 필드 | 허용 값 | 마스킹 방식 | 필수 금지 사항을 만났을 때 |
| --- | --- | --- | --- |
| `base_url` | **보고하지 않음** | 이 키 금지 | 이 키가 있으면 → 검증 실패 |
| `base_url_host` | 도메인 또는 `local` | `hostname_of_base_url(raw)`: host만 가져옴. scheme / path / query / userinfo는 버림. localhost, 내부망, `0.0.0.0`, `host.docker.internal` → `local` | 입력이 URL, `/Users/xxx`, `C:\Users\xxx`이거나 `sk-`를 포함 → 빈 출력. 그래도 원래 값을 보내면 → 실패 |
| `model` | `^[\w.\-:/]{1,64}$` | `sanitize_model` | `sk-`, 공백, 경로, 제목 포함 → 버림 |
| `provider` | 닫힌 집합(ASR 세 값 포함) | `sanitize_provider` | 자유 텍스트(경로나 제목일 수 있음) → 버림 |
| `kind` / `outcome` / `result` / `finish_reason` / `failure_stage` / `upstream_error_type` / `error_code` / `source_type` / `material_origin` / `download_mode` / `analysis_mode` / `os` / `runtime` / `analytics_environment` 그리고 `safeStudioProperties`의 다른 열거값 | 각자의 닫힌 집합 | 열거값 검증, 닫힌 집합에 없으면 쓰지 않음 | 제목/전사/경로가 열거 필드에 들어옴 → 닫힌 집합과 맞지 않아 버림. 억지로 써서 보내면 → 실패 |
| `http_status` | 100–599 정수 | 범위로 자름 | 문자열은 받지 않음(URL/경로 방지) |
| `duration_ms` / `*_tokens` / `llm_calls` / `retry_count` / `degrade_count` / `billable_calls_before_failure` / `session_number` | 음이 아닌 정수 | int로 변환 | 딸린 설명 문구는 버림 |
| `has_subtitle` / `blocked` / `ok` | 불리언 | `bool()` | 자막 내용은 **보고하지 않음** |
| `code`(ASR) | `^[a-z][a-z0-9_]{1,64}$` | 준비 탐침 code만 보고 | 탐침 message / 전사는 버림 |
| `distinct_id` | 익명 ID 정규식 | `ANONYMOUS_ID` | email, `/Users/xxx`, `../` → 거부 |
| `app_version` | `MAJOR.MINOR.PATCH` | `v` 접두사 제거 | 빌드 경로는 버림 |
| `flow_id` / `operation_id` / `attempt_id` / `artifact_id` | `t-[a-z0-9-]{10,100}` | 형식 검증 | 파일 이름, 내부 UUID가 맞지 않으면 버림 |
| `prompt` / `caption` / `transcript` / `title` / `filename` / `path` / `file_path` | **보고하지 않음** | 허용 목록 밖, 전송 전에 삭제 | 남아 있으면 → §9 fixture 실패 |
| 목록에 없는 아무 필드 | — | **버림** | 위와 같음 |

대조:

```
hostname_of_base_url("https://api.openai.com/v1/chat/completions?key=sk-abc")  →  "api.openai.com"
hostname_of_base_url("/Users/xxx/models")                                      →  None
hostname_of_base_url("C:\\Users\\xxx\\AppData\\api")                           →  None
sanitize_model("sk-abc123deadbeef")                                           →  "redacted"
sanitize_model("https://api.openai.com/v1")                                   →  "redacted"
sanitize_llm_request_properties({prompt: "…", title: "我的旅行vlog"})         →  이 두 키가 없음
```

Schema 테스트는 반드시 §9의 fixture 12개로 증명해야 합니다: sanitize 뒤에도 이 다섯 종류의 값이 남아 있거나, sanitize하지 않고 보내면 모두 실패입니다.

---

## 12. 전환 계획(1.5.7 마무리)

이 문서의 날짜 **2026-10-14**를 시작점으로 합니다. **전환기 유지**: 쿼리는 계속 §2.3 / §4.4 매핑을 써서, 이전 내부 테스트 패키지와 더 이른 공개 버전의 `completed` / `darwin` / `win32` / `version`을 덮습니다. 옛 1.5.7 테스트 패키지와 정식 패키지의 성공률은 [`success_rate.sql`](success_rate.sql)의 `{release_1_5_7}` / `version_releases`로 나눕니다: 그 버전의 GitHub Release `published_at`(UTC) 및 그 이후 이벤트만 집계합니다. 이벤트에는 commit이나 빌드 시각이 없습니다. **마무리는 이번 1.5.7 버전에서 합니다**: 이 버전에서 모든 생산자가 규범값만 보내게 하고, 옛 이벤트는 전송을 멈추거나 표시해야 합니다. 생산자 마무리는 달력 날짜에 기대지 않고, 「관찰 기간 연장」에도 기대지 않습니다.

| 시점 | 할 일 | 담당 |
| --- | --- | --- |
| 2026-10-14 | 이 문서가 유일한 기준이 됨. `ANALYTICS.md` / `ANALYTICS_V2.md`는 과거 문서로 표시 | 이 PR(#362) |
| 규범 확정 후 | #361 병합: 새 이벤트와 catalog만 추가하고, 옛 이벤트 삭제와 `darwin`/`win32` 수정은 하지 않음 | 라인 A |
| #361 | 피드백 안내 문구: 전송하면 먼저 PostHog를 거친 뒤 GitHub에 공개됨. `text`/`contact`는 사용자가 직접 제출한 것 | 라인 A |
| **1.5.7** | §12.1 다섯 과제 완료, §8.2 / §8.3 전송 중지 또는 표시, 죽은 wrapper 삭제. `check_tracking_inventory.py`가 `backend.__version__ >= 1.5.7`일 때 검수를 강제 | 정리 PR |

쿼리는 지금부터 §2.3 / §4.4 매핑을 써서 정식 패키지와 과거 쿼리의 숫자가 이어지게 합니다. 이번 1.5.7 버전 이후에도 계속 보내면서 `legacy=true`도 달지 않은 옛 이벤트 이름은 규범 위반으로 보며, 검사가 실패해야 합니다.

### 12.1 1.5.7에서 반드시 제출할 것(과제 + 검수)

`event_inventory.json`의 `transition.tasks`는 아래 표와 하나씩 대응합니다. `backend.__version__ >= 1.5.7`이면 같은 스크립트가 생산자를 훑으며, 하나라도 끝나지 않았으면 실패입니다. 더 이른 공개 버전(1.5.6)은 생산자를 훑지 않습니다.

| ID | 과제 | 검수(`scripts/check_tracking_inventory.py`, `__version__ >= 1.5.7`) |
| --- | --- | --- |
| T1 `single_os_enum` | 모든 생산자의 단일 `os`: `macos` / `windows` / `linux`만 보냄(감지하지 못할 때만 `unknown`) | `workflow.ts`, `template_telemetry.py`, lifecycle, envelope의 os 허용 목록에 `darwin` / `win32`가 없음 |
| T2 `single_outcome_enum` | 모든 생산자의 단일 `outcome`: 출력/설정 최종 상태는 `success` / `error` / `partial`만 보냄 | 생산자 `outcome` 허용 목록에 `completed`가 없음. screen은 여전히 `recommended` / `auto_started` / `manual` / `fallback` 사용 가능, experience는 `blocked` 사용 가능, 검증은 `skipped` 사용 가능 |
| T3 `app_version_only` | 버전은 `app_version`만 보고, 맨 필드 `version` 금지 | `app_installed` / `app_opened` / MCP가 더 이상 `version`을 쓰지 않음 |
| T4 `common_envelope` | QA / MCP / 피드백이 공통 봉투를 씀 | QA, MCP가 `envelope_properties()`를 호출. 피드백 `/capture/` 페이로드에 같은 봉투 필드(`app_version` / `os` / `analytics_environment` / `runtime` / `schema_version`)가 반드시 있어야 함. `feedback_submitted`는 `text`/`contact`를 허용하고 통계 스위치를 보지 않음 |
| T5 `legacy_stopped_or_tagged` | §8.2 / §8.3 옛 이벤트 전송 중지, 또는 계속 보낼 때 모든 이벤트에 `legacy=true`. 죽은 wrapper 삭제 | 생산자에 아직 남아 있는 legacy 이벤트 이름은 같은 파일에 `legacy: true`가 반드시 있어야 함 |

기계 판독용 목록: `dates.close_transition` / `dates.stop_legacy_emit` / `dates.delete_wrappers`는 모두 `"1.5.7"`입니다.



### 1.5.7 최종 상태 이벤트 신원 필드

`studio_screen_finished` / `studio_generation_finished` / `studio_production_finished`는 실패 시 `failure_stage`(서비스 재시작, IO 실패, 스케줄링 실패 경로 포함), `upstream_error_type`을 반드시 담습니다. 모두 `provider`(카탈로그 slug 또는 `other`)와 `config_source`(`preset` = 카탈로그 base URL + 카탈로그 모델 id, 아니면 `customized`)를 담습니다. URL이나 사용자 지정 모델 이름은 보내지 않습니다.

신원 귀속(1.5.7 R22): `provider` / `config_source`는 규칙이 하나뿐이며(`failure_identity.connection_identity`), **시작할 때 고정**하고 끝날 때 설정을 다시 읽지 않습니다.
- 단계: screening은 비전 연결을 씁니다. production/rendering은 비전 경로를 타면서 대상이 전부 content가 아니면 비전 연결을, 아니면 텍스트 연결을 씁니다. 확정 경로(`confirmed_analysis`)가 추천 경로보다 우선합니다. screening의 신원은 `screening_identity`로 따로 저장하며, 자동 흐름에서 production이 다시 고정해도 덮어쓰지 않습니다. `studio_screen_finished`는 이것을 읽습니다.
- 한 번의 generation 시도 중간에 단계가 바뀌면 실패는 실패한 단계로 귀속합니다: screening 실패는 비전 연결을, production 실패는 경로 연결을 보고합니다.
- 요청: 모델 요청마다 **보내기 전에** 사용할 연결을 고정하고, 끝날 때 변경할 수 없는 요청 기록 하나를 만듭니다(provider/config_source 한 쌍, 그리고 같은 요청의 model/host/http_status/upstream_error_type). 실패한 기록은 예외와 함께 전달됩니다(명시적 `__cause__` 사슬을 따라 되찾을 수 있으며, 암묵적 `__context__`는 보지 않음). R30(I563)부터 마스킹 경계가 안전한 예외에 서비스 제공자 HTTP 상태 코드를 고정합니다(`http_status` 필드, 스냅샷과 같은 곳에서 생성). 상태 코드를 읽는 규칙은 하나뿐입니다: 먼저 이 고정 필드를 읽고, 그다음에야 원래 예외를 `__cause__`를 따라 찾습니다.
- 귀속(1.5.7 R25): 실패는 **오류가 난 그 요청**의 기록 전체로 귀속합니다(`attribution_source=request`). 요청 기록을 찾지 못하면 단계 시작 때 고정한 신원을 씁니다(`attribution_source=phase`). "가장 최근 요청"을 쓰지 않고, 실행 중에 설정을 읽지 않습니다. 디스크 저장, run 스냅샷, Sentry 모두 이 하나만 읽으며 필드별로 합치지 않습니다.
- 옛 기록: provider/config_source가 짝이 맞지 않으면 묶음 전체(provider, config_source, model, base_url_host)를 비어 있는 것으로 보고 채우지 않습니다. 디스크에 쓸 때와 읽을 때 모두 빈 값으로 처리합니다(R26 #399).
- `attribution_source`(1.5.7 R26, 닫힌 집합 `request`/`phase`/`local`, 세 studio 최종 상태 이벤트, Sentry tag, analysis_history와 함께 보고): `request` = 실패한 요청 자체의 기록, `phase` = 요청 기록이 없는 **모델 쪽** 실패이며 단계에서 고정한 연결을 씀, `local` = 모델이 아닌 실패(저장소 잠금 시간 초과 `store_lock_timeout`, ffmpeg, 로컬 렌더링, 요청을 보내기 전 로컬 검증)이며 단계 신원은 담을 수 있지만 요청 상태는 담지 않고 서비스 제공자 실패로 세지 않음. R29(I500)부터 명시적 예외 사슬 `__cause__`(`raise ... from`)만 보고 암묵적 `__context__`는 보지 않습니다. analysis_history는 `model`, `base_url_host`를 추가로 보존합니다(R26 #400).
- 귀속 스냅샷(1.5.7 R29, 설계는 `backend/core/failure_attribution.py` 모듈 설명 참고): 서비스 제공자 호출에 가장 가깝고 예외 사슬이 온전한 계층에서 `build_attribution`을 한 번 호출해 스냅샷을 만들고, 이후 dict, 스레드, store, 이벤트는 모두 이것을 그대로 들고 다니며 하위에서 다시 판정하지 않습니다. 마스킹 경계(`log_safe_exception`, 클라우드 전사, 표지)는 `from None`을 유지하고, 스냅샷은 안전한 예외(`AttributedError`)의 `.attribution`에 붙으며 출처, 신원, 상태 코드, 상위 유형, 실패 단계만 담고 메시지/URL/본문은 담지 않습니다. 연결 오류와 시간 초과는 모델 쪽으로 셉니다(요청이 이미 서비스 제공자에게 갔음). `error_code`(`connection`/`timeout`)로 구분합니다. `http_status`는 실제로 HTTP 응답을 받았을 때만 씁니다. 모델이 200을 반환했지만 내용 검증에 실패하면 `ModelResponseInvalid`를 던지며, 모델 쪽으로 판정하고 `error_code=invalid_response`입니다.

`service_restarted` 실패는 추가로 `shutdown_kind`를 담으며, 이전 프로세스가 `<표시 폴더>/<instance>`에 남긴 기록으로 분류합니다(표시 폴더는 데스크톱 셸이 시작할 때 `<앱 폴더>/shutdown_markers`로 통일해 해석하고 `AUTOCLIP_SHUTDOWN_MARKER_DIR`로 백엔드에 넘기며, 셸이 쓰는 `unacked`도 여기에 씀. 셸 없이 실행할 때는 `<데이터 폴더>/shutdown_markers`)(instance마다 기록 하나, 폴더 하나, 정리 규칙 한 벌):

| 값 | 의미 |
|---|---|
| `clean` | 셸이 정상 종료나 업데이트를 알렸고(기록은 `user_quit` / `update`), 백엔드가 시간 초과 전에 표시를 썼음 |
| `parent_lost` | 백엔드가 데스크톱 셸이 먼저 사라진 것(셸이 강제 종료되거나 충돌)을 발견하고 직접 `parent_lost`를 썼음 |
| `crash` | 그 instance에 아무 기록도 없음 |
| `unknown` | 셸이 종료 알림을 보냈지만 3초 안에 200을 받지 못해 종료 전에 `unacked`를 썼음(unacked→unknown, crash로 보지 않음). 또는 기록을 읽을 수 없거나, 내용이 무효이거나, instance id가 없거나 잘못됨 |

**네 값 모두 제품 실패로 셉니다**(PM 기준): `shutdown_kind`는 원인을 나누는 데만 쓰고 어떤 분모에서도 표본을 빼지 않습니다. `clean`을 따로 처리할지는 1.5.9 이후에 다시 논의합니다. 같은 instance 아래의 여러 프로젝트는 같은 분류를 읽습니다. 기록은 그 instance를 참조하는 프로젝트가 하나도 없을 때만 지웁니다. 정리는 시작 복구 뒤 백그라운드에서 한 번만 실행합니다(종료 경로에서는 프로젝트를 훑지 않음): 50개를 넘으면 시간순으로 정리하되 아직 복구되지 않은 프로젝트가 참조하는 것은 지우지 않습니다. 읽을 수 없는 프로젝트는 그 마지막 수정 시각보다 새로운 기록만 보호합니다. 1시간이 넘은 고아 `.tmp`도 함께 정리합니다. 열거값만 보내며 instance id는 이 기기 밖으로 나가지 않습니다.

`shutdown_kind`는 셸 표시 `user_quit`와 `update`를 모두 `clean`으로 묶기 때문에, `production / service_restarted`와 `render / service_restarted`로는 사용자 종료, 업데이트, 충돌, 시스템 강제 종료 중 무엇인지 알 수 없습니다. 복구가 중단된 generation을 `service_restarted`로 쓸 때 `restart_reason`(`shutdown_marker.restart_reason`, `shutdown_kind`와 같은 표시 읽기, 같은 프로세스 내 캐시)을 추가로 씁니다. 이 필드는 generation에 있으며 AttemptReceipt 요약을 거쳐 `studio_generation_finished`에 들어갑니다. 이번 복구가 없으면 보내지 않습니다. 닫힌 집합:

| 값 | 의미 |
|---|---|
| `user_quit` | 표시 내용이 `user_quit`(`shutdown_kind`는 여전히 `clean`) |
| `update` | 표시 내용이 `update`(`shutdown_kind`는 여전히 `clean`) |
| `crash` | 그 instance에 아무 표시도 없음(`shutdown_kind=crash`와 같음). 또는 표시가 `parent_lost`(셸이 강제 종료되거나 충돌). 분석 열거값에는 따로 system-kill 값이 없으며, `parent_lost`는 여전히 `shutdown_kind`에만 남음 |
| `unknown` | 표시가 `unacked`이거나, 읽을 수 없거나, 내용이 무효이거나, instance id가 없거나 잘못됨. `shutdown_kind`와 같이 `unacked`는 `unknown`으로 유지 |

네 값 모두 제품 실패로 세며 분모에서 빼지 않습니다. 열거값만 보냅니다.

### 1.5.7 원클릭 재시도

최종 상태 이벤트는 `retry_of`(재시도된 attempt의 `attempt_id`, `t-` id)를 담을 수 있습니다. **attempt는 백엔드가 소유합니다(#419)**: v4 시도는 각각 프로젝트 상태 안의 AttemptReceipt 하나이며(`attempt_id, flow_id, sequence, retry_of, kind, state, causes[]`), 업무 상태와 같은 한 번의 원자적 쓰기로 저장됩니다. 실패 상태의 다시 시도(「重试」) / 계속 제작(「继续制作」) / 이것 다시 시도(「重试这条」)는 모두 같은 `POST /studio/{id}/retry`로 가며, 백엔드는 부모 attempt를 검증하고(반드시 failed/partial이며 아직 재시도되지 않았어야 함), 같은 프로젝트는 직렬로 처리하며(두 번째 이것 다시 시도(「重试这条」)는 진행 중인 것에 합쳐짐), 멱등 키로 중복을 막습니다. 프론트엔드 관찰기는 영수증을 그대로 투영만 합니다: `studio_generation_finished` / `studio_production_finished`의 `attempt_id`, `retry_of`, 주 원인과 `secondary_*`는 모두 영수증에서 가져오며, `$insert_id` = `studio-v1:{attempt_id}:finished`입니다. 순서는 타임스탬프가 아니라 `sequence`로 봅니다(최종 상태 이벤트는 `attempt_sequence` = 영수증 `sequence`를 담고, `success_rate.sql`은 이것으로 흐름의 마지막 attempt를 고름, R25 #346). 다시 시작하거나 브라우저 저장소를 비워도 계보는 바뀌지 않습니다. 주 원인은 catalog 계층에 따라 정해지며(제품 우선, `failure_attribution`), 화면은 따로 사용자가 고칠 수 있는 첫 번째 원인을 골라 설정하러 가기(「去设置」)에 씁니다. 자동으로 이어서 실행하지 않습니다.

**출력 소유와 정산 범위(#419)**: 완성 클립 버전마다 만들 때 `produced_by_attempt` / `produced_by_plan`을 기록합니다. 한 회차의 결과와 영수증 개수는 이번 회차에 도장이 찍힌 출력과, 이것 다시 시도(「重试这条」)로 다시 만든 출력(`redone_by_attempt`)만 씁니다. 이전 회차에서 다시 만들지 않은 실패는 이번 회차에 넣지 않고 `generation.not_redone_failed_count`에만 기록합니다(결과 화면에서 「이번 재실행은 끝났고, 이전에 끝나지 않은 것이 N개 더 있음」(「本次重跑已完成，之前还有 N 条未完成」)을 안내할 수 있음). attempt 기록이 있을 때 이번 회차에 도장 찍힌 출력이 없으면 정산하지 않으며, 작업 공간 전체를 빌려 쓰지 않아 자기 출력 0개를 completed로 기록하는 일을 막습니다. attempt 기록이 없을 때(옛 데이터이거나 잘려 나감)만 작업 공간 전체로 돌아갑니다. 범위 안이 전부 후보(on_demand)이면 validation으로 판정합니다. 변형 재시도의 계획과 route는 재시도된 출력의 출처 계획을 씁니다.
**알려진 제한**: (1) 1.5.7은 플랫폼 추가를 하지 않습니다. `POST /studio/{id}/platforms`는 항상 `append_platform_unavailable`(409)을 반환하며, attempt를 열지 않고 generation도 바꾸지 않습니다. 결과 화면에 입구가 없습니다. `trigger=append_platform`은 열거값에 남아 있지만 이번 버전에서는 만들어지지 않으며 1.5.9로 미룹니다. (2) 변경 전에 만든 옛 산출물에는 소유 정보가 없습니다: 영수증은 그 개수를 세지 않으며, attempt 기록이 없는 옛 회차에서는 이것 다시 시도(「重试这条」)가 출처 계획을 가져오지 않고 정산은 여전히 작업 공간 전체 대비책을 씁니다. (3) 수동 확정으로 쓴 초안은 영수증 `draft_ids`에 기록되지만, 성공률은 아직 초안별로 세지 않습니다.
