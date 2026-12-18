# 예전 클립, 모음, Upload-Post

지금 제품은 기본적으로 `skills/autoclip/SKILL.md`를 따릅니다: 링크나 로컬 긴 영상 → 완성 영상, 표지, 문구, 게시 패키지.

사용자가 원본 하이라이트 클립이나 모음을 분명히 원하거나, 이미 잘라 둔 클립을 Upload-Post로 내보내려 할 때만 여기의 인터페이스를 씁니다. 이 도구들은 MCP에서 deprecated로 표시되어 있습니다.

## 호출 방법

1. MCP가 있으면 → 도구를 쓰고, 명령을 직접 조합하지 않습니다.
2. MCP가 없으면 → `autoclip run <video> --json`(또는 `python -m backend.cli run ...`).
3. 둘 다 없으면 → `docs/CLI_AND_MCP.md`에 따라 설치합니다.

버전은 여전히 `get_version`이나 `autoclip --version`으로 읽으며, 고정된 버전 번호와 비교하지 않습니다.

## 도구

| 도구 | 언제 쓰나 |
|---|---|
| `check_environment` | 처음 쓸 때나 영상 생성이 실패했을 때 먼저 점검: ffmpeg / Whisper / 모델 연결 |
| `clip_video` | 영상이 길지 않고, 클라이언트가 한 번의 긴 호출을 허용할 때. 결과를 동기로 돌려주고 진행률을 보냄 |
| `start_clip_job` + `get_job_status` | 긴 영상이거나 도구 호출 한 번에 시간 제한이 있을 때. `poll_after_sec`에 맞춰 조회하고, 그 필드가 없으면 10–20초마다 한 번 |
| `get_project` / `list_projects` | 예전 프로젝트 다시 보기 |
| `list_providers` | 사용자가 어떤 모델을 쓸 수 있는지, 오프라인이 되는지 물을 때 |
| `export_clip` | 기존 클립을 9:16으로 렌더링하고 자막을 새기고 제목 카드를 붙임 |
| `publish_clip` + `get_publish_status` | Upload-Post로 TikTok / Instagram / YouTube Shorts / X / LinkedIn에 게시. 먼저 `list_publish_profiles` |

`get_job_status`는 작업을 찾지 못하면 `unknown`을, 프로세스가 중단되면 `interrupted`를 돌려줍니다. 찾지 못한 작업을 `completed`라고 말하지 마세요.

`clip_video`와 `start_clip_job`의 매개변수:

- `video_path`: 절대 경로. 상대 경로는 먼저 풀어 둡니다.
- `srt_path`: 이미 있는 자막은 반드시 넘겨 Whisper를 건너뜁니다.
- `category`: `default` / `knowledge` / `business` / `opinion` / `experience` / `speech` / `content_review` / `entertainment`. 확실하지 않으면 `default`.
- `min_score`: 0–1, 기본값 0.7. 클립이 0개면 0.5로 다시 시도합니다.
- `provider`: 넘기지 않으면 데스크톱 앱의 모델을 씁니다. 무료나 오프라인은 `ollama`(기본 `qwen2.5:7b`)나 `lmstudio`(`model`도 함께 넘김)를 씁니다.
- `model` / `base_url`: 사용자가 분명히 지정했을 때만 넘깁니다.
- `api_key`는 넘기지 마세요. 키는 환경 변수 `AUTOCLIP_API_KEY`에서 읽거나, 사용자가 데스크톱 설정에 입력하게 합니다.

## 해외 플랫폼에 게시(Upload-Post)

1. 먼저 `list_publish_profiles`. `configured=false`이면 사용자에게 https://app.upload-post.com/api-keys 에서 key를 받게 한 뒤 `autoclip publish --api-key <key> --user <profile> --save`를 실행하거나, `UPLOAD_POST_API_KEY` / `UPLOAD_POST_USER`를 설정합니다. profile이 플랫폼에 연결되어 있지 않으면 사용자에게 https://app.upload-post.com/manage-users 에서 연결하게 합니다.
2. `publish_clip(project_id, clip_id, platforms=["tiktok","youtube"], user=…)`. `preset`을 넘기지 않으면 자동으로 9:16(`shorts`, 60초 이하)으로 렌더링합니다. 비공개 시험 게시: `extra={"privacy_level": "SELF_ONLY"}`(TikTok), `extra={"privacyStatus": "unlisted"}`(YouTube).
3. `request_id`를 받으면 `get_publish_status`로 10초마다 한 번 조회합니다. `final=true`이면 플랫폼별 `url` 또는 `error`를 보고합니다. `skipped=true`는 그 profile이 해당 플랫폼에 연결되지 않았다는 뜻이며, 실패가 아닙니다.
4. 기본적으로 사용자가 지목한 클립 하나만 게시하고, 프로젝트 전체를 한꺼번에 내보내지 마세요.

## CLI

```bash
autoclip run talk.mp4 --json
autoclip run talk.mp4 --srt talk.srt --min-score 0.5 --json
autoclip run talk.mp4 --provider ollama --json
autoclip doctor --json
autoclip list --json
autoclip show <project_id> --json
autoclip publish <project_id> --clip 2 --platform tiktok --platform youtube --wait --json
autoclip publish --list-profiles
autoclip publish --status <request_id>
```

`--json`일 때 stdout에는 JSON 객체 하나만 나오고 진행률은 stderr로 갑니다. `--json`이 없으면 stdout에는 `project_id`만 출력합니다. 종료 코드: 0 성공, 1 파이프라인 실패, 2 매개변수나 환경 오류.

모델 key는 `AUTOCLIP_API_KEY`나 데스크톱 설정을 쓰고, 명령줄에 써서 대화에 다시 붙여 넣지 마세요.

## 결과 읽는 법

`clips[]`는 점수 내림차순입니다: `title`, `start_time`, `end_time`, `score_100`, `reason`, `file`. `collections[]`에는 `title`, `summary`, `clip_ids`, `file`이 있습니다.

사용자에게 보여 줄 때는 점수, 시간 구간, 제목, 한 줄 이유를 나열합니다. 모음은 따로 한 단락으로 씁니다. 데스크톱 앱 첫 화면에서도 이 프로젝트를 볼 수 있다고 한마디 덧붙입니다.

## 자주 묻는 질문

- 자막이 없어 처음에 아주 느림: Whisper가 모델을 내려받아야 합니다. `check_environment`에서 `whisper.ok=false`이면 사용자에게 데스크톱「설정 → 기본 모델 → 음성→자막」(「设置 → 默认模型 → 语音转字幕」)에서 설치하게 하거나 `srt_path`를 넘깁니다.
- 모델에 연결되지 않음: `check_environment`의 `llm.error`를 봅니다. `ollama`에 닿지 않으면 `ollama serve`와 `ollama pull qwen2.5:7b`를 안내합니다. 클라우드 key가 없으면 사용자에게 데스크톱 설정에 입력하게 하거나 `AUTOCLIP_API_KEY`를 설정합니다.
- 클립이 0개: `min_score`를 0.5로 낮춥니다. 그래도 0개면 내용이 하이라이트로 자르기에 맞지 않는다는 뜻입니다.
- 로컬 주소가 시스템 프록시에 막혀 502: AutoClip은 localhost와 내부망에 대해 프록시를 우회합니다.
- 클립 작업은 한 번에 하나만 실행합니다. `start_clip_job`을 연속으로 부르면 대기열에 들어갑니다.
