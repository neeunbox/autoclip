# MCP / CLI 도구 호출

`mcp_tool_called`는 도구 호출이 끝날 때마다 하나씩 보냅니다. 작업이 최종 상태가 되면 `mcp_job_finished`를 하나 더 보냅니다. 같은 최종 상태(같은 작업 id, 성공 여부, 오류 코드)는 한 번만 보냅니다. 보내기에 성공한 뒤에만 해시를 앱 폴더의 `mcp-events-seen.json`에 쓰며, 내용에 작업 id는 없습니다. 보내기에 실패하면 기록하지 않으므로 다음에 다시 보낼 수 있습니다. 프로세스를 다시 시작해도 이미 보낸 같은 최종 상태를 다시 보내지 않습니다. 보내기는 백그라운드 큐에 넣으므로 호출하는 쪽은 네트워크 응답을 기다리지 않습니다. 프로세스가 끝날 때 큐를 보내려고 최대 2초 더 기다립니다.

PostHog 프로젝트 key가 없거나, 데이터 폴더 `privacy.json`의 `analytics`가 false이면 둘 다 보내지 않습니다. `distinct_id`는 이 컴퓨터에 이미 저장된 익명 ID(`analytics.json`, 없을 때만 한 번 만듦)를 씁니다. 완성본 품질 검사와 같은 스위치입니다.

## 속성

아래 항목만 보냅니다. 경로, 파일 이름, 키, 인자 원문, 오류 문장은 보내지 않습니다.

| 속성 | 값 |
|---|---|
| `tool` | 알려진 도구 이름, 모르는 것은 `other`로 기록 |
| `client` | 클라이언트 이름, 짧은 token만 남김. 경로와 빈 값은 `unknown`. CLI는 `cli` |
| `version` | 현재 설치된 패키지 버전 |
| `duration_ms` | `mcp_tool_called`는 이번 호출의 밀리초. `mcp_job_finished`는 작업 시작부터 끝까지의 밀리초. 최대 3600000 |
| `ok` | 성공 여부 |
| `error_code` | `none` / `unknown` / `interrupted` / `failed` / `cancelled` / `invalid_input` / `disabled` / `timeout` / `source_unreadable` / `source_too_short` / `source_no_audio`(소재 원인, 사용자 쪽) |
| `$feature/mcp_v2_tools` | 이번 프로세스가 읽은 스위치, 기본 false |

`completed`와 `partial`은 `ok=true`, `error_code=none`으로 기록합니다. 작업을 찾지 못하면 `unknown`이며, `mcp_job_finished`는 보내지 않습니다.

## 스위치

`mcp_v2_tools`는 기본으로 꺼져 있습니다. `cancel_job`과 `list_styles`는 이 스위치가 켜졌을 때만 등록합니다. `autoclip_safe_mode`를 켜면 `AUTOCLIP_FLAGS=mcp_v2_tools=on`이 아닌 한 다시 꺼집니다. 이 스위치는 데스크톱 가져오기 화면을 바꾸지 않습니다.

PostHog 프로젝트에는 아직 이 스위치를 만들지 않았고, 두 이벤트의 대시보드도 만들지 않았습니다.
