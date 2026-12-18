# 빠른 영상 만들기와 템플릿 포장: 추적 이벤트 보충 설명

2026-09-30. 브랜치 `worktree-project-diagnosis`, main `8968916b`를 병합함([신규 사용자와 Studio 데이터 순환](NEW_USER_STUDIO_V2.md) 포함). 이 문서는 코드만 설명하며, 배포되었거나 온라인 대시보드가 갱신되었다는 뜻이 아닙니다.

## 왜 보충하는가

빠른 영상 만들기가 새 기본 흐름이 된 뒤로는 가져오기 → 자동 이해 → 플랫폼별 버전 자동 파생 → 백엔드 자동 렌더링 순서로 진행되며, **"방안 확인" 단계도, 프런트엔드가 시작하는 내보내기도 없습니다**. main의 관찰 로직을 그대로 쓰면 다음과 같이 됩니다.

| 예전 관찰 | 자동 영상 만들기에서 보이는 모습 |
|---|---|
| `studio_screen_finished` | `awaiting_confirmation`에서만 끝나므로 자동 영상 만들기에서는 절대 보고되지 않음. 화면에 돌아왔을 때 이미 렌더링이 실패했으면 1차 선별 실패로 잘못 기록됨 |
| `studio_production_finished` | 방안 확인에 걸려 있어 자동 영상 만들기는 등록되지 않음 |
| `studio_export_*` | 버전은 백엔드가 제출하므로 프런트엔드 내보내기 요청이 없음 |
| `studio_auto_generation_finished`(이전 버전) | 결과 화면이 열린 채 종료 상태에 도달했을 때만 보고. 도중에 떠나면 종료 상태가 없음 |

또 새 기능(플랫폼 템플릿, 포장 스타일, 화자 구도, 포장 하향, 원본 영상 자막, Shorts 자르기)에는 데이터가 전혀 없었습니다.

## 변경 사항

| 이벤트 / 필드 | 의미 |
|---|---|
| `studio_screen_finished` + `outcome=auto_started` | 자동 영상 만들기가 제작이나 렌더링 단계에 들어가면 이후 성패와 상관없이 1차 선별 종료로 봄. "실패" 판단보다 먼저 처리해 잘못 기록되지 않게 함 |
| `studio_generation_finished`(새로 추가, `studio_auto_generation_finished` 대체) | 가져올 때 `studio-generation` 관찰을 등록하고 main의 관찰과 함께 저장. 생성이 `completed/partial/failed`에 이르면 한 번 보고. 다음에 프로젝트를 열 때 보충 보고 가능 |
| 생성 요약 집계 | `variant_count`, `completed_variant_count`, `failed_variant_count`, `skipped_variant_count`, `platform_count`, `interview_count`, `podcast_count`, `landscape_count`, `speaker_framed_count`, `packaging_fallback_count`, `trimmed_count`, 불리언 `burned_captions`. `duration_ms`는 백엔드 `generation.created_at` → `finished_at`으로 계산하며 관찰 시각을 쓰지 않음 |
| 초안 저장/복사/다시 쓰기/내보내기 | `template`, `packaging_style`, `tags_enabled`, `packaging_fallback` 추가. `layout` 열거형에 `window` 추가. `auto_frame_retained`는 `crop`과 `window`를 모두 인정 |
| 완성 영상 다운로드(requested/saved/failed) | 완성 영상 카드 다운로드에 `strategy_id`, `template`, `packaging_style`, `framing` 포함 |
| `studio_output_shared` / `studio_output_rated` | main의 `flow_id`, `material_origin` 맥락과 위 버전 열거형 포함 |
| `studio_variant_produce_requested/accepted/request_failed`(새로 추가) | 사용자가 「이것 만들기」를 눌러 후보 구간을 생성함. `strategy_id` 포함 |
| `on_demand_variant_count`(생성 요약에 추가) | 점수가 가장 높은 10개만 자동 렌더링하고 나머지는 후보로 둠. 이번에 후보를 몇 개 남겼는지 나타냄 |

백엔드 쪽 협조: 자동 영상 만들기는 제작/렌더링/종료 각 단계에서 `analysis.run_id`를 유지합니다(main의 관찰은 run 단위로 맞춤). 생성 종료 상태는 `generation.finished_at`에 씁니다. 자동 구도 결과는 `framing_source=auto`로 써서 main의 "자동 구도 유지" 지표가 자동 영상 만들기까지 포함하게 합니다.

## 개인정보 범위

새 필드는 모두 열거형, 개수, 불리언이며 `safeStudioProperties` 허용 목록을 거칩니다.

- `template`: interview_zh / podcast_en / landscape / none
- `packaging_style`: classic / boxed / spotlight / pop / cinematic
- `framing`: speaker / full_frame / full_frame_pending / full_frame_captions
- `outcome`에 auto_started 추가

제목, 자막, 번역문, 이름표의 인물 이름, 댓글 태그 문구, 강조 단어, 원본 영상 제목이나 채널 이름은 올리지 않습니다. `frontend/tests/analytics-auto-generation.real-backend.cjs`(응답은 실제 백엔드가 만들며 CI의 백엔드 작업에서 실행)가 요약 집계, 허용 목록이 제목과 인물 이름을 버리는지, 자동 영상 만들기의 1차 선별 결과, 생성 종료 상태가 한 번만 보고되는지를 다룹니다.

## 책임자가 답할 수 있는 질문

- 자동 영상 만들기의 완료, 부분 성공, 실패 비율과 플랫폼 템플릿별 비중.
- 화자 구도 적용률(`speaker_framed_count / variant_count`)과 포장 하향 비율(`packaging_fallback_count`). 하향이 많으면 텍스트 모델을 쓸 수 없거나 부적합한 결과를 돌려준 것이므로 Sentry를 봐야 합니다.
- 어떤 템플릿/스타일의 완성 영상이 다운로드·공유되고 "바로 쓸 수 있음" 평가를 받는지. 평가는 드물게 하는 표본 조사라 상대적 차이만 볼 수 있습니다.
- 사용자가 Studio에서 스타일을 바꾸거나 댓글 태그를 끄는 비율(초안 저장의 `packaging_style`, `tags_enabled`).

## 출시 뒤 아직 검증할 것

새 이벤트와 필드는 validation 환경에서 실제로 수집한 다음, PostHog 대시보드에 "빠른 영상 만들기" 묶음을 더해야 합니다(`studio_generation_finished`는 `outcome`별, 다운로드는 `template`/`packaging_style`별). schema 1, 이전 버전 `studio_auto_generation_finished`, 이번 버전은 버전을 넘어 합치거나 비교할 수 없습니다.

2026-10-01 배포 전 보충: [클라이언트 새 흐름과 실제 전달 재검토](QUICK_OUTPUT_RELEASE_1_5.md).
