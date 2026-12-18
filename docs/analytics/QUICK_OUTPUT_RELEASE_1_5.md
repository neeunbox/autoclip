# 1.5 출시 전 클라이언트 이벤트 수집 재검토(2026-10-01)

이번 재검토는 실제 UI → API → 백그라운드 작업 관찰 → 전달 결과를 확인했으며, 버튼 클릭·요청 접수·파일 저장을 성공과 섞지 않았습니다. 기존의 시작/버전/익명 기기, 페이지 이동, 첫 안내, 모델 탐색/테스트/저장, 예시, 가져오기, 제작, 렌더링, 네이티브 다운로드, 플랫폼 게시, 평가, 피드백 경로는 그대로 둡니다.

## 이번에 보강한 것

| 경로 | 관찰 가능한 결과 |
|---|---|
| 세로 레이아웃 | import requested/accepted와 generation finished의 `portrait_style=auto/interview/podcast`. 플랫폼 언어는 바꾸지 않음 |
| 엔딩 설정 | `output_branding_save_requested/finished`. `brand_outro_enabled`는 요청 의도 또는 저장된 값만 기록 |
| 자동 제작 엔딩 | `outro_applied_count` / `outro_fallback_count` / `outro_unknown_count`. 완료된 영상만 포함하며, 설정을 끈 것은 실패가 아님 |
| 화면 구도 대체 | generation finished에서 `full_frame_count` / `framing_pending_count` / `framing_captions_count`를 나눔. speaker_framed_count와 함께 관찰 |
| 게시 패키지 다운로드 | 네이티브 `studio_download_requested/saved/failed` + `artifact_type=publish_kit`. 브라우저는 requested만 보고. 영상은 video |
| 게시 문구 편집 | `studio_post_save_requested/accepted/request_failed`, 본문은 올리지 않음 |
| AI 표지 다시 디자인 | `studio_cover_redesign_requested/accepted/request_failed/finished`. 백그라운드 작업의 최종 상태는 페이지 이동/재시작 뒤에도 보충 보고 가능, 접수는 완료가 아님 |
| 단일 재시도/대안 생성 | 원래 요청 이벤트 + `studio_variant_finished`. 이번 render job 기준으로 맞추며, 옛 실패가 새 재시도를 소비하지 않음. 실제 엔딩과 경고 수는 결과와 함께 보고 |
| 편집기 내보내기 | `studio_export_finished`에 `outro_applied` / `warning_count` 추가, 경고 원문은 올리지 않음 |

옛 오탐 수정: 가져오기에서 엔딩 인자를 넘기지 않았을 때 켜진 것으로 가정하지 않습니다. 완료 시점에는 백그라운드 generation/job을 기준으로 합니다. 새 속성은 Studio schema 2 / experience schema 1의 추가 필드입니다. 옛 이벤트에 필드가 없으면 알 수 없음으로 처리하며 false로 채우지 않습니다.

개인정보: 열거값, 불리언, 개수, 익명 연결 token만 허용합니다. 내부 ID, 경로, 제목, 자막, 문구, URL, 모델 응답, 키는 이 PC에 남습니다. 통계를 끄면 관찰 대기 작업을 정리하고 진행 중인 요청을 무효로 합니다. 다시 켜도 재전송하지 않습니다. CLI/MCP는 자동 수집을 새로 추가하지 않습니다.

## 검수

- 프런트엔드 198 tests passed. typecheck / lint / production build 통과. 새 테스트는 실제 API, 백그라운드 작업 재시작 복구/중복 제거, 옛 실패와 새 재시도 분리, 엔딩 끔/실패/알 수 없음, 게시 패키지 저장/실패/브라우저 의도와 중간 종료 통계를 다룹니다.
- GitHub 정식 빌드에는 공개 PostHog client key, 프런트·백엔드 Sentry DSN, sourcemap 업로드 자격 증명이 설정돼 있습니다. 재검토에서는 Secret 이름만 읽고 값은 읽지 않았습니다.
- 기존 PostHog 신규 사용자/Studio V2 대시보드를 열어 안내와 모델 탐색의 운영 데이터가 들어오는 것을 확인했습니다. 기존 전달 차트는 빠른 제작 새 이벤트를 아직 다루지 않으므로, 그 빈 결과로 1.5 사용자가 없다고 판단할 수 없습니다. 새 쿼리는 [빠른 제작 전달](quick_output_release.sql)을 보며, 출시 뒤 버전과 production/validation을 나눠 확인합니다.
- 별도 validation 페이지가 실제 SDK와 현재 수집 모듈로 합성 상태를 보냈습니다. PostHog 수신 측에서 엔딩 설정, 게시 패키지 저장, AI 표지 완료 이벤트와 app_version=1.5.0, analytics_environment=validation, artifact_type=publish_kit, outro_applied=false, Studio schema 2를 확인했습니다. 합성 상태는 실제 제작/디스크 전달의 증거가 아닙니다. 정식 패키지는 실제 수집 데이터를 계속 봐야 합니다.
- AI 표지도 화면이 받은 최종 상태로 정산해, 다시 만들 때 이전 기록을 덮어쓰지 않게 했습니다. 백그라운드 관찰과 중복 제거를 함께 씁니다. telemetry_test를 제외한 Sentry에는 현재 1.5 오류 샘플이 없지만, 이를 근거로 오류 0을 주장하지 않습니다. 기존 대시보드의 과거 기준은 그대로 둡니다.
