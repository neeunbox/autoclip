---
name: autoclip
description: >-
  AutoClip으로 YouTube / 빌리빌리(B站) 링크 하나나 로컬 긴 영상(강연, 인터뷰, 팟캐스트, 강의)을 플랫폼별 완성 영상, 썸네일, 게시 문구, ZIP 게시 패키지로 만듭니다.
  사용자가 "영상 뽑기", "썸네일 만들기", "게시 문구 쓰기", "게시 패키지 묶기", "이 링크로 짧은 영상 만들기"를 원할 때 씁니다.
  원본 하이라이트 클립, 모음집만 필요하거나 기존 클립을 Upload-Post로 올릴 때는 이 설명을 쓰지 말고 references/legacy.md를 읽습니다.
---

# AutoClip: 링크나 긴 영상에서 게시 패키지까지

AutoClip은 로컬에서 소재 하나를 게시 가능한 완성 영상으로 만듭니다. 결과물은 데스크톱 앱과 같은 데이터 폴더를 쓰므로 데스크톱 첫 화면에서 같은 프로젝트를 볼 수 있습니다.

먼저 `get_version`(또는 `autoclip --version`)을 호출해 현재 설치된 버전을 읽습니다. 버전 번호는 설치 패키지에서 오므로 문서 속 숫자와 대조하지 않습니다. 이 컴퓨터에서 처음 실행하거나 오류가 나면 먼저 `check_environment`를 호출해 로컬 `ffmpeg`, `ffprobe`와 모델 설정이 준비됐는지 확인합니다(주의: Skill을 설치한 것은 Agent에게 사용법을 알려 준 것일 뿐, 로컬에 실행 의존성이 설치됐다는 뜻이 아닙니다).

## 언제 쓰나

사용자가 아래 입력 중 하나를 주고, 소재 목록이 아니라 완성 영상을 원할 때:

- HTTPS YouTube 또는 빌리빌리 링크
- 로컬 긴 영상의 절대 경로(강연, 인터뷰, 팟캐스트 녹화, 강의)

결과물은 네 가지이며, 하나라도 빠지면 무엇이 없는지 알려 줍니다:

1. 플랫폼별로 편집한 완성 영상
2. 썸네일
3. 게시 문구
4. ZIP 게시 패키지

## 언제 쓰지 않나

- 점수가 붙은 원본 클립과 모음집만 필요할 때: [references/legacy.md](references/legacy.md)를 읽습니다.
- 이미 잘라 둔 기존 클립을 TikTok / YouTube 등에 올릴 때(Upload-Post): 같은 참고 문서를 읽고, 아래 영상 제작 흐름을 타지 않습니다.
- 사용자가 AutoClip 설치 방법만 묻거나 아직 영상이 없을 때: 먼저 설치 방법을 설명하고, 작업을 헛돌리지 않습니다.

## 먼저 호출 방식 고르기

1. **AutoClip MCP 도구가 있음** → 도구를 쓰고, 명령을 직접 조합하지 않습니다.
2. **MCP는 없지만 shell 실행 가능** → `autoclip produce <source> --json`.
3. **둘 다 없음** → 한 줄 설치: `uvx autoclip-mcp`, skill은 `npx skills add zhouxiaoka/autoclip`. 대안은 저장소 루트에서 `python -m pip install -r requirements.txt` 후 `python -m pip install --no-deps .` 실행. 자세한 내용은 `docs/CLI_AND_MCP.md`.

모델 키는 데스크톱 앱 설정이나 환경 변수 `AUTOCLIP_API_KEY`에 둡니다. key를 도구 인자나 대화에 적지 않습니다.

## 예시 1: 링크로 게시 패키지 만들기

1. `get_version`(또는 `autoclip --version`)을 호출하고 반환된 버전을 기록합니다. 문서에 고정된 버전 번호와 대조하지 않습니다.
2. `start_quick_output`의 `source`에 사용자가 준 HTTPS 링크(YouTube 또는 빌리빌리)를 넣습니다. 로컬 파일이면 먼저 절대 경로로 바꿉니다. `platforms`는 사용자가 지정한 플랫폼을 쓰고, 지정이 없으면 `douyin`을 씁니다. 자막이 이미 있으면 `srt_path`를 넘깁니다.
3. 바로 `project_id`를 받습니다. 반환값의 `poll_after_sec` 간격으로 `get_quick_output_status`를 호출하고, 이 필드가 없으면 10초마다 조회합니다.
4. 매번 `progress`, `stage`, `eta`를 한 문장으로 사용자에게 알립니다. 최종 상태는 `completed`, `partial`, `failed`, `interrupted`, `cancelled`입니다. `unknown`은 해당 작업이 없다는 뜻이니 완료라고 말하지 않습니다.
5. 최종 상태가 되면 `export_kits=true`를 붙여 한 번 더 조회합니다. 각 완성 영상의 영상, 썸네일, 문구, ZIP 경로를 사용자에게 넘깁니다.
6. `partial`: 이미 끝난 버전을 넘기고 실패한 플랫폼을 알려 주며, 전체를 다시 제출하지 않습니다. `interrupted`: 프로세스는 이미 없지만 끝난 완성 영상은 받을 수 있고, 끝나지 않은 것은 다시 만들지 사용자가 정합니다.

MCP가 없을 때:

```bash
autoclip produce "https://www.youtube.com/watch?v=VIDEO" --platform douyin --platform youtube_shorts --json
autoclip outputs PROJECT_ID --export-kits
```

`youtube_long`은 180초 이상인 완전한 구간만 만듭니다. 짧은 소재는 Shorts나 빌리빌리를 씁니다.

## 예시 2: 편집 스타일 고르기

기본 스타일은 다섯 가지입니다: `editorial`(매거진), `street`(스트리트 빠른 컷), `news`(뉴스), `cinema`(영화), `classic`(클래식). 이 밖에 AutoClip은 클라우드 핫 업데이트 목록의 **29개 이상 모션 템플릿**도 지원합니다(`solo_magenta`, `cinema_letterbox`, `red_list_hook`, `impact_red`, `editorial_serif`, `garden_vlog`, `stats_kpi`, `editorial_pairing`, `sticker_steps`, `red_white_kinetic`, `dynamic_word_shout`, `yellow_sans_hook`, `verdict_meter`, `split_headline_pop`, `magazine_issue` 등 순수 코드 템플릿과, 로컬 3층 ONNX 심도 템플릿 5개 `depth_billboard`, `depth_zen`, `depth_chapter_num`, `depth_neon_glow`, `depth_card_peek`). 세로 레이아웃 `portrait_style`(`auto` / `interview` / `podcast`)은 세로 배치만 바꾸고 편집 스타일을 대신하지 않습니다. `template` / `--template`은 `mcp_v2_tools`가 켜져 있을 때만 받습니다. 지원하지 않거나 설치되지 않은 id는 `invalid_input`을 반환합니다.

1. 도구 목록에 `list_styles`가 있으면 먼저 호출해 로컬에 설치됐거나 쓸 수 있는 모든 스타일 id와 이름을 받아 사용자가 고르게 합니다. list_styles가 없으면 template를 넘기지 않습니다.
2. 사용자가 고르면 MCP는 `start_quick_output`에 `template`을 넘깁니다. 명령줄은 `--template`을 씁니다. 스위치가 꺼져 있으면 넘기지 않으며, 넘기지 않으면 클래식으로 만듭니다. 주의: 데스크톱 가져오기 화면 기본값은 매거진이지만 CLI / MCP는 넘기지 않으면 클래식이 기본입니다. 데스크톱과 같은 결과를 원하면 `editorial`이나 설치된 목록 템플릿 id(예: `solo_magenta`, `depth_billboard`)를 명시해서 넘깁니다.
3. 반환 결과의 스타일을 기준으로 삼습니다. `template`은 실제로 쓴 스타일이고 `requested_template`은 요청값입니다. `pkg_templates_v1`이 꺼져 있으면 매거진이나 스트리트 빠른 컷을 요청해도 실제 스타일은 `classic`입니다.
4. 사용자가 참고할 인기 영상을 주고 "완전히 새 AutoClip 템플릿으로 복제"하길 원하면 `skills/template-cloner/SKILL.md`로 프레임 추출 분석, 검증, 로컬 핫 설치까지 한 뒤 여기로 돌아와 영상을 만듭니다.
5. 나머지 단계는 예시 1과 같습니다: 최종 상태까지 조회한 뒤 `export_kits=true`.

```bash
autoclip produce talk.mp4 --template solo_magenta --platform youtube_shorts --json
```

```json
{"source":"/absolute/path/talk.mp4","platforms":["douyin"],"template":"editorial"}
```

`list_styles`에 없는 id를 지어내지 말고, 선언되지 않은 스타일 인자도 추가하지 않습니다.

## 예시 3: 일괄 처리

링크나 로컬 파일이 여러 개면 한 번에 하나만 제출합니다. 작업을 병렬로 여러 개 열지 않습니다.

1. 사용자와 플랫폼과 스타일을 확인합니다(스타일은 생략 가능, 생략하면 `template`을 넘기지 않음).
2. 첫 항목으로 `start_quick_output`을 호출하고 `project_id`를 기록합니다.
3. `poll_after_sec`(없으면 10초) 간격으로 최종 상태까지 조회하고 게시 패키지를 내보냅니다.
4. 그다음 항목을 제출합니다. 모두 끝나면 표를 만듭니다: 소스, `project_id`, 상태, 게시 패키지 경로. 실패한 항목은 따로 적고, 채우려고 이미 성공한 항목을 다시 돌리지 않습니다.

"source 여러 개를 한 번에 넘기는" 인자는 없습니다. `sources` 배열을 지어내지 않습니다.

## 예시 4: API Key 없는 모드(현재 Claude Code / Codex / Cursor 구독 한도 재사용)

사용자가 `AUTOCLIP_API_KEY`를 설정하지 않았고(데스크톱에도 모델 설정 없음) Claude Code / Codex CLI / Cursor / DeepSeek Harness처럼 자체 구독 한도가 있는 Agent 안에서 쓸 때는, 모델 호출 없는 두 단계 흐름을 씁니다:

1. `prepare_media(source=...)`(또는 명령줄 `autoclip ingest <source>`) 호출 — LLM 호출 없이 로컬에서 다운로드와 받아쓰기를 끝내고 `project_id`, `srt_path`, `transcript_preview`를 반환합니다.
2. 당신(현재 호스트 Agent)이 자막을 직접 읽고 각 클립의 `start`, `end`, `title`, `hook`, `cover_title`, `caption`, `tags`를 계획합니다.
3. `render_from_plan(project_id=..., clips=[...], platforms=[...], template=...)`(또는 `autoclip render <project_id> --plan plan.json`) 호출 — LLM 호출 없이 AutoClip의 로컬 템플릿/3D 심도 엔진, 자막 입히기, 로컬 썸네일 배치로 완성 영상과 ZIP 게시 패키지를 바로 출력합니다.

## 예시 5: OBS 게임 녹화 하이라이트 클립(한 문장으로 바로 쓰기)

사용자가 "어젯밤 3시간 OBS 녹화를 훑어서 전멸과 비명 장면을 모두 찾고, 감정 강조 자막을 넣어 세로 Shorts 5개로 내보내 줘"라고 하면:

1. `list_recordings(since_hours=24, limit=10)`(또는 사용자가 지정한 `directory` 전달)을 호출해 로컬 OBS 녹화 폴더를 읽기 전용으로 훑고, 최신 녹화의 절대 경로를 찾습니다.
2. `list_styles`를 호출해 쓸 수 있는 스타일을 확인하고, 대비가 강한 감정 자막 스타일(예: `street`, `streamer_pip`, `streamer_split`)을 우선 고릅니다.
3. `start_quick_output`을 호출하며 다음을 넘깁니다:
   - `source`: 녹화 절대 경로
   - `platforms`: `["youtube_shorts"]`(또는 사용자가 지정한 플랫폼)
   - `goal`: `"highlight"`(게임/시각 하이라이트 엔진 사용)
   - `replay_source`: `"obs"`
   - `max_clips`: `5`(내보낼 개수 강제 제한, 1–20 지원)
   - `portrait_layout`: `"crop"`(전체 화면 얼굴/주체 추적) 또는 `"blur"`(배경 흐림)
   - `template`: 고른 감정 자막 템플릿
   - `instruction`: 사용자의 구체적인 하이라이트 선호(예: "전멸과 비명 장면을 모두 찾고 감정 키워드를 강조")
   - 선택: 3시간 넘는 자막 없는 초장시간 녹화는 `start_sec`와 `end_sec`를 넘겨 목표 시간 구간을 먼저 자를 수 있습니다.
4. `poll_after_sec` 간격으로 `get_quick_output_status`를 조회하고, 최종 상태가 되면 `export_kits=true`를 붙여 모든 완성 영상, 썸네일, 문구, ZIP 경로를 넘깁니다.

복사해서 바로 쓰는 한 문장 Prompt 레시피와 내장 MCP Prompt(`/clip_obs_gaming_highlights`, `/clip_podcast_to_shorts`, `/clip_zero_api_key`, `/clone_viral_style`, `/batch_repurpose_folder`)는 [references/recipes.md](references/recipes.md)를 봅니다.

## 플랫폼

`douyin`, `xiaohongshu`, `bilibili`, `tiktok`, `instagram_reels`, `youtube_shorts`, `youtube_long`. `reels`와 `shorts`는 별칭입니다.

중국어 플랫폼은 중국어, 영어 플랫폼은 영어를 씁니다. 가로 영상은 16:9를 유지합니다.

## 문제가 생기면 먼저 여기

| 문제 | 볼 곳 |
|---|---|
| 링크나 로컬 영상 → 완성 영상, 썸네일, 문구, 게시 패키지 | 이 문서 예시 1 |
| 매거진 / 스트리트 빠른 컷 / 클래식 고르기 | 이 문서 예시 2 |
| 링크 여러 개 줄 세우기 | 이 문서 예시 3 |
| 원본 클립, 모음집, 점수, Upload-Post | [references/legacy.md](references/legacy.md) |
| 설치, 명령, 데이터 폴더 | `docs/CLI_AND_MCP.md` |

사용자에게 결과를 줄 때는 플랫폼, 상태, 영상 경로, 썸네일 경로, 문구 제목, ZIP 경로를 나열합니다. 경로는 전체를 주되, 키나 환경 변수 값은 출력하지 않습니다.
