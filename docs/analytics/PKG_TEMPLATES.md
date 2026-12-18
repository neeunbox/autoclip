# HTML 포장 템플릿(`pkg_templates_v1`)

잡지 스타일(editorial)과 스트리트 빠른 편집(street). 기본값은 꺼짐입니다. `autoclip_safe_mode`가 켜지면 꺼짐으로 돌아가며, 운영자가 `AUTOCLIP_FLAGS=pkg_templates_v1=on`으로 명시해서 켤 때만 예외입니다.

통계 동의가 없으면 이 스위치를 요청하지 않습니다. 이벤트는 여전히 `captureBusinessEvent()`를 거치며, 통계가 꺼지면 보내지 않고 나중에 보충해서 보내지도 않습니다.

## 이벤트

이미 있는 의미의 집계는 원래 이벤트를 확장합니다. 템플릿 렌더링은 새로운 의미라서 따로 한 개를 둡니다.

| 이벤트 | 시점 | 속성 |
|---|---|---|
| `studio_template_render_finished` | 완성 영상 한 개의 템플릿 렌더링이 끝남(하향과 건너뛰기 포함) | `template`, `requested_template`, `encoder`, `downgraded`, `downgrade_reason`, `os`, `cpu_count`, `duration_ms`, `failure_reason`, `outcome`, `strategy_id`, `flow_id` |
| `studio_template_overridden` | 가져오기 전에 현재 스타일을 다른 것으로 바꿈 | `from_template`, `to_template`, `stage=pre_import`, `flow_id`. 추천을 알고 있으면 `recommended`, 조작 출처 `input=mouse\|keyboard`도 있음 |
| `studio_template_picker_shown` | 텍스트나 카드 선택기가 한 소재에 추천을 보여 줌 | `recommended`, `reason_code`, `flag_variant=visual\|text`, `source_kind=link\|file\|none`, `latency_ms` |
| `studio_template_preview_played` | 카드 하나가 2.5초 무음 미리보기를 재생하기 시작함 | `template`, `trigger=hover\|focus\|keyboard\|button\|select`, `first_frame_ms`, `is_recommended` |
| `studio_template_preview_failed` | 미리보기 디코딩이나 로드 실패 | `template`, `error_kind=decode\|stalled\|unsupported\|unknown` |
| `studio_template_restore_recommended` | 사용자가 추천으로 되돌리기를 누름 | `from_template`, `recommended` |
| `studio_generation_finished` | 전체 생성이 끝남 | `outcome`을 그대로 씀. 그 밖에 `editorial_count` / `street_count` / `news_count` / `cinema_count` / `classic_count` / `html_downgrade_count`. 가져올 때 추천을 기록했으면 `recommended_template`과 `accepted_recommendation`(고른 스타일이 추천과 같으면 true)도 있음 |
| `studio_output_shared` / `studio_download_*` | 문구 복사나 다운로드 | 기존 이벤트를 그대로 쓰며, `template`에 `editorial` / `street` / `classic` 추가. 같은 완성 영상에 `recommended_template`과 `accepted_recommendation`을 붙임 |

`downgrade_reason`: `none` / `over_budget` / `missing_runtime` / `intel_mac_unverified` / `rank` / `flag_off` / `aspect_mismatch` / `capture` / `encode`.

`outcome`: `completed` / `downgraded` / `failed` / `skipped`. 4위 이하 자동 세로 영상은 `outcome=skipped`, `downgraded=false`, `downgrade_reason=rank`이며 `html_downgrade_count`에 넣지 않습니다. `template`은 실제로 입힌 템플릿입니다. 하향하거나 건너뛴 뒤에는 `classic`이고, `requested_template`은 여전히 가져올 때 고른 `editorial`이나 `street`입니다.

`duration_ms`는 오버레이 프레임 캡처와 ffv1 인코딩 소요 시간입니다. 전체 렌더링 시간은 여전히 작업 자체의 `duration_ms`에 기록합니다.

`failure_reason`: `none` / `capture` / `encode` / `runtime` / `timeout` / `unknown`. ffmpeg 원문, 경로, 자막은 보내지 않습니다.

`encoder`: `libx264` / `h264_nvenc` / `h264_qsv` / `h264_amf` / `h264_videotoolbox`.

프레임 캡처나 인코딩에서 오류가 나면 Sentry는 `phase=packaging_html`을 쓰고, 메시지 안의 경로와 문구는 기존 정리 규칙에 따라 버립니다.

## 대시보드

쿼리는 `pkg_templates.sql`에 있습니다. 생성 성공률은 `studio_generation_finished`의 `outcome`으로 봅니다. 렌더링 p90은 `studio_template_render_finished.duration_ms`로 봅니다. 변경률은 `studio_template_overridden`을 템플릿이 있는 생성 수로 나눈 값입니다. 추천 채택률은 `recommended_template`이 있는 생성 중 `accepted_recommendation = true`의 비율입니다. 다운로드와 복사는 `studio_download_saved`와 `studio_output_shared`를 그대로 쓰며 `template`별로 나눕니다.

가드레일(`pkg_templates_v1`): 생성 실패율 증가는 2%포인트 이하, 렌더링 p90은 classic의 2배 이하, 포장 하향 비율은 10% 이하.

## 1.5.7에서 완성 영상에 연결한 범위

가져오기 화면에서 스위치가 켜져 있고 세로 플랫폼을 고르면 기본값은 잡지 스타일이며, 스트리트 빠른 편집이나 클래식 포장으로 바꿀 수 있습니다. 점수가 가장 높은 자동 세로 완성 영상 3개는 고른 HTML 템플릿을 쓰며, 오버레이는 ffmpeg의 두 번째 입력입니다. 같은 영상을 다른 세로 플랫폼으로도 낼 때는 두 렌더링 모두 HTML을 거칩니다. 세로 플랫폼이 두 개면 렌더링은 6번입니다(3개 × 플랫폼 2개). 채운 내용이 같은 오버레이는 캐시를 재사용할 수 있어 프레임 캡처 횟수가 렌더링 횟수보다 적을 수 있습니다. 나머지 자동 세로 영상은 `rank`로 기록하고 건너뛰어 클래식 포장을 쓰며, 하향으로 세지 않습니다. 자동 렌더링 개수를 넘는 구간은 여전히 on_demand이며 HTML을 캡처하지 않습니다.

HTML 완성 영상마다 프레임 캡처(브라우저 시작, 페이지 열기, setData, 스크린샷 포함)와 ffv1 인코딩이 한 예산을 함께 씁니다. 기본 90초이며 `AUTOCLIP_TEMPLATE_BUDGET_SEC`로 바꿀 수 있습니다(1–600). 시간 초과, 런타임 없음, 캡처 실패, 인코딩 실패는 모두 클래식으로 하향하며, 인코더 실패 때문에 내보내기가 실패하지는 않습니다. 인코딩은 임시 파일에 쓰고 성공한 뒤에 캐시로 바꿉니다. 실패하면 반쯤 만든 파일을 지웁니다. 망가진 캐시를 완성품으로 재사용하지 않습니다. 캐시 폴더의 concat 목록은 쓰고 나면 바로 지우고, 오버레이 폴더는 512 MiB 상한이 있으며 남은 `.partial`과 `.ffconcat`도 지웁니다. Intel(x86_64) Mac은 클래식으로 고정하며 이유는 `intel_mac_unverified`입니다. 이 경로는 Intel Mac에서 실행해 본 적이 없어 미검증으로 표시합니다.

다운로드와 문구 복사는 `studio_download_*` / `studio_output_shared`를 그대로 씁니다. 완성 영상 결과에 `template_render`가 있으면 `template`은 실제로 렌더링한 `editorial` / `street` / `classic`을 씁니다.

## 이번 버전에서 하지 않는 것

`pkg_template_picker_visual`을 켜면 가져오기 화면이 텍스트 선택기 대신 9:16 카드 세 장을 쓰고 `POST /studio/template-recommend`를 부릅니다. 이 API는 파일 머리만 보거나 링크를 받기만 하고 내려받지 않으며, 2초 안에 결과가 없으면 잡지 스타일에 머뭅니다. 두 스위치 모두 기본값은 꺼짐입니다. 팟캐스트 HTML 템플릿, `publish_pack_v2`, 차단형 품질 검사는 없습니다. 스티커는 만들지 않습니다. CLI / MCP에는 아직 `--template`이 없습니다. HTML 채우기는 기존 포장 필드(제목, 자막, 이미 있는 kicker / emphasis / numbers / gloss)를 씁니다. PostHog 프로젝트에는 아직 이 스위치들을 만들지 않았고, validation 환경 스크린샷도 아직 없습니다. 전체 공개 전까지 기본값은 꺼짐으로 둡니다.
