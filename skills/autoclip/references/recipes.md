# AutoClip 한 문장 Prompt 레시피 모음(Claude Code / Cursor / Codex / Antigravity)

`uvx autoclip-mcp`와 `npx skills add zhouxiaoka/autoclip`을 설치한 뒤, 아무 Agent 대화창에나 아래 한 문장을 복사해 넣으면 전체 흐름을 바로 돌릴 수 있습니다(또는 `/`를 입력해 내장 MCP Prompt를 부릅니다).

---

## 레시피 1: 어젯밤 3시간 OBS 게임 녹화 → 전멸/비명 하이라이트 → 세로 Shorts 5개
- **내장 MCP Prompt**: `/clip_obs_gaming_highlights`
- **Agent에게 바로 말하기**:
  > 「어젯밤 3시간짜리 OBS 녹화를 훑어서 전멸하고 비명 지르는 구간을 모두 찾고, 감정 강조 자막을 넣어 세로 Shorts 5개로 내보내 줘.」
- **Agent가 자동으로 실행하는 도구 순서**:
  1. `check_environment()` → 이 컴퓨터의 `ffmpeg`와 모델 환경 확인
  2. `list_recordings(since_hours=24, limit=10)` → OBS 녹화 폴더를 자동으로 훑어 최신 파일 찾기
  3. `list_styles()` → 대비가 강한 감정 자막 템플릿 고르기(예: `street`, `streamer_pip`, `streamer_split`)
  4. `start_quick_output(source=..., platforms=["youtube_shorts"], goal="highlight", replay_source="obs", max_clips=5, portrait_layout="crop", template="street", instruction="전멸하고 비명 지르는 구간을 모두 찾고 감정 키워드를 강조")`
  5. `get_quick_output_status`를 반복 확인 → 끝나면 `export_kits=true`로 완성 영상 5개, 표지, 문구, ZIP 게시 패키지 전달

> **3시간짜리 긴 녹화 팁**: 마지막 1시간만 먼저 시험해 결과를 보고 싶으면 말에 「2시간째부터 3시간째까지만 먼저 훑어 줘」를 더하면 됩니다. Agent가 `start_sec=7200, end_sec=10800`을 자동으로 넘깁니다.

---

## 레시피 2: 팟캐스트 / 인터뷰 링크 → 여러 플랫폼 세로 영상 + 표지 + 게시 패키지
- **내장 MCP Prompt**: `/clip_podcast_to_shorts`
- **Agent에게 바로 말하기**:
  > 「이 YouTube 인터뷰 링크를 잡지 스타일(`editorial`)로 더우인(抖音)과 YouTube Shorts 세로 완성 영상 5개로 잘라 줘. 화면 가득 얼굴 추적하고 표지와 게시 패키지도 붙여 줘: https://www.youtube.com/watch?v=...」
- **도구 순서**: `list_styles` → `start_quick_output(source=..., platforms=["douyin", "youtube_shorts"], goal="content", template="editorial", max_clips=5, portrait_layout="crop")` → `get_quick_output_status(export_kits=true)`

---

## 레시피 3: API Key 없는 모드(Claude Code / Cursor / Codex 구독 사용량 재사용)
- **내장 MCP Prompt**: `/clip_zero_api_key`
- **Agent에게 바로 말하기**:
  > 「AutoClip API Key를 설정하지 않았어. Key 없는 모드로 `~/Movies/talk.mp4`를 로컬에서 받아쓰기하고, 네가 자막을 직접 읽어서 가장 눈길을 끄는 관점 4개를 골라 `street` 템플릿으로 세로 더우인 영상을 렌더링하고 패키지로 묶어 줘.」
- **도구 순서**: `prepare_media(source=...)`(LLM 호출 0회) → 호스트 Agent가 자막을 읽고 `clips` 계획 → `render_from_plan(project_id=..., clips=[...], platforms=["douyin"], template="street", export_kits=true)`

---

## 레시피 4: 참고할 인기 영상 → 같은 스타일 템플릿 복제 → 적용해서 영상 만들기
- **내장 MCP Prompt**: `/clone_viral_style`
- **Agent에게 바로 말하기**:
  > 「`~/Downloads/viral_ref.mp4`의 자막과 레이아웃을 따라 새 AutoClip 템플릿을 하나 복제하고, 그 템플릿으로 `~/Movies/interview.mp4`를 샤오훙수(小红书) 완성 영상 3개로 잘라 줘.」
- **도구 순서**: `skills/template-cloner/SKILL.md`를 불러 템플릿 생성·즉시 설치 → `list_styles()`로 확인 → `start_quick_output(template=새 템플릿 ID)`

---

## 레시피 5: 로컬 폴더를 한꺼번에 훑어 차례로 영상 만들기
- **내장 MCP Prompt**: `/batch_repurpose_folder`
- **Agent에게 바로 말하기**:
  > 「`~/Movies/podcasts/` 안의 영상을 모두 훑어서 하나씩 `editorial` 템플릿으로 더우인 게시 패키지를 만들고, 다 끝나면 요약표를 줘.」
- **도구 순서**: `list_recordings(directory="~/Movies/podcasts/")` → 엄격하게 하나씩 차례로 `start_quick_output` + `get_quick_output_status(export_kits=true)` → 경로 요약표 출력
