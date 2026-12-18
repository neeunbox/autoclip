# 가져오기 흐름 스위치

Q1, Q2, Q3, Q8과 홈 화면 끌어다 놓기 영역. 기본값은 모두 꺼짐입니다. 통계가 꺼져 있으면 이 이벤트들을 보내지 않습니다.

## 스위치

| 스위치 | 기본값 | 동작 |
|---|---|---|
| `remember_platforms` | 끔 | 지난번 플랫폼을 기억합니다. 처음에는 화면 언어를 따릅니다: 중국어는 샤오훙수(小红书)와 더우인(抖音), 다른 언어는 TikTok. 선택기를 한 줄로 줄입니다. |
| `one_click_paste_start` | `button` | `autostart`일 때 HTTPS 빌리빌리(B 站) / YouTube 링크를 붙여 넣거나 끌어다 놓거나, 영상 파일을 끌어다 놓으면 3초 뒤 시작합니다. 그동안 취소할 수 있습니다. |
| `link_import_without_whisper` | 끔 | 로컬 받아쓰기가 설치되지 않았다는 이유로 링크 가져오기를 막지 않습니다. 파일 가져오기는 여전히 받아쓰기나 SRT가 필요합니다. 켜면, 이 PC에 Whisper가 아직 없을 때 백그라운드에서 설치를 시작하고 이번 가져오기는 막지 않습니다. |
| `import_drop_zone` | 끔 | 홈 화면을 가운데 끌어다 놓기 영역으로 바꾸고, 링크와 파일을 한곳에 둡니다. |
| `hide_legacy_entrypoints` | 끔 | 스마트 프로젝트에서 「제작 방식 조정」, 새 모음집 만들기, 내보내기 확인을 숨깁니다. 고급 선호는 설정으로 옮깁니다. 클래식 프로젝트의 「처리 시작」은 남겨 둡니다. |

`platform_source=accounts`는 열거값에 남겨 둡니다. 가져오기 화면에는 아직 믿을 만한 「연결된 게시 계정」 목록이 없어서, 이번에는 이것으로 플랫폼을 추정하지 않습니다.

링크에 플랫폼 자막이 정말 있는지는 제출 전에 프런트엔드가 알 수 없습니다. 스위치를 켜면 링크를 통과시키고, 이벤트의 `transcription_route=platform_subs`는 「이번에는 로컬 받아쓰기로 막지 않고, 백엔드가 먼저 플랫폼 자막을 찾게 넘겼다」는 뜻입니다.

## 이벤트

해당 스위치가 실제로 배정된 뒤(원격, 캐시, 개발 덮어쓰기, 로컬 덮어쓰기)에만 보냅니다.

| 이벤트 | 속성 |
|---|---|
| `studio_one_click_started` | `trigger`, `platform_count`, `platform_source`, `has_subtitle`, `transcription_route`, `flow_id` |
| `studio_one_click_undone` | `trigger` |
| `studio_auto_choice_overridden` | `field=platform`, `stage=pre_import` |
| `studio_legacy_entry_used` | `legacy_action` |

링크, 파일 이름, 제목, 선호 설정의 자유 입력 텍스트는 올리지 않습니다.
