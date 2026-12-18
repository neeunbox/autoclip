# 1.5.7 성공률 공유 계약

이 문서는 성공률 버전 0단계의 참조 설명입니다. 구현은 분류와 필드 허용 목록만 제공하며, **기존 호출 경로를 바꾸지 않고, 새 이벤트를 보내지 않고, 재시도하지 않습니다**. 병렬 작업 라인은 직접 import해서 쓰고, 각자 코드 체계를 새로 만들지 마세요.

| 라인 | 참조 |
|---|---|
| #3 결제 전 사전 점검 / 업스트림 오류 분류 / 백오프 | `backend.core.upstream_errors.classify_upstream_error`. `retryable`이 재시도 여부를 정합니다(401/402/403/404와 잔액·권한·주소 오류는 false) |
| #S 설정 화면 연결 검증 | 같은 분류 함수. 안내 문구는 `hint_key`(8개 언어 catalog key) |
| #9 이벤트 수집 | `backend.core.llm_telemetry`의 필드 집합과 `sanitize_*`. 프런트엔드 `frontend/src/analytics/successRateContract.ts` |
| #10 릴리스 회귀 기준 | 장애 주입의 기대 유형은 `UpstreamErrorType`을 씁니다. 막아야 하는 조합은 `billable_calls_before_failure = 0`이어야 합니다. Live는 먼저 fail-closed(어느 제공업체든 실패 / 보고서 누락 / 결과 부족이면 반드시 빨간불)로 하고, 그 위에 테스트 케이스 저장소의 최근 5회, 20건 이상 쌓인 뒤의 이동 성공률을 더합니다. 구현: [`scripts/provider_e2e`](../scripts/provider_e2e/matrix.py) |

소스 코드:

- 분류: [`backend/core/upstream_errors.py`](../backend/core/upstream_errors.py)
- 이벤트 필드와 비식별화: [`backend/core/llm_telemetry.py`](../backend/core/llm_telemetry.py)
- 프런트엔드 상수와 비식별화: [`frontend/src/analytics/successRateContract.ts`](../frontend/src/analytics/successRateContract.ts)

## 업스트림 오류 유형

| `upstream_error_type` | 대표적인 원인 | 재시도 가능 |
|---|---|---|
| `invalid_key` | OpenAI / DeepSeek 401 `invalid_api_key`, new-api 401 "유효하지 않은 토큰"(원문 「无效的令牌」), Gemini `API_KEY_INVALID` | 아니요 |
| `insufficient_quota` | DeepSeek 402, OpenAI `insufficient_quota`, new-api 403 `insufficient_user_quota` 또는 401+한도 키워드 | 아니요 |
| `permission_denied` | new-api 403 그룹/모델 권한, Gemini `PERMISSION_DENIED` | 아니요 |
| `model_not_found` | new-api 503 `model_not_found`, OpenAI 404 `model_not_found` | 아니요 |
| `bad_endpoint` | 404(model 의미 없음) 또는 응답 본문이 HTML(`/v1` 누락, 콘솔 주소 입력) | 아니요 |
| `rate_limited` | 429 / `rate_limit_exceeded` | 예 |
| `upstream_unavailable` | 500 / 502 / 503(model_not_found 아님) / 504 | 예 |
| `timeout` | 상태 코드 없는 타임아웃 예외 | 예 |
| `connection` | 상태 코드 없는 연결 예외 | 예 |
| `output_truncated` | `finish_reason=length` | 아니요 |
| `unknown` | 그 밖(식별 안 된 400 포함) | 아니요 |

new-api에서 토큰 한도 소진과 key 오타는 둘 다 401 "유효하지 않은 토큰"(원문 「无效的令牌」)일 수 있습니다. 본문에 한도/잔액 키워드가 있을 때만 `insufficient_quota`로 표시하고, 아니면 `invalid_key`입니다. 업스트림 쪽의 모호함이라 분류로는 더 나눌 수 없습니다.

`classify_upstream_error(status_code, body, *, finish_reason, error_name)`는 `{error_type, retryable, hint_key}`만 반환합니다. `hint_key`는 중국어 catalog key이며, 8개 언어 locale에 이미 들어가 있습니다.

## 이벤트 필드

`success_rate_schema_version = 1`. 새 이벤트:

- `llm_request_finished`: provider, model, base_url_host, kind(text/vision), stage, http_status(100–599), upstream_error_type, prompt/completion/reasoning_tokens, retry_count, degrade_count, duration_ms, outcome(success/error), finish_reason
- `asr_readiness_checked`: provider(whisper_local / sensevoice_local / cloud), code, has_subtitle, blocked
- `provider_validation_finished`: provider, base_url_host, result(success/failed/skipped), upstream_error_type

요청 `stage`는 별도의 `LLM_REQUEST_STAGES` 허용 목록을 쓰며, `clip_finder`, `boundaries`, `packaging`, `post_copy`, `burned_captions`, `cover_frame`, `cover_check`를 둡니다. 기존 `FAILURE_STAGES`와 run/Sentry의 큰 단위 원인 분류는 그대로입니다. 알 수 없는 단계는 여전히 `other`이며, 자유 텍스트나 소재 내용을 열거형에 넣으면 안 됩니다. 새 열거값은 schema 1에 추가된 것이며, 과거의 `other`나 `render`로는 세부 단계를 복원할 수 없습니다.

run 단위(앞으로 기존 `studio_generation_finished` / `studio_production_finished`와 Sentry tag에 붙임, **이벤트 이름은 바꾸지 않음**):

provider, model, base_url_host, http_status(400–599), upstream_error_type, failure_stage, llm_calls, tokens, retry_count, degrade_count, billable_calls_before_failure

비식별화: `hostname_of_base_url`은 도메인만 남기고, 로컬/사내망은 `local`입니다. `sanitize_model`은 공백과 지나치게 긴 이름을 거부합니다. sanitize 결과에는 key, 전체 URL, 사용자 본문이 들어가면 안 됩니다.

provider 열거값은 기존 experience 계약과 같습니다: dashscope / openai / gemini / deepseek / seed / kimi / glm / grok / infistar / api88 / compatible / ollama / lmstudio / other.

라인 A(#9)는 계약 위에서 이벤트를 보내고, run 단위 필드를 generation / production에 기록하며, 허용 필드를 `safeStudioProperties`에 합칩니다. [`docs/analytics/LLM_TELEMETRY.md`](analytics/LLM_TELEMETRY.md)를 보세요.

## 하지 않는 것(0단계 계약 자체)

계약 모듈은 `model_call_error_code` / `call_with_retry` / 설정 화면 저장을 바꾸지 않고, 스스로 이벤트를 남기지도 않습니다. 분류와 비식별화는 기능만 제공합니다. 설정 화면 연결 검증(#S)은 이 분류와 `hint_key`를 참조하며, `provider_validation_finished`는 라인 B가 구현합니다.
