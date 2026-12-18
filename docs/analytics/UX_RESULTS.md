# 완성 영상 카드

Q5, Q6, Q7. 기본값은 모두 꺼짐입니다. 통계가 꺼져 있으면 이 이벤트를 보내지 않고 스위치도 요청하지 않습니다.

## 스위치

| 스위치 | 기본값 | 켜면 |
|---|---|---|
| `publish_pack_v2` | `separate` | `combined`일 때 카드에 동작 하나: 문구 복사(출처 줄 포함), 영상과 표지 저장. 샤오훙수(小红书) 표지는 3:4로 표시 |
| `render_top_first` | `limit10` | `top3`일 때 플랫폼마다 점수가 가장 높은 3개만 자동으로 만들고, 가장 높은 하나를 먼저 렌더링. 점수 없는 초안은 여전히 모두 렌더링 |
| `clip_reasons` | `false` | 카드마다 선정 이유 한 줄 |

`limit10`은 지금의 상위 10개를 유지합니다. 그룹은 스위치가 실제로 값을 받은 뒤(로컬 덮어쓰기, 원격, 개발 변수, 만료되지 않은 캐시)에만 새 이벤트를 보냅니다.

## 계획과의 차이

- 표지 주소는 원래 샤오훙수(小红书) 3:4 디자인 이미지를 돌려줍니다. 이전에는 카드가 이를 약 56px 썸네일로 줄였고, zip 안에만 전체 표지가 있었습니다. 이번에는 `combined`에서 같은 이미지를 3:4로 펼쳐 보여 주며, 표지를 따로 만들지 않습니다.
- 일반 「게시 문구 복사」에는 여전히 출처 줄을 붙이지 않습니다. 출처 줄은 합친 동작에만 붙습니다.
- 시스템 공유, AirDrop, QR 코드 넘기기는 만들지 않았으므로 `share_target`에 `system_share`, `airdrop`, `qr_handoff`를 넣지 않았습니다.
- 선정 이유는 클립에 이미 있는 `recommend_reason`(내용 클립) 또는 화면 `evidence`(하이라이트)를 씁니다. 없으면 구도 설명을 쓰고, 그것도 없으면 고정 문장 「내용 완성도 기준으로 고른 구간」을 씁니다. 가져오기 전체의 계획 이유는 카드마다 복사하지 않습니다. 이 문장은 이 PC에만 보이고 이벤트에는 들어가지 않습니다.
- `studio_first_clip_ready.ttfc_ms`는 `generation.created_at`부터 렌더링 작업의 `finished_at`까지입니다. 다운로드, 받아쓰기, 분석에는 단계별 타임스탬프가 따로 없어서 `stage_ms_download`, `stage_ms_transcribe`, `stage_ms_analyze`는 채우지 않습니다. 렌더링 시간이 있을 때만 `stage_ms_render`를 채웁니다.
- PostHog에 원격 스위치를 만들지 않았고, validation 환경의 실제 이벤트 스크린숏도 없습니다. 기본이 꺼짐이라 실험에 들어가지 않은 기기는 새 이벤트를 보내지 않습니다.

## 이벤트

| 이벤트 | 시점 | 속성 |
|---|---|---|
| `studio_output_shared` | 「문구 복사하고 영상과 표지 저장」을 눌러 복사에 성공했고, `publish_pack_v2`가 값을 받았을 때 | `share_target=copy_and_save`, 그리고 기존 `strategy_id`, `template`, `packaging_style` |
| `studio_download_requested/saved/failed` | 같은 저장 동작 | `artifact_type=combined`. 샤오훙수(小红书)는 `cover_3x4` 추가 |
| `studio_first_clip_ready` | 관찰기가 첫 완성 영상 완료를 봤고, `render_top_first`가 값을 받았을 때 | `ttfc_ms`, `strategy_id`, `template`, `stage_ms_render` |
| `studio_output_rated`, 기존 다운로드 이벤트 | `clip_reasons`는 이벤트를 새로 만들지 않음 | 평가와 다운로드율로 비교 |

쿼리는 `ux_results.sql`을 봅니다.
