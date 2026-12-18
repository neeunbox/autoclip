# 1.5.7 영상 생성 성공률 이벤트 수집(라인 A)

기계 판독용 목록: [`event_catalog.json`](event_catalog.json). 등록되지 않은 이벤트나 필수 필드가 빠지면 검증 테스트가 실패합니다.

이벤트, 쿼리, 검수는 함께 고칩니다. 필드와 열거값은 0단계 계약을 기준으로 합니다: [`docs/SUCCESS_RATE_CONTRACT.md`](../../docs/SUCCESS_RATE_CONTRACT.md), `backend/core/upstream_errors.py`, `backend/core/llm_telemetry.py`, `frontend/src/analytics/successRateContract.ts`.

이 라인은 이벤트만 보내고, run 수준 필드를 generation / production에 쓰며, 허용된 필드를 `safeStudioProperties`에 합칩니다. key, 프롬프트, 자막, 모델 원문, 전체 URL은 보고하지 않습니다. `base_url`은 도메인만 남기고, 로컬 주소는 `local`로 기록합니다.

## 이벤트

| 이벤트 | 보내는 쪽 | 시점 |
| --- | --- | --- |
| `llm_request_finished` | 백엔드 `core/llm_emit.py`(`llm_telemetry`로 내보냄) | 각 Provider.`call`과 studio `vision_call`의 성공과 실패 |
| `studio_generation_finished` | 프런트엔드 관찰 + 백엔드가 run 필드 기록 | 자동 영상 생성 최종 상태 |
| `studio_production_finished` | 프런트엔드 관찰 + 백엔드가 run 필드 기록 | 제작 확정 최종 상태 |
| `asr_readiness_checked` | 프런트엔드가 상태가 바뀔 때 보냄. 백엔드 inspect 진입점은 여전히 가져오기를 접수할 때마다 한 번 보냄 | 생성 전 받아쓰기 준비 여부 |
| `provider_validation_finished` | 백엔드 훅(라인 B가 호출) | 설정 화면 연결 검증 끝 |

`distinct_id`는 화면 PostHog 익명 ID와 같습니다(`PUT /settings/analytics-identity` → `analytics.json`). Sentry는 `user.id`만 설정하고 IP / email은 설정하지 않습니다.

## 필드

`success_rate_schema_version = 1`.

### `llm_request_finished`

| 필드 | 규칙 |
| --- | --- |
| `provider` | 닫힌 집합: dashscope / openai / gemini / deepseek / seed / kimi / glm / grok / infistar / api88 / compatible / ollama / lmstudio / other |
| `model` | `[\w.\-:/]{1,64}`, 규칙에 맞지 않으면 생략 |
| `base_url_host` | 도메인만. 루프백/내부망/`.local` → `local` |
| `kind` | `text` / `vision` |
| `stage` | 요청의 세부 단계 또는 `other`(계약 `LLM_REQUEST_STAGES`). run의 `failure_stage`와 별개 |
| `http_status` | 100–599 정수, 비어 있을 수 있음 |
| `upstream_error_type` | 계약 닫힌 집합: `invalid_key` / `insufficient_quota` / `permission_denied` / `model_not_found` / `bad_endpoint` / `rate_limited` / `upstream_unavailable` / `timeout` / `connection` / `output_truncated` / `unknown` |
| `prompt_tokens` / `completion_tokens` / `reasoning_tokens` | 음수 아닌 개수 |
| `retry_count` | 음수 아님. 이 요청이 결과 재시도 루프에서 시도한 횟수(`invalid_response`/`timeline_empty` 최대 2). SDK 내부 재시도는 기록되지 않음 |
| `degrade_count` | 음수 아님. 같은 서비스 제공자 후보로 낮춘 횟수. R1은 다음 후보로 바꿀 때 `note_same_provider_degrade()`를 호출 |
| `duration_ms` | 음수 아닌 소요 시간 |
| `outcome` | `success` / `error` |
| `finish_reason` | `stop` / `length` / `content_filter` / `unknown` |
| `failure_stage` | 실패 시 필수, ∈ `FAILURE_STAGES`(계약 요청 허용 목록 밖의 라인 A 확장, run 수준과 맞추기 위함) |

### 생성 / 영상 제작 run 수준

기존 `studio_generation_finished` / `studio_production_finished`에 붙이며 이벤트 이름은 바꾸지 않습니다:

| 필드 | 규칙 |
| --- | --- |
| `provider` / `model` / `base_url_host` | 위 표와 같음. 이번 run에서 실제 호출한 기준 |
| `http_status` | 실패 시 400–599 |
| `upstream_error_type` | 위 표의 닫힌 집합. 사이트 거부(`source_blocked`)와 원본 없음(`source_not_found`)은 표시하지 않음 |
| `failure_stage` | 실패 시 필수 |
| `error_code` | 실패 시 필수, ∈ 기존 studio 오류 코드(없으면 백엔드가 `unexpected`로 기록) |
| `billable_calls_before_failure` | 실패 시 반드시 있음. 성공 경로에서는 보내지 않음 |
| `retry_count` | 이번 run에서 누적한 요청 재시도 횟수(E2: 논리 호출마다 재시도 증가분의 합, "마지막 한 번"이 아님) |
| `degrade_count` | 이번 run에서 일어난 같은 서비스 제공자 낮춤 횟수 |
| `llm_calls` / `prompt_tokens` / `completion_tokens` | 이번 run 누적, 비어 있을 수 있음 |

실패한 `llm_request_finished`는 항상 닫힌 집합의 `upstream_error_type`을 싣습니다: 분류할 수 없는 HTTP는 `unknown`, 상태 코드 없는 시간 초과는 `timeout`, 연결 끊김은 `connection`. run / generation의 `http_status`와 `upstream_error_type`은 가장 최근 요청을 기준으로 합니다. 연속으로 실패하면 마지막 실패의 필드를 남기고, 가장 최근에 빠진 필드는 앞선 실패 값을 이어 쓰지 않습니다. 로컬 실패(HTTP 상태 없는 시간 초과, 연결 끊김)의 스냅샷과 영속 필드에는 여전히 `upstream_error_type`을 싣지 않습니다. 회귀 검수는 429 다음 503, 분류할 수 없는 HTTP(요청 이벤트는 `unknown`), HTTP 상태 없는 시간 초과(요청 이벤트는 `timeout`, 스냅샷은 비어 있음)를 다룹니다.

이 필드들을 조회할 때는 현재 시도를 단위로 합니다. 같은 프로젝트를 다시 생성해도 이전 호출과 tokens는 포함하지 않습니다. 같은 generation 안에서 1차 선별과 제작의 독립 `track_run`은 호출, prompt/completion/reasoning tokens, 낮춤 횟수를 누적하고, 요청 재시도도 호출 수에 넣습니다. 진행 상황을 중복 기록하거나 저장 실패 뒤 재시도해도 중복 누적하지 않습니다. `retry_count`는 이번 run 안에서 누적한 재시도 횟수(E2)입니다: 논리 호출마다 직전 최고치 대비 증가분만 넣으므로 병렬 분할에서도 덜 세거나 더 세지 않습니다. 결과 유형 실패 `invalid_response` / `timeline_empty`는 최대 2번 더 시도합니다(첫 시도 제외, 합계 최대 3번, `backend/core/result_retry.py` 참고). HTTP/전송 유형 실패는 여기서 재시도하지 않습니다. 호출이 0인 worker는 0을 명시적으로 쓰고, 같은 generation에서 이미 누적한 호출과 tokens는 유지하며, 새 generation은 0부터 시작합니다. 현재 run이 없으면 프로젝트 이력으로 물러나지 않습니다. 프로젝트 비용 보고 `llm_usage.summary(project_id)`는 여전히 이력을 누적합니다. 회귀 검수: 1차 선별 1번 성공 + 제작 2번 성공이면 호출 3번, prompt tokens 33, completion tokens 12를 저장합니다. 제작을 1번 실패 후 재시도 성공으로 바꾸면 호출 3번, prompt tokens 22, completion tokens 8을 저장합니다. 같은 프로젝트의 독립 생성, 호출 0인 새 생성, 저장 실패 재시도의 개수 분리도 따로 검증합니다.

### `asr_readiness_checked`

데스크톱 화면은 `provider`, `code`, `has_subtitle`, `blocked`가 직전과 달라졌을 때만 보냅니다. 한 번 연 화면 안에서 탐침을 반복하거나 제출을 반복해도 상태가 같으면 매번 보내지 않습니다. 백엔드가 가져오기를 접수할 때(API / MCP / 기존 화면)는 여전히 횟수마다 보냅니다.

| 필드 | 규칙 |
| --- | --- |
| `provider` | `whisper_local` / `sensevoice_local` / `cloud` |
| `code` | readiness 닫힌 집합(`whisper_not_installed` 등) |
| `has_subtitle` | 불리언 |
| `blocked` | 받아쓰기가 준비되지 않았고 자막도 없음 |

### `provider_validation_finished`(예약)

| 필드 | 규칙 |
| --- | --- |
| `provider` | 요청 이벤트와 같음 |
| `base_url_host` | 도메인만 |
| `result` | `success` / `failed` / `skipped` |
| `upstream_error_type` | 요청 이벤트와 같은 닫힌 집합 |

## 쿼리

`docs/analytics/release_validation.sql` 끝의 "1.5.7 성공률 이벤트 수집(1.5.7 成功率埋点)"을 봅니다. 실패 이벤트에 `error_code`나 `failure_stage`가 없으면 수집 결함으로 보며, 실패 원인으로 보지 않습니다.

요청 단계 진단은 [`request_stage_diagnosis.sql`](request_stage_diagnosis.sql)을 씁니다. 버전, 환경, 시간 창을 고정하고 `clip_finder` / `boundaries` / `packaging` / `post_copy` / `burned_captions` / `cover_frame` / `cover_check`의 횟수와 소요 시간을 각각 확인합니다. 이 쿼리는 요청 단위로 세므로 영상 생성 성공률의 분모로 쓸 수 없습니다. 현재 요청 이벤트에는 attempt ID가 없어 같은 기기의 시간 창으로 정확한 귀속을 증명할 수 없습니다. 기존 기록의 `other` / `render`는 알 수 없음으로 두고, 거꾸로 추정하거나 채우지 않습니다.

소스 검수: 실제 Provider 관찰자와 비동기 전송 큐로 성공, 실패, 병렬 분할 문맥에서 요청 단계가 유지되는지 검증합니다. 작업 실패 귀속은 원래의 굵은 단위를 유지합니다. 알 수 없는 단계, 프롬프트, 자막, 키는 페이로드에 들어가지 않습니다. 프런트엔드와 백엔드의 요청 열거값과 이벤트 목록은 반드시 같아야 합니다. 설치 패키지 검수: 분리된 validation 빌드로 실제 텍스트와 승인된 시각 흐름에서 해당 단계를 실행하고, 위 SQL로 실제 저장된 단계를 확인합니다. 실행하지 않은 단계는 pending으로 두며, 소스 테스트로 수집을 대신할 수 없습니다. 이번 변경이 운영 대시보드가 갱신됐다는 뜻은 아닙니다.

S5: AUTO 모드에서만 시각 검증이 실패하거나 1차 선별을 쓸 수 없으면, 계획에 `degrade_reason=vision_unavailable_subtitle_fallback`을 저장하고, `studio_screen_finished`와 `studio_generation_finished`가 그 계획에서 읽어 시도 단위로 중복을 없앱니다. 이 필드는 이 고정 코드만 받고 원인 본문은 보내지 않습니다. 같은 서비스 제공자 모델 후보 전환의 `degrade_count`에는 넣지 않습니다. 사용자가 직접 시각을 고르면 여전히 막고, 서비스 제공자를 바꾸지 않습니다.

R11: `degrade_reason` 닫힌 집합을 고정 코드 네 개로 넓힙니다(`event_catalog.json`의 `enums.degrade_reason`): 위의 `vision_unavailable_subtitle_fallback`, 해석 실패인 `vision_invalid_subtitle_fallback`, 로컬 프레임 추출 실패(오류 코드 `frame_extract_failed`, 시각 서비스를 쓸 수 없는 경우로 치지 않음) 뒤 자막으로 바꾸는 `frame_extract_subtitle_fallback`, 소재가 120분을 넘어 바로 자막으로 가는 `source_too_long_subtitle_route`. 모두 원래 분석 서비스 제공자를 쓰며 실패가 아닙니다. 어느 것도 `degrade_count`에 넣지 않습니다.

검수: 검증 실패와 연결 불가를 흉내 내서, AUTO가 원래 분석 연결로 자막 경로 영상을 만드는지, 8개 언어 화면에 전환 안내가 뜨는지, 반복 관찰해도 고정 코드를 한 번만 보고하는지, 알 수 없는 코드와 본문은 버리는지 확인합니다. 직접 고른 시각은 여전히 막힙니다. 설치 패키지 validation 수집은 아래 S5 쿼리로 이벤트별 경로와 최종 상태를 확인하며, 낮춤 자체를 제작 실패로 보지 않습니다.
