# 기능 플래그

새 화면은 기본적으로 꺼져 있습니다(1.5.7부터 편집 스타일 `pkg_templates_v1`, 스타일 카드 `pkg_template_picker_visual`, `mcp_v2_tools`는 예외로 기본 켜짐). 사용자가 「설정 → 앱 → 익명 사용 통계」를 켰을 때만 데스크톱 앱이 PostHog에 플래그를 요청합니다. 통계가 꺼져 있거나, key가 설정되지 않았거나, 요청이 실패하면 모든 플래그는 `frontend/src/analytics/flags.defaults.json`의 안전한 기본값을 씁니다.

## 값 결정 순서

1. 로컬 재정의: 개발 빌드의 「설정 → 앱 → 실험 기능」에만 있습니다. 정식 배포본에는 이 섹션이 보이지 않아 사용자가 실수로 건드리지 않습니다. 재정의는 이 컴퓨터에만 저장됩니다.
2. `autoclip_safe_mode`가 켜지면 나머지 새 기능은 기본값인 꺼짐으로 돌아갑니다. 개별 플래그에 대한 로컬 재정의는 여전히 우선합니다. `qa_gate_blocking`은 예외로, 안전 모드가 이 값을 강제로 `off`로 만들어 로컬 재정의보다 우선합니다.
3. 통계가 켜져 있으면 이미 불러온 PostHog 값을 쓰고, 7일짜리 로컬 캐시에 기록합니다.
4. 개발 빌드의 `VITE_FLAGS`(`name=value`, 쉼표로 구분). 정식 배포본은 무시합니다.
5. 통계가 켜져 있고 더 새로운 원격 값이 없으면 만료되지 않은 캐시를 씁니다.
6. 빌드 기본값.

통계가 꺼져 있으면 캐시를 읽지 않고 `getFeatureFlag` / `reloadFeatureFlags`도 호출하지 않습니다. 통계를 끄면 이미 초기화된 SDK의 플래그 폴링이 멈춥니다.

## 버전별 대상 지정

모든 플래그 요청에는 `app_version`이 붙습니다. SDK의 `loaded` 콜백(첫 플래그 요청보다 먼저)과, 통계를 다시 켜고 플래그를 다시 가져오기 전에 `setPersonPropertiesForFlags({ app_version })`를 호출하고, 동시에 이벤트 슈퍼 속성으로 `register`합니다. 값은 `VITE_APP_VERSION`(기본은 `src-tauri/tauri.conf.json`의 version)에서 가져오며 앞의 `v`를 뗀 `1.5.7` 같은 `주.부.패치` 문자열입니다. 그래서 PostHog의 semver 연산자를 그대로 쓸 수 있습니다. 예: 배포 조건 `app_version` `>= (semver)` `1.5.7`. 주의: 데스크톱 앱은 `person_profiles: 'identified_only'`라 익명 사용자에게는 인물 프로필이 없습니다. 이 속성은 플래그 평가 때만 쓰이고 인물 프로필에는 기록되지 않습니다. 따라서 플래그 배포 조건에서 인물 속성 `app_version`으로 직접 걸러야 하며, cohort로 만들면 안 됩니다. cohort는 익명 사용자와 맞지 않습니다.

원격 값은 이미 불러온 `getFlagVariants()`만 읽습니다. 헬퍼 함수는 스스로 요청을 보내지 않습니다.

## 이번 플래그 목록

| 플래그 | 기본값 | 켜면 |
|---|---|---|
| `autoclip_safe_mode` | `false` | 나머지 새 기능 꺼짐 |
| `remember_platforms` | `false` | 마지막으로 고른 플랫폼 기억 |
| `one_click_paste_start` | `button` | `autostart`면 붙여넣자마자 시작 |
| `link_import_without_whisper` | `false` | 링크 가져오기가 로컬 전사를 기다리지 않음 |
| `notify_on_done` | `false` | 완료 알림 |
| `publish_pack_v2` | `separate` | `combined`면 복사와 저장을 함께 |
| `render_top_first` | `limit10` | `top3`면 상위 3개만 자동 제작 |
| `clip_reasons` | `false` | 카드에 클립 선정 이유 표시 |
| `hide_legacy_entrypoints` | `false` | 옛 흐름 진입점 숨김 |
| `import_drop_zone` | `false` | 홈 화면 가운데 드래그 앤 드롭 영역 |
| `track_overrides` | `false` | 자동 결정을 사용자가 바꾼 기록 |
| `qa_gate_blocking` | `shadow` | `off`는 실행 안 함, `shadow`와 `block`은 둘 다 기록만. 1.5.7은 완성 영상을 막지 않음 |
| `pkg_templates_v1` | `true`(1.5.7부터) | 편집 스타일(매거진, 스트리트 퀵컷, 클래식) |
| `pkg_template_picker_visual` | `true`(1.5.7부터) | 가져오기 화면에서 카드 세 장으로 편집 스타일 미리보기(표지와 미리보기 영상은 설치 파일에 포함되어 오프라인에서도 동작, 미리보기를 못 불러오면 정적 표지 표시). 끄면 텍스트 선택기 |
| `mcp_v2_tools` | `true`(1.5.7부터) | MCP가 `cancel_job`과 `list_styles`를 노출. 끄면 도구 목록에 이 둘이 없음 |

`import_drop_zone`과 `track_overrides`는 제품 기획안의 플래그 표에 없습니다. 기획안에는 Q9에 플래그가 필요 없다고 적혀 있지만, 이번 작업은 모든 항목에 기본 꺼짐 플래그를 요구했으므로 수정 기록도 일단 꺼 둡니다. 드래그 앤 드롭 영역은 가져오기 화면 개편이라 따로 플래그를 두어 「붙여넣자마자 시작」과 묶이지 않게 했습니다.

`qa_gate_blocking`은 기획안 10.2절에 따라 먼저 전체 shadow로 둡니다. 빌드 기본값은 꺼짐이 아니라 `shadow`입니다. `block`도 받아들이지만 이번 버전에서는 `shadow`와 똑같이 보고서만 씁니다. `autoclip_safe_mode`를 켜면 이 항목은 무조건 `off`가 되며, 로컬 재정의와 `AUTOCLIP_FLAGS`보다도 우선합니다. 환경 변수에 `qa_gate_blocking=shadow`나 `block`을 적어도 `off`입니다. 프런트엔드의 다른 플래그는 여전히 로컬 재정의가 우선이며, 이 항목만 안전 모드가 로컬 재정의보다 우선합니다.

1.5.7부터 `pkg_templates_v1`, `pkg_template_picker_visual`, `mcp_v2_tools`는 기본 켜짐(`true`)이라 편집 스타일, 가져오기 화면 스타일 카드, MCP 새 도구를 모든 사용자가 쓸 수 있습니다. `pkg_template_picker_visual`을 끄면 가져오기 화면은 텍스트 선택기를 쓰며, 스타일 선택은 그대로 됩니다. 세 플래그 모두 남겨 둡니다. PostHog 원격 값이 `false`(7일 캐시 포함)이거나, 로컬 재정의가 꺼짐이거나, `AUTOCLIP_FLAGS=pkg_templates_v1=off,mcp_v2_tools=off`면 다시 끌 수 있습니다. 그러므로 PostHog에서 이 플래그들을 내부 사용자만 대상으로 지정하면 안 됩니다. 그러면 통계를 켠 다른 사용자가 `false`를 받습니다(W157-F6). 대신 `app_version`이 1.5.7 이상이면 켜는 배포 조건을 하나 추가해야 합니다. 통계가 꺼져 있거나, 원격 플래그를 못 받았거나, 캐시가 만료되면 빌드 기본값, 즉 켜짐을 씁니다. `autoclip_safe_mode`를 켜면 이들은 빌드 기본값이 아니라 무조건 꺼짐으로 돌아갑니다(`SAFE_OFF` 표, 프런트엔드와 백엔드에 하나씩). 단, `AUTOCLIP_FLAGS`에 해당 항목의 `=on`을 명시하면 예외입니다. 로컬 재정의는 여전히 안전 모드보다 우선하며, 통계가 꺼져 있으면 이 플래그들을 PostHog에 요청하지 않습니다. `mcp_v2_tools`는 MCP 도구 목록에만 영향을 주고 데스크톱 가져오기 화면은 바꾸지 않습니다. 이벤트 계약은 [MCP / CLI 도구 호출](MCP_TOOLS.md)을 보세요.

추천, 레이더, 구독 채널, 휴대폰 넘겨받기 플래그는 아직 구현이 없어 기본값 표에 넣지 않았습니다.

## 백엔드

가져오기 요청에 `features` JSON을 담을 수 있습니다. 백엔드는 알려진 키만 남기고 잘못된 값은 버리며, 결과를 `generation.features`에 기록합니다. CLI, MCP, Docker에는 PostHog SDK가 없으므로 환경 변수 `AUTOCLIP_FLAGS`(같은 `name=value` 목록)를 읽고, 이 값이 요청의 같은 이름 키를 덮어씁니다. `autoclip_safe_mode`를 켜면 나머지 키는 안전한 꺼짐 값으로 돌아갑니다(대부분 기본값과 같고, 기본 켜짐인 스타일 플래그는 `false`). 단, `AUTOCLIP_FLAGS`에 그 항목을 명시하면 예외입니다. 두 가지 예외는 따로 봐야 합니다. `qa_gate_blocking`은 안전 모드에서 `AUTOCLIP_FLAGS`에 이름이 있어도 무조건 `off`로 기록됩니다. `pkg_templates_v1`과 `mcp_v2_tools`는 기본 켜짐이지만 안전 모드에서는 (기본값이 아니라) `false`로 돌아가며, `AUTOCLIP_FLAGS`에 `pkg_templates_v1=on`을 적은 경우만 예외입니다.

완성 영상 카드(Q5–Q7)의 동작과 이벤트는 [UX_RESULTS.md](UX_RESULTS.md)를 보세요. 완료 알림과 수정 기록(Q4, Q9)은 [UX_NOTIFY.md](UX_NOTIFY.md)를 보세요.

## 아직 안 한 것

- PostHog 프로젝트에 이 플래그들을 만들지 않았고, validation 환경에서 실제 요청도 캡처하지 않았습니다. 전체 배포 전까지 기본값은 꺼짐으로 유지하므로, 원격 플래그를 만들지 않아도 현재 사용자에게 영향이 없습니다.
- B1–B6 플래그를 제품에 연결하지 않았습니다.
