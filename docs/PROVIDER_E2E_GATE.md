# 릴리스 전 서비스 제공자 엔드투엔드 관문

> **검수 동결:** fail-closed는 verify live(Actions `38514864277`)에서 확인했습니다. Gemini 기본 `gemini-3.5-flash-lite`는 통과했습니다. 88API 단일 탐침(Actions `38516691310`, `https://api.88api.ai/v1` + `deepseek-v4-flash`)도 통과했습니다. 전체 릴리스는 여전히 계층별 live를 거쳐야 하며, **이 탐침 하나만으로 통과시키지 마세요**. mock 스위트 자체는 계속 회귀를 막는 데 쓸 수 있습니다.

1.5.7부터 Desktop Build는 `candidate-gate` 다음, Release Acceptance 전에 [`.github/workflows/provider-e2e-gate.yml`](../.github/workflows/provider-e2e-gate.yml)을 반드시 통과해야 합니다. 이 workflow는 Linux에서 화면 없는 데스크톱 백엔드(`backend.desktop_main`)를 띄우고, UI를 열지 않은 채 Studio HTTP로 「가져오기 → 자동 클립 제작」을 실행합니다.

같은 workflow를 따로 실행할 수도 있습니다(PR / 브랜치 push / 후보 tag / 야간 예약 / `workflow_dispatch`). **fork의 PR에서는 관문 전체를 실행하지 않아**, environment 키가 외부 저장소에 노출되지 않게 합니다.

## 계층: 누가 실제 서비스 제공자를 호출하는가

| 트리거 | 실행 내용 | 실제 서비스 제공자 |
| --- | --- | --- |
| PR, 기능 브랜치 push, tag 없는 Desktop Build | mock만 | 호출 안 함 |
| 야간 `17 18 * * *` | `nightly`: DeepSeek + Gemini 무료/저가 등급, 짧은 소재 2–3개(ISO 주 단위로 돌아가며 배정) | 이 두 곳만 |
| 후보 tag / `workflow_dispatch`이면서 `full=true` | `prerelease`: 소재 10개를 5곳에 2개씩 나눔. 짝은 ISO 주 단위로 돌아감 | 키가 다 있으면 다섯 곳 모두 |
| `workflow_dispatch`이면서 `include_live=true`(기본) | `nightly` 규모 | DeepSeek + Gemini |
| `workflow_dispatch`이면서 `live_mode=verify` | 야간 부분 집합 + 88API / DashScope / Infistar 각 1개 최소 성공 케이스 | 다섯 곳 모두 최소 한 번 탐침 |
| `workflow_dispatch`이면서 `live_mode=api88` | 88API `talk_zh` 탐침 하나만 | 이 한 곳만 |

**PR / push는 절대 실제 서비스 제공자를 호출하지 않습니다.** `*_MODEL`이 없으면 [`matrix.py`](../scripts/provider_e2e/matrix.py)의 live 기본 모델을 쓰며, 제품 카탈로그의 기본 모델에 영향받지 않고 건너뛰지도 않습니다. 키가 하나도 설정되지 않았으면 live job은 `skipped`로 기록하고 요약에 적으며, workflow는 실패하지 않습니다.

## 매트릭스 데이터 원천

Live 채팅 주소와 대체 모델은 [`matrix.py`](../scripts/provider_e2e/matrix.py)의 `LIVE_PROVIDERS`를 기준으로 합니다. **관문의 live 기본값을 제품 JSON에 쓰지 마세요.** 제품 카탈로그의 Gemini 기본값은 `gemini-3.8-flash`, 주소는 `https://generativelanguage.googleapis.com/v1beta`(기본 `/models`용)입니다. live 클립 제작은 OpenAI 호환 루트 `…/v1beta/openai`를 씁니다. DashScope live 기본값은 `qwen-plus`입니다. `backend/presets/provider_presets.json`이 있으면 표시 이름과 채팅 주소 입력만 읽고 live 기본 모델은 유지합니다. 채팅 주소는 여전히 `locked_chat_url`로 채웁니다. `AUTOCLIP_PROVIDER_PRESETS`로 다른 JSON을 가리킬 수 있습니다. `*_MODEL`로 여전히 모델을 덮어쓸 수 있습니다. 로그, 보고서, 케이스 저장소는 계속 민감 정보를 가리며 키를 출력하지 않습니다.

## 판정

| 조합 | 관문 |
| --- | --- |
| Mock 성공해야 함(말하기, 인터뷰, 영어 팟캐스트, 자막 포함, 세로 화면, 게임, 스포츠, 순수 음악) | **이번 실행** 성공률 ≥ 95%. 소재가 8개이면 모두 통과해야 함. |
| 막아야 함(너무 짧음, 오디오 트랙 없음) | 시작 전에 100% 막고, 계약 필드 `billable_calls_before_failure = 0`(`llm_usage.jsonl`로 셈) |
| 장애 주입(로컬 mock: 429 + `Retry-After`, 503, 연결 끊김, 도중에 백엔드 종료) | 기대 유형은 [`UpstreamErrorType`](SUCCESS_RATE_CONTRACT.md)의 `rate_limited` / `upstream_unavailable` / `connection`(모두 재시도 가능, 백오프 뒤 클립 완성). 백엔드 종료는 업스트림 오류가 아니며, 다시 시작한 뒤 `service_restarted`로 기록되어야 함. 서비스 제공자 자동 전환은 하지 않음. |
| Live 성공해야 함 | **fail-closed.** 어느 서비스 제공자든 실패하거나, 보고서가 없거나 / 비었거나 / 해석할 수 없거나, 실제 건수가 계획 매트릭스보다 적으면 이름 붙은 `provider-e2e` job은 반드시 빨간색이어야 함. 이동 창(케이스 저장소 최근 5회, 성공 예정 표본 20개가 찬 뒤 ≥ 95%)은 추가 관문이며, 표본이 부족하다고 이번 실패를 초록으로 판정할 수 없음. 단일 하드 실패(재시도할 수 없는 `UpstreamErrorType` 또는 제품 실패)는 그 서비스 제공자의 남은 케이스를 중단함. |

산출물은 `provider-e2e-report`와 `provider-e2e-cases` artifact(`report.json` / `report.md` / `cases.jsonl`)이며, 키, 사용자 본문, 자막 전문, 전체 URL(host만 남김)은 들어 있지 않습니다.

## 두 가지 스위트

**Mock(항상 실행, 비용 없음)**  
로컬 OpenAI 호환 서비스가 개요 / 타임라인 / 점수 / 제목에 답합니다. 소재는 `ffmpeg` lavfi로 그 자리에서 만들며(약 70초, SRT 포함), 크기가 작고 재배포할 수 있습니다. 막아야 하는 두 개에는 SRT가 없습니다.

**실제 서비스 제공자(키가 있을 때만, 그리고 위 표에서 허용한 트리거에서만 실행)**  
88API, DeepSeek, Gemini, DashScope(알리바바 클라우드 바이롄(阿里云百炼)), Infistar. 키는 GitHub Environment `provider-e2e`에서만 읽습니다. 한도 소진이나 제품 실패는 실패로 처리하며, 보고서에서 오류 코드 / `error_class`로 구분합니다.

빌리빌리(B站) / YouTube 링크는 따로 검수하며 이 관문에 포함하지 않습니다.

## Environment와 키 설정

1. 저장소 Settings → Environments → `provider-e2e` 새로 만들기.
2. Deployment branches: `main`과 `v*` tag만 허용. 야간 cron과 `workflow_dispatch`도 이 environment에 배포할 수 있어야 합니다. 아직 키를 설정하지 않은 저장소에는 required reviewers를 걸지 마세요. 그러면 Desktop Build가 승인 대기에서 멈춥니다.
3. Environment secrets(fork 위험을 잘 알지 못한다면 저장소 Secrets에 쓰지 마세요):

| Secret | 용도 |
| --- | --- |
| `API88_API_KEY` | 88API 전용 CI token. 한도 상한을 두고 모델을 제한. 주소는 프리셋 JSON에서 읽음(확인된 관문 값 `https://api.88api.ai/v1`). JSON이 없으면 `matrix.py` 기본값 |
| `API88_MODEL` | 선택. 설정하지 않으면 프리셋 JSON 기본 모델. 그 항목이 비어 있으면 `deepseek-v4-flash`로 대체 |
| `DEEPSEEK_API_KEY` | DeepSeek 공식 별도 프로젝트 key |
| `DEEPSEEK_MODEL` | 선택, 기본 `deepseek-flash` |
| `GEMINI_API_KEY` | Gemini 별도 프로젝트 key(야간은 무료 등급) |
| `GEMINI_MODEL` | 선택. 설정하지 않으면 프리셋 JSON 기본 모델(제품 카탈로그는 `gemini-3.8-flash`). JSON이 없으면 관문은 확인된 `gemini-3.5-flash-lite`로 대체. 채팅 주소는 `…/v1beta/openai`로 고정이며, `/openai`가 빠진 제품 카탈로그 주소를 쓰지 마세요. 종료된 `gemini-2.0-flash` / `gemini-2.0-flash-lite`는 더 이상 쓰지 마세요 |
| `DASHSCOPE_API_KEY` | 알리바바 클라우드 바이롄(阿里云百炼) / DashScope. 주소 `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `DASHSCOPE_MODEL` | 선택, 기본 `qwen-plus` |
| `INFISTAR_API_KEY` | Infistar. 주소 `https://infistar.ai/v1` |
| `INFISTAR_MODEL` | 선택, 기본 `gpt-4o-mini` |

Harness는 환경 변수만 읽습니다. 로그와 artifact는 `sk-` / `Bearer` / `api_key`를 가립니다. 분기마다 교체합니다. GitHub도 secrets를 자동으로 가립니다.

로컬에서 mock 시험 실행(key 필요 없음):

```bash
sudo apt-get install -y ffmpeg fonts-noto-cjk
pip install -r requirements.txt
PYTHONPATH=scripts python -m provider_e2e --suite mock --out /tmp/provider-e2e-mock
```

실제 서비스 제공자: 위 변수를 현재 shell에 export한 뒤 `--suite live --mode nightly`를 실행합니다. 명령 기록에 보이는 스크립트에 key를 쓰지 마세요.

## 케이스 저장소

live 실행이 끝날 때마다 민감 정보를 가린 기록을 하나 씁니다(provider, clip id, model, pass/fail, `error_class`, duration_ms, 추정 비용, run id / commit). 키, 사용자 내용, 전사, 전체 URL은 쓰지 않습니다.

- Artifact: `provider-e2e-cases`(`cases.jsonl` + `cases.json`). 90일 보관하며 이동 창과 월 예산 재생에 씁니다.
- 추가 브랜치: `provider-e2e-cases`(고아 브랜치, **main에 병합하지 마세요**). live job은 `contents: write`가 있으면 되도록 추가하며, 실패하면 로그만 남기고 mock을 막지 않습니다.

## 예산과 차단기

| 상한 | 값 | 동작 |
| --- | --- | --- |
| 월 하드 상한 | **¥300** | 실행 전: 이번 달 케이스 저장소 추정 비용 + 이번 회차 추정 비용. 넘으면 **실제 호출을 하나도 하지 않고**, live는 `budget_blocked`로 기록하며 job은 실패하고 step summary를 씀. 권한이 있으면 GitHub issue를 하나 엶. |
| 회차당 | nightly ¥15 / verify ¥25 / prerelease ¥40 | 넘으면 남은 케이스 중단 |
| 서비스 제공자당 | nightly ¥8 / verify ¥10 / prerelease ¥12 | 넘으면 그 서비스 제공자의 남은 케이스 중단 |
| 첫 하드 실패 | 재시도할 수 없는 업스트림 오류 또는 제품 실패 | 그 서비스 제공자의 남은 케이스 중단 |
| live job | 60분 | Actions timeout |

**Kris에게 각 서비스 제공자 콘솔에도 청구 상한을 한 번 더 걸어 달라고 요청하세요**(이 저장소의 ¥300은 CI 자체 퓨즈이며, 콘솔 한도가 있어야 유출이나 재생 공격을 막을 수 있습니다).

- 88API: token / 한도 상한, 사용 가능 모델 제한
- DeepSeek: 사용량 또는 잔액 알림
- Gemini: AI Studio / Cloud 예산과 일일 할당량
- DashScope(바이롄(百炼)): 비용 경고와 한도
- Infistar: credit / 모델 허용 목록

## 비용 규모(월 추정 ¥80–180, 하드 상한 ¥300)

숫자는 공개 가격을 바탕으로 넉넉하게 잡은 추정이며, 실제는 각 업체 청구서를 따릅니다. 가정: 자막 경로, 약 70초 lavfi, 성공 케이스마다 약 1.5만 + 4천 token, 가장 싼 기본 모델.

| 범위 | 규모 | 가정 |
| --- | --- | --- |
| DeepSeek flash 짧은 소재 하나 | 약 ¥0.05–0.2 | 야간 주력 |
| Gemini flash-lite 하나 | 약 ¥0–0.1 | 보통 무료 등급이지만 예산에는 유료로 계산 |
| 88API `deepseek-v4-flash` 하나 | 약 ¥0.05–0.3 | 사전 릴리스 또는 verify / `api88` 탐침에서만 |
| Infistar `gpt-4o-mini` 하나 | 약 ¥0.3–1.5 | 사전 릴리스 또는 verify 탐침에서만 |
| DashScope `qwen-plus` 하나 | 약 ¥0.1–0.5 | 위와 같음 |
| 하룻밤 late nightly(2–3개) | 약 ¥0.2–0.8 | 30일 ≈ ¥6–24 |
| 사전 릴리스 한 번(10개를 5곳에 나눔) | 약 ¥4–20 | 월 약 4회 ≈ ¥16–80 |
| verify 한 번(야간 부분 집합 + 세 곳 각 1개) | 약 ¥1–8 | 드물게 사용 |
| **월 합계** | **약 ¥80–180** | 1.5× 재시도 여유 포함. 하드 상한 ¥300 |

Mock 스위트는 0입니다. 이 관문은 자막 + 자체 SRT만 쓰며, Whisper를 돌리지 않고 기본적으로 비전도 호출하지 않습니다. 예전의 「5곳 × 10개」 전체 매트릭스는 한 달에 ¥300을 넘지 않도록 없앴습니다.

## 릴리스 경로 연결

- [`desktop-build.yml`](../.github/workflows/desktop-build.yml)의 `provider-e2e` job은 `needs: candidate-gate`이며, 양 플랫폼 패키징과 병렬로 돕니다. tag가 없으면 mock만 돌고, `v*` tag일 때만 `prerelease` live를 돌립니다.
- `release`와 `internal-provenance` 모두 이름 붙은 `provider-e2e` job의 성공을 요구합니다. fail-closed는 `38514864277`에서 확인했고, 88API 단일 탐침은 `38516691310`에서 통과했습니다. live 이동 창은 표본이 20개가 안 되면 추가로 막지 않으며, 이번 실행의 서비스 제공자 실패는 여전히 빨간색입니다.
- [`scripts/release_acceptance.py`](../scripts/release_acceptance.py)의 `BUILD_JOBS`에 `provider-e2e`가 들어 있어, Release Acceptance가 Desktop Build의 이 job을 확인합니다.

매트릭스, 순환, 장애 정의는 [`scripts/provider_e2e/matrix.py`](../scripts/provider_e2e/matrix.py)를 보세요. 판정과 장애 주입은 [성공률 공유 계약](SUCCESS_RATE_CONTRACT.md)의 `UpstreamErrorType`과 `billable_calls_before_failure`를 참조하며, 코드를 따로 만들지 않습니다.

## 2026-10 live 실패 근본 원인(설정 문제, 파이프라인 문제 아님)

Actions `38508586808`(전체 매트릭스)과 `38511841070`(verify)에서 DeepSeek / DashScope / Infistar는 같은 분석 파이프라인을 통과했지만, 88API와 Gemini는 분석 단계에서 과금 0회, `error_code=provider_error`였습니다. 제품은 401/403/429를 제외하고 HTTP 상태가 있는 실패를 모두 `provider_error`로 기록하므로, 그때 보고서의 `error_class`는 `unknown`이었습니다. 두 곳 모두 호출 경로는 바꾸지 않고 **설정**으로 고쳤습니다.

| 서비스 제공자 | 분류 | 계약 `error_type` | 대표 HTTP | 민감 정보를 가린 단서 | 수정 |
| --- | --- | --- | --- | --- | --- |
| 88API | 설정 | 예전 기본 `gpt-4o-mini`가 그 token의 `/v1/models`에 없어 `upstream_unavailable`로 기록 | 503(`38514864277`) | 개요 추출 실패: 텍스트 블록 1/1개 모델 호출 모두 실패(`大纲提取失败：1/1 个文本块调用模型都失败了`). 과금 0회 | CI 기본 base `https://api.88api.ai/v1`(`GET /v1/models` 200). 기본 모델 `deepseek-v4-flash`. `API88_MODEL`도 Environment에 같은 값으로 설정함 |
| Gemini | 설정(고침) | 예전 기본은 `model_not_found`. 지금 기본은 통과 | 예전 404 | 예전: Gemini 호출 실패(`Gemini调用失败`) / `gemini-2.0-flash*`. 새: `gemini-3.5-flash-lite` 과금 3회로 클립 완성 | 기본을 카탈로그에서 가장 싼 `gemini-3.5-flash-lite`로 바꿈. `GEMINI_MODEL`로 덮어쓸 수 있음 |

재현 fixture: [`scripts/provider_e2e/testdata/live_24_of_40.json`](../scripts/provider_e2e/testdata/live_24_of_40.json). 예전 판정(이동 창만 보고, 표본이 부족하면 초록)은 통과시켰을 것이고, fail-closed에서는 반드시 빨간색이어야 합니다.
