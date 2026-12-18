# Studio 1.4 모니터링 계약과 검수

> 이력 검수 기록입니다. 2026-09-30에 새로 추가한 구현은 Studio schema 2를 쓰며, 계약, 연결 표시, 로컬 SQL 마이그레이션은 [새 설명](NEW_USER_STUDIO_V2.md)을 봅니다. 아래 schema 1과 운영 대시보드 설명은 이력으로 남긴 것이며, 이번에 배포됐거나 운영 대시보드가 갱신됐다고 보면 안 됩니다.

2026-09-27, 브랜치 `codex/recent-feedback-fixes`. 코드는 구현했지만 아직 병합하거나 배포하지 않았습니다. 이미 설치된 1.4.0은 이 변경을 자동으로 받지 않습니다.

## PostHog

- 새 대시보드: [1.4 Studio 사용과 전달](https://us.posthog.com/project/450605/dashboard/2140564).
- [비즈니스 신호](https://us.posthog.com/project/450605/insights/AnApzd81): 새 계약, production. 기존 1.3 차트 데이터는 덮어쓰지 않습니다. 기존 대시보드 설명에 새 대시보드 링크를 걸고 예전 "코드 배포 대기" 문구를 바로잡았습니다.
- [출처와 기능 채택](https://us.posthog.com/project/450605/insights/Tiw4nBRZ): 파일/링크 출처, 자막/시각 경로, 제작 목표와 추천 모드.
- [결과와 소요 시간](https://us.posthog.com/project/450605/insights/zbfS3Va8): 렌더링/저장/게시 결과, 제작마다 나온 결과물과 실행 시간.
- [검수 수집](https://us.posthog.com/project/450605/insights/nsKnzRm4): validation은 따로 두며 운영 전환율에 넣으면 안 됩니다.
- 같은 폴더의 SQL이 검토 가능한 쿼리 원본입니다. 7일 이동 창. SQL은 날짜 범위를 고정하므로 대시보드 날짜 덮어쓰기의 영향을 받지 않습니다.

새로 추가한 모든 이벤트는 `schema_version=2`를 유지하고 `studio_schema_version=1`을 함께 싣습니다. `app_version`은 빌드 버전에서 오고, `analytics_environment`는 production/development/validation을 구분합니다. `VITE_TELEMETRY_VALIDATION=true`를 명시한 검수 프로세스만 validation을 씁니다.

| 이벤트 | 의미 |
| --- | --- |
| `studio_import_*` | 가져오기 요청, 접수, 요청 실패. 고정 출처와 자막 포함 여부 |
| `studio_plan_update_*` / `studio_rescreen_*` | 계획 수정 또는 다시 인식, 그리고 그 프로젝트의 로컬 관찰 기록 교체 |
| `studio_confirm_*` | 제작 확정. 분석 경로, 목표 불리언, 화면 비율 기록 |
| `studio_screen_finished` | 첫 화면 재시도가 이미 확정된 계획을 이어 쓰면 바로 제작으로 들어가며 해당 production 응답만 추적합니다. 1차 선별을 다시 해야 할 때만 1차 선별 최종 상태를 추적합니다. local/ai는 recommended, manual/fallback은 따로. 예전 plan은 재시도 중인 완료로 치지 않음. 화면 스냅샷을 재사용해 빠른 확정의 누락 보고를 막고, 예전 진행 중 응답이 새 attempt를 완료시킬 수 없음 |
| `studio_production_finished` | completed/partial/failed, 이번 requested/succeeded/failed 목표, 결과 수, 백엔드 소요 시간 |
| `studio_draft_create/save/duplicate_*` | 사용자의 명시적 편집 동작. 키 입력, 자막, 제목, 장면 본문은 기록하지 않음 |
| `studio_rewrite_*` | 다시 쓰기 인터페이스 결과와 요청 소요 시간. 프롬프트/모델 답변은 올리지 않음 |
| `studio_export_*` / `studio_export_finished` | 내보내기 접수와 렌더링 최종 상태를 분리. 화면 비율, 고정 템플릿, 자막 스위치, 렌더링 소요 시간 |
| `studio_download_requested/saved/failed` | web은 requested만. native는 비어 있지 않은 파일을 실제로 저장했을 때만 saved |
| `vision_provider_save/test_*` | 시각 설정 저장과 테스트 결과. 모델 이름, 주소, key는 올리지 않음 |
| `studio_analysis_preferences_*` | 자막/시각 선호와 빠른 시각 판단 스위치 |
| `social_publish_*` / `social_publish_finished` | 게시 채널 접수와 플랫폼 결과를 분리. 고정 source_type=studio/legacy. scheduled/inbox/unknown은 completed로 치지 않음 |

`*`는 requested / accepted / request_failed를 뜻합니다. 동기 저장/다시 쓰기/테스트의 accepted는 인터페이스가 성공 응답을 줬다는 뜻이고, 가져오기/확정/내보내기의 accepted는 백그라운드가 접수했다는 뜻일 뿐입니다. `social_publish_finished`는 게이트웨이마다 현재 게시 화면의 관찰 기간에 한 번만 보고합니다. 화면을 닫은 뒤 백그라운드에서 뒤늦게 보고하지 않으며, 예약 뒤 실제로 게시됐는지는 플랫폼 기록을 봐야 합니다.

화면 경로는 `/import/:id`, `/project/:id/studio/:draftId`, `/project/:id/publish/:clipId` 같은 고정 템플릿만 보냅니다. 모든 Studio 속성은 열거값/숫자/불리언 허용 목록을 거칩니다. 프로젝트, 초안, 계획, 작업 ID는 로컬에 남깁니다. 최종 상태 `$insert_id`는 독립된 무작위 관찰 token으로, 재시작 뒤에도 중복 제거를 유지하지만 내부 ID와 연결할 수 없고 단계를 넘는 정확한 작업 퍼널에도 쓸 수 없습니다. 바뀌지 않는 같은 내보내기 작업이 중복 접수돼도 최종 상태는 중복으로 세지 않습니다.

제작 `result_count`는 이번 콘텐츠 클립/초안 결과 수일 뿐이며, 이전 초안 수나 렌더링된 파일 수가 아닙니다. `duration_ms`는 대기를 뺀 백그라운드 실행 시간이고, 요청 이벤트는 따로 `request_duration_ms`를 씁니다. 부분 실패는 기존 백엔드 `status=failed`를 유지하고 `outcome=partial`을 새로 붙여 제품 복구 흐름을 바꾸지 않습니다.

관찰 목록은 여전히 UI 온라인, 7일 TTL, 50개 용량, 개인정보 선택의 제약을 받습니다. 새 계약에 데이터가 없다고 아무도 안 쓴다고 추정할 수 없고, 예전 버전의 빠진 필드를 채워 넣을 수도 없습니다.

## Sentry

수집 경계는 Studio 1차 선별, 빠른 시각 추천 낮춤, 제작, 렌더링, 작업 제출, 문구 다시 쓰기, 시각 연결 테스트를 다룹니다. 네이티브 저장 고장은 프런트엔드가 보고합니다. HTTP 요청의 엔지니어링 예외는 백엔드가 맡고, 프런트엔드는 같은 저장/다시 쓰기 요청을 중복 보고하지 않습니다.

고정 태그 area=studio, phase, analysis_mode, goal, error_code, runtime, app_mode, build_environment를 유지합니다. 백엔드는 desktop/web의 environment를 유지하고, 데스크톱 실행기는 production/development의 build_environment를 명시적으로 넣으며, 다른 배포는 `AUTOCLIP_BUILD_ENVIRONMENT`를 설정할 수 있고 설정하지 않으면 unknown입니다. 프런트엔드 environment는 production/development를 이어 씁니다.

1.5.7(I650–I652)부터 보고량을 제어합니다: 패키징된 데스크톱 정식판이나 검수판만 Sentry를 초기화합니다. 백엔드는 mode=desktop, release가 알려져 있고, `AUTOCLIP_BUILD_ENVIRONMENT`가 정확히 production 또는 validation이어야 합니다. 프런트엔드는 PROD 빌드, 버전 번호가 알려져 있고, Tauri 안에서 실행 중이어야 합니다. pytest, `backend/tests`가 있는 소스 트리, 빌드 환경 미설정, web/Docker/스크립트, `tauri dev`, 브라우저 탭은 환경에 `SENTRY_DSN`이 있어도 모두 초기화하지 않습니다. SDK 쪽은 클라이언트 지문(명시적 fingerprint, 없으면 예외 유형 + 모듈/함수, 줄 번호와 본문 제외)으로 제한하며, 프로세스마다 시간당 같은 지문은 최대 5건입니다. 조회 인터페이스 `get_processing_status`, `get_ai_models` 오류는 프로세스마다 한 번만 보고합니다. 버린 이벤트는 한도를 쓰지 않습니다. Windows asyncio Proactor의 연결 끊김 잡음은 바로 버리며, 호출 스택에 `backend` 프레임이 없어야 합니다: ConnectionResetError(WinError 10054, 그리고 Proactor가 이 유형으로 바꾼 64 / 995), ConnectionAbortedError(10053), BrokenPipeError(109). 같은 유형이 업무 코드에서 나오거나 Proactor 콜백에서 백엔드로 들어간 뒤 던져지면 그대로 보고합니다. 이미 나간 예전 버전 설치 패키지는 영향을 받지 않으며, 서버 쪽 속도 제한은 따로 정합니다. 공급자가 이미 답한 실패(401/429/503 등 HTTP, 그리고 `invalid_key`, `rate_limited`, `upstream_unavailable` 같은 `upstream_error_type`)는 PostHog에만 넣고 Sentry에는 넣지 않습니다. 같은 기기에서 UTC 하루마다 처음 40건은 그대로 보내고, 그 뒤로는 10건마다 1건을 뽑으며, 상한은 120건입니다. 위에서 버린 공급자 오류는 이 한도를 쓰지 않습니다. 프런트엔드도 같은 규칙이며, 한도는 15건 뒤 표본 추출, 상한 40건입니다.

1.5.2 후보의 경보 보완 수정은 백엔드 `pipeline_stage` 태그를 추가하며 INGEST, SUBTITLE, ANALYZE, HIGHLIGHT, EXPORT, DONE만 허용합니다. 콘텐츠 작업이 단계는 있지만 오류 코드가 없는 구조화된 실패를 돌려주면 그 단계를 유지하고, 기존 예외 규칙대로 보고하며 알 수 없는 고장을 숨기지 않습니다. 개요 모델 요청 실패는 기존 통제된 실패 코드를 쓰고, 해석할 수 없는 답변은 invalid_response로 분류합니다. 요청 재생은 추가하지 않습니다. 빠른 시각 추천의 프레임 추출 프로세스 실패, 시간 초과, 파일 오류는 screening 경보를 유지하고 자막 계획으로 낮추며, 가져오기를 막지 않습니다. 이 보완은 아직 배포하지 않았고, 이미 있는 1.5.1 설치 패키지는 이 변경을 자동으로 받지 않습니다.

공개하지 않은 1.5.4 보완 수정은 로컬 `subprocess.TimeoutExpired`를 기존 `timeout` 코드로 분류하고, `render`, `screening` 같은 실제 단계를 유지합니다. 모델 서비스와 로컬 프로세스 모두 시간 초과가 날 수 있으므로, 쿼리는 `phase`와 `error_code`로 함께 묶어야 하며 모든 timeout을 공급자 고장으로 세면 안 됩니다. 기존 열거값과 SQL은 바뀌지 않습니다. 일반 I/O/권한 오류나 본문에 timeout이라는 글자만 있는 경우는 분류를 바꾸지 않습니다. 보완 검수는 실제 로컬 하위 프로세스 시간 초과로 분류, 렌더링 최종 상태, 원본 소재/완료 파일 보존, 다시 생성을 검증하고, 통계 최종 상태가 통제된 코드만 기록하며 중복 관찰이 제거되는지 확인합니다. 원래 사용자의 영상 합치기 시간 초과 원인은 아직 확인 중이므로, 이런 경계 회귀로 모든 렌더링 시간 초과를 없앴다고 주장할 수 없습니다.

검증 쿼리는 `release`와 `build_environment`로 거르고 `phase`, `error_code`, `pipeline_stage`, 이벤트 수로 묶어 봅니다. 운영 이벤트에는 `telemetry_test` 태그가 없을 수 있으므로 `-telemetry_test:true` 쿼리가 비었다고 운영 고장이 없다고 판단할 수 없습니다. `build_environment:production`으로 직접 걸러야 합니다. 새 단계는 실패 경계를 찾는 데만 쓰며, 구체적인 모델 답변이나 소재 내용을 추정하지 않습니다. 회귀는 프레임 추출 실패 시 시각 서비스를 부르지 않음, 자막 낮춤, 오류 코드 없는 단계 전달, 민감 정보 허용 목록을 다뤄야 하며, 새 설치 패키지로 정상 제작과 실패 뒤 복구를 검증해야 합니다.

ValueError 검증, 소재 없음, 시각 인증/속도 제한/거부는 warning이고, 다른 엔지니어링 예외는 error로 둡니다. 이 분류는 예외 유형과 통제된 코드에 따르며, 예외 본문을 해석하거나 올리지 않습니다. 콘텐츠 파이프라인은 llm_auth_invalid로 상위 401/403 인증 실패를 구분하고, llm_not_configured는 키를 설정하지 않은 경우에만 씁니다. 자막/받아쓰기, timeline_empty 같은 구조화된 실패 코드를 유지해 warning으로 분류하고, 분류 없는 RuntimeError로 더 감싸지 않습니다. 일반 ValueError는 validation으로만 분류합니다. 모델이 200을 돌려줬지만 내용 검증에 실패하면 `ModelResponseInvalid`를 던지고 `invalid_response`(모델 쪽, R29)로 분류합니다. 기존 가져오기의 typed failure 분류는 계속 유지합니다. ConnectionResetError를 가리지 않았고, 기존 알림 수신자나 임계값도 바꾸지 않았습니다.

링크 가져오기가 영상 사이트에 거부되면(yt-dlp가 HTTP 403/412/429 보고, 예: 빌리빌리(B站)의 데이터센터 IP 위험 제어) `source_blocked`로 분류합니다: 로컬 실패 기록은 오류 코드와 `failure_stage=ingest`를 유지하고, 사이트 상태 코드는 **기록하지 않습니다**(local 귀속은 `http_status`를 싣지 않음. `success_rate.sql`은 error_code로 빼고 화면 안내도 error_code로 판단하므로 둘 다 사이트 상태 코드에 기대지 않음). 화면에는 번역 가능한 "네트워크를 바꾸거나 브라우저 Cookie 선택(换网络或选浏览器 Cookie)" 안내를 띄웁니다. 이런 환경 원인의 예상된 실패는 Sentry로 **보내지 않습니다**(`UNREPORTED_STUDIO_ERROR_CODES`, `capture_studio_exception`과 `before_send` 이중 필터).

원본을 찾을 수 없으면(HTTP 404/410, 삭제됨, 또는 "Video unavailable"만 있음) `source_not_found`로 분류하며, 마찬가지로 오류 코드와 `failure_stage=ingest`만 기록하고 링크, 사이트 원문, 상태 코드는 기록하지 않으며, Sentry로 보내지 않고, 제품 성공률에서는 error_code로 뺍니다. 비공개, 지역이나 연령 제한, 저작권, 그리고 로그인으로 사람 확인을 요구하지만 HTTP 403/412/429로 떨어지지 않은 경우는 여전히 `source_blocked`이며, 공개 영상으로 바꾸거나 가져올 때 로그인된 브라우저의 Cookie를 쓰라고 안내합니다. 브라우저 로그인 저장소가 사용 중이어서 Cookie를 읽지 못해도 `source_blocked`로 기록하며(사이트 상태 코드 없음, 보고 안 함), 화면은 "그 브라우저를 완전히 종료하거나 로그인된 다른 브라우저로 바꾸기(完全退出该浏览器或换一个已登录的浏览器)" 문구를 씁니다. 실패 화면의 주 버튼은 가져오기로 돌아가 브라우저 선택을 펼칩니다. 이것이 사이트가 통과시켜 준다는 보장은 아닙니다.

원본 영상 자체가 자막 경로를 탈 수 없으면 어떤 모델 호출보다 먼저 실패합니다(`backend/pipeline/media_precheck.py`, 가져오기 1차 선별, 제작 확정, 콘텐츠 파이프라인 진입점, 기존 가져오기 작업이 함께 씀): 가장 짧은 클립(짧은 영상 등급 10초)보다 짧으면 `source_too_short`, 오디오 트랙이 없고 첨부된 SRT도 없으면 `source_no_audio`로 분류합니다. 화면 경로를 탈 수 있으면(화면 인식이 켜져 있고 모델이 이미지를 지원) 소리 없는 영상도 화면 1차 선별로 넘기며, 1차 선별이 여전히 자막 경로를 고를 때만 실패합니다. 둘 다 사용자 소재 문제이지 고장이 아닙니다: 로컬 실패 기록은 오류 코드와 실패 단계를 유지하고, 화면에는 번역 가능한 고정 문구를 띄우며, Sentry로 **보내지 않습니다**(`UNREPORTED_STUDIO_ERROR_CODES`. 기존 가져오기 작업은 `ImportSourceUnusable`을 쓰고 `before_send`가 `import_failure=source-input`으로 버림). 받아쓰기 실패 문구는 더 이상 내부 예외 이름(예: `IndexError`)을 싣지 않고, 예외 유형은 로컬 로그에만 남깁니다.

프로세스가 종료될 때 아직 돌던 Studio 작업(1차 선별 / 콘텐츠 제작 / 렌더링)은 더 이어지지 않습니다. 시작할 때(`backend/services/studio/restart_recovery.py`)와 첫 화면 목록, 프로젝트를 열어 `studio.json`을 읽을 때, 복구 로직이 이런 generation / analysis를 실패로 영속화합니다: 오류 코드 `service_restarted`, 문구 "앱이 방금 다시 시작되어 이번 제작이 중단됐습니다. 다시 시도해 주세요.(应用刚重启，这次制作已中断，请重试。)", 그리고 프로젝트 색인에 동기화해 첫 화면에 실패 원인과 "다시 생성(重新生成)" 진입점을 보여 줍니다(프로젝트로 들어가 기존 `/studio/{id}/analyze`나 단건 재시도를 탐). 아직 실행 중인 CLI / MCP 제작 프로세스(`generation.producer`)는 영향을 받지 않습니다. `service_restarted`는 환경 이벤트이므로 Sentry로 보내지 않습니다(`UNREPORTED_STUDIO_ERROR_CODES`).

- [Studio 엔지니어링 예외](https://autoclip-ts.sentry.io/issues/views/226393/)
- [Studio 설정/소재 경고](https://autoclip-ts.sentry.io/issues/views/226394/)
- [이번 검수 예외](https://autoclip-ts.sentry.io/issues/PYTHON-FASTAPI-17)

`before_send`는 계속 본문, 변수, 요청, 문맥, 브레드크럼을 빼고 파일 이름/함수/줄 번호는 남깁니다. 보낼 때마다 충돌 보고 스위치를 다시 확인합니다. 공유 분석 오류는 다중 목표 제작 한 번에 명시적으로 한 번만 수집합니다. 모니터링 예외는 주 동작에 영향을 주지 않습니다.

## 검수와 제한

별도의 `/private/tmp` 데이터 폴더, 실제 앱 팩토리, Vite 화면을 썼습니다. 기존 모니터링 DSN/공개 프로젝트 key만 불러왔고, 사용자 소재, 모델 설정, 게시 계정은 복사하지 않았습니다. 직접 만든 손상된 MP4를 실제 첫 화면에서 가져왔습니다: Sentry가 PYTHON-FASTAPI-17을 받았고, 스택은 jobs.py `_inspect` → planning.py `recommend`로 읽을 수 있었으며, area/phase/build_environment/telemetry_test 태그가 남고 본문은 가려졌습니다. PostHog의 validation 쿼리는 가져오기 접수, 계획 수정, 1차 선별 실패/정상 추천, 제작 확정, 제작 실패 이벤트를 실제로 받았고, 마지막 제작 실패에는 llm_not_configured가 붙었습니다. 직접 만든 단색 영상과 테스트 자막으로 바꾼 뒤 다시 인식하자 정상 자막 추천으로 돌아왔고, 제작을 확정하자 실제 모델 설정 없음 실패가 일어났습니다. 처음에는 이 실패가 RuntimeError로 잘못 분류됐고, 구조화된 오류 코드 전달을 고친 뒤 다시 검증하자 Sentry가 [PYTHON-FASTAPI-19](https://autoclip-ts.sentry.io/issues/PYTHON-FASTAPI-19)를 받았습니다(warning, phase=production, error_code=llm_not_configured). 중간의 PYTHON-FASTAPI-18은 테스트 표본이며, 저장한 두 화면 모두 테스트 표시를 뺍니다.

자동 검증: 백엔드 전체 619개 통과. 마지막 목표 개수 순서 조정 뒤 관련 58개를 따로 돌려 통과. 프런트엔드 136개 통과, typecheck/lint/build 통과. 빌드에는 여전히 기존의 큰 chunk 안내가 나옵니다.

새 설치 패키지는 배포하지 않았습니다. 네이티브 데스크톱 저장은 코드와 회귀 스텁으로 검증했고, 이번에 macOS/Windows 정식 패키지를 다시 만들지는 않았습니다. 다중 목표 부분 성공, 개인정보 끄기, 중복 관찰은 오프라인 회귀로 통과했습니다. 실제 소셜 계정에 게시하지 않았고, 유료 모델 검수도 하지 않았습니다. Sentry 화면은 처음 불러올 때 오류가 났다가 다시 시도하자 복구됐습니다. 엔지니어링 예외와 설정/소재 경고 두 Issue View를 저장했고 telemetry_test=true를 뺐습니다. 알림 규칙은 만들지 않았습니다.

자동 제작이 어떤 버전도 만들기 전에 실패하면, 결과 화면의 "다시 시도(重试)"는 그 프로젝트에 저장된 가져오기 옵션과 원본 소재를 다시 씁니다. 이미 있는 버전의 실패는 계속 단건 재시도를 씁니다. 복구 시도는 flow_id를 이어 쓰지만 studio_generation_finished의 attempt_id를 새로 등록하고, 최종 상태는 시도 단위로 중복을 없앱니다. 검수는 먼저 실제 실패 코드를 보고, 전제 조건을 고친 뒤 화면에서 재시도해 성공하고, validation 쿼리에서 같은 flow의 실패와 성공을 봐야 합니다. 두 이벤트를 독립된 두 흐름으로 세면 안 됩니다.

1.5.7 R11: 화면 표본 추출(`intelligence.sample()`과 그 길이 탐지)에서 ffmpeg 프레임 추출 실패나 시간 초과는 `FrameExtractError`로 통일하며, 오류 코드 `frame_extract_failed`(`STUDIO_ERROR_CODES`에 속하는 제품 실패, 성공률 분모에 들어감), 단계 `sample`입니다. 더 이상 시각 서비스를 쓸 수 없는 경우로 기록하지 않습니다. AUTO 1차 선별이 이를 만나면 자막으로 바꾸고 계획에 `degrade_reason=frame_extract_subtitle_fallback`을 기록합니다. 소재가 120분을 넘으면 시각 설정 확인과 1차 선별 전에 바로 자막으로 가며 `degrade_reason=source_too_long_subtitle_route`를 기록합니다. 이 둘은 성공한 영상 생성의 낮춤 이유이며 실패 코드가 아닙니다.
