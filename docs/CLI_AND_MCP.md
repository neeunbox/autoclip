# AutoClip 명령줄, MCP와 로컬 모델

**简体中文** · [English](MCP.en.md) · [日本語](MCP.ja.md) · [한국어](MCP.ko.md) · [Español](MCP.es.md) · [Deutsch](MCP.de.md)

개발자를 위한 세 가지 사용법이며, 모두 데스크톱 앱과 같은 파이프라인, 같은 데이터 폴더를 그대로 씁니다.

| 형태 | 한 줄 요약 | 진입점 |
|---|---|---|
| CLI | `autoclip produce video.mp4 --platform douyin` 한 번에 영상 완성. `run`은 옛 클립 진입점으로 유지 | `backend/cli.py` |
| MCP server | opencode / Cursor / Claude Code / 모든 MCP 클라이언트가 AutoClip을 바로 호출 | `backend/mcp_server.py` |
| 로컬 모델 프리셋 | 설정 페이지 / CLI에서 Ollama, LM Studio를 바로 고르고 key를 넣지 않아도 됨 | `backend/core/local_presets.py` |

1.5 한 번에 영상 만들기는 데스크톱 Studio와 `backend/services/quick_output_runner.py`를 함께 씁니다. 옛 클립 진입점의 공유 로직은 `backend/services/local_runner.py`에 있습니다. FastAPI / Celery를 띄우지 않고 현재 프로세스에서 `SimplePipelineAdapter`를 돌리며,
결과물 폴더, metadata, SQLite 기록이 데스크톱과 같습니다——CLI로 만든 영상은 데스크톱 앱 홈을 열면 바로 보입니다.

---

## 1.5 한 번에 영상 만들기(추천)

CLI / MCP와 데스크톱은 같은 설치 패키지 안의 버전을 씁니다. 먼저 `autoclip --version`으로 확인하고, MCP는 `get_version`을 호출할 수 있습니다. 둘 다 설치된 패키지를 읽으므로 문서에 버전 번호를 고정해 적지 않습니다.
이번 검수와 동료 테스트 절차는 [1.5 검수와 테스트 패키지](RELEASE_1_5.md)를 봅니다.

```bash
# 데스크톱에 이미 저장한 AI 모델 설정을 씁니다. 로컬 파일과 HTTPS 빌리빌리 / YouTube 링크 모두 됩니다.
autoclip produce talk.mp4 --srt talk.srt --platform douyin --platform youtube_shorts --json
autoclip produce talk.mp4 --platform douyin --portrait-style podcast --json
autoclip outputs PROJECT_ID --export-kits
```

`produce`는 제작과 자동 표지 작업이 끝날 때까지 기다린 뒤, 버전별 `video_path`, `cover_path`, `post`, `kit_path`를 돌려줍니다.
`partial`은 일부 버전이 실패했다는 뜻이며 완료된 버전은 그대로 남습니다. `failed`의 종료 코드는 1, 입력이 잘못되면 2입니다.
`outputs`는 모델을 호출하지 않습니다. `--export-kits`는 디스크에 ZIP을 쓰며, 문구나 표지가 바뀌면 새 패키지를 만듭니다.
`--timeout`은 진행 대기만 멈추고 렌더링을 취소하지 않으며, CLI는 백그라운드 스레드가 안전하게 마무리될 때까지 기다립니다. 백그라운드 폴링이 필요하면 MCP를 우선 씁니다.

MCP는 `start_quick_output`(ID를 바로 반환)과 `get_quick_output_status`(폴링)를 씁니다.

```json
{"source":"/absolute/path/talk.mp4","srt_path":"/absolute/path/talk.srt","platforms":["douyin","youtube_shorts"],"portrait_style":"podcast"}
```

그다음 `get_quick_output_status`를 호출하며, 인자는 `{"project_id":"반환된 ID","export_kits":true}`입니다.
최종 상태는 `completed` / `partial` / `failed`입니다. MCP 핸드셰이크 버전과 `get_version`은 모두 현재 설치된 패키지 버전과 같습니다.
제작이 끝날 때까지 MCP 서비스를 켜 두세요. 제작 프로세스가 먼저 종료되면 조회 결과가 `interrupted`로 나오며, 이미 완성된 영상은 여전히 가져올 수 있습니다.

세로 레이아웃 인자는 `auto` / `interview` / `podcast`입니다. 기본값은 더우인(抖音)·샤오훙수(小红书)가 인터뷰형, TikTok·Reels·Shorts가 팟캐스트형입니다.
직접 고르면 세로 레이아웃만 바뀌고, 중국어 플랫폼은 여전히 중국어, 영어 플랫폼은 여전히 영어이며, 가로는 16:9를 유지합니다. 중국어 전체 화면 자막은 두 줄씩 나눠 보여 줍니다.
원본 전체 보존과 인물 프레이밍의 대체 규칙은 그대로 적용됩니다. 쓸 수 있는 인물 궤적이 없거나 원본 자막을 잘라낼 수 없으면 전체 화면을 유지합니다.

지원 플랫폼 ID: `douyin`, `xiaohongshu`, `bilibili`, `tiktok`, `instagram_reels`, `youtube_shorts`, `youtube_long`.
`reels`, `shorts`는 별칭입니다. `youtube_long`은 지금 최소 180초짜리 완전한 구간만 만들므로, 짧은 소재는 Shorts나 빌리빌리(B站)를 먼저 고르세요.

모델, AI 표지, 자동 엔딩은 데스크톱 설정을 함께 씁니다. 제작할 때는 진입점 하나만 실행하세요. 새 CLI / MCP demo는 별도 데이터 폴더를 권장하며,
`autoclip --data-dir /path/to/demo-data produce ...` 또는 MCP 환경 변수 `AUTOCLIP_DATA_DIR`로 지정합니다.
별도 폴더에는 자체 모델 설정이 필요하며, 다른 데이터 폴더의 키를 읽지 않습니다. 새 진입점은 옛 `run --provider`의 임시 덮어쓰기를 쓰지 않습니다.
옛 `run` / `clip_video` / `start_clip_job`은 원래의 클립과 모음집 기능을 계속 제공합니다. 이 MCP 도구들은 도구 목록에서 deprecated로 표시됩니다.

`produce`의 `--template`과 `start_quick_output`의 `template`은 `mcp_v2_tools`가 켜져 있을 때만 받습니다: `editorial`(매거진풍), `street`(스트리트 빠른 편집), `news`(뉴스), `cinema`(영화), `classic`(클래식). 지원하지 않는 값은 `invalid_input`을 돌려줍니다. 스위치가 꺼져 있을 때 스타일을 넘기면 `disabled`를 돌려주고, 넘기지 않으면 여전히 클래식으로 만듭니다. 결과의 `template`은 실제로 쓴 스타일이고 `requested_template`은 요청한 값입니다. `pkg_templates_v1`이 꺼져 있으면 매거진풍, 스트리트 빠른 편집, 뉴스, 영화를 요청해도 `template`은 `classic`입니다. 결과에 나온 스타일을 기준으로 보세요. MCP는 `mcp_v2_tools`가 켜져 있을 때 `list_styles`와 `cancel_job`을 추가로 제공합니다. 이 스위치는 기본으로 켜져 있고 `AUTOCLIP_FLAGS=mcp_v2_tools=off`로 끌 수 있으며, 끄면 도구 목록에서 이 두 도구가 보이지 않습니다.

**기본 스타일: 데스크톱 가져오기 페이지와 CLI / MCP가 다르며, 의도된 것입니다.**

| 진입점 | 스타일을 지정하지 않았을 때 |
|---|---|
| 데스크톱 앱 가져오기 페이지 | 매거진풍(`editorial`)이 기본 선택이며, 사용자가 스트리트 빠른 편집이나 클래식으로 바꿀 수 있음 |
| CLI `produce`에 `--template` 없음 | 클래식(`classic`) |
| MCP `start_quick_output`에 `template` 없음 | 클래식(`classic`) |

CLI와 MCP는 대개 스크립트나 어시스턴트가 호출하므로, 기본을 클래식으로 두면 같은 호출이 업그레이드 전후에 같은 영상을 얻고, 필요할 때 설치하는 고급 패키지 컴포넌트에도 기대지 않습니다. 매거진풍이나 스트리트 빠른 편집을 원하면 `--template editorial` / `template: "street"`를 명시적으로 넘기세요.

작업 상태에는 항상 `progress`, `stage`, `eta`, `poll_after_sec`가 들어 있습니다. `poll_after_sec`만큼 지난 뒤 다시 조회합니다. 작업 기록이 없으면 상태는 `unknown`, 작업 프로세스가 이미 없으면 `interrupted`이며, 프로젝트 폴더가 남아 있다는 이유로 `completed`라고 보고하지 않습니다. 상태는 데이터 폴더의 `mcp-jobs/`에 씁니다. `cancel_job`은 이 작업의 ffmpeg와 그 하위 프로세스를 멈추고 임시 파일을 지우며, 이미 완성된 영상은 남기고 상태를 `cancelled`로 씁니다.

MCP는 더 이상 `api_key` 인자를 받지 않습니다. 모델 키는 환경 변수 `AUTOCLIP_API_KEY`나 데스크톱 앱에 이미 저장된 설정을 씁니다.

## 1. 설치

한 줄 설치:

```bash
uvx autoclip-mcp
npx skills add zhouxiaoka/autoclip
```

PyPI 배포 이름은 `autoclip-mcp`입니다. `uvx autoclip-mcp`는 이 패키지를 설치하고 MCP 진입점을 실행하며, 패키지 안의 CLI 명령은 여전히 `autoclip`입니다. wheel 파일 이름은 `autoclip_mcp-<version>-py3-none-any.whl`입니다. 배포된 ZIP에서는 `autoclip_mcp-*-py3-none-any.whl`을 씁니다.

소스에서 설치하는 방법도 여전히 됩니다. 클론한 저장소 루트에서 실행합니다.

```bash
git clone https://github.com/zhouxiaoka/autoclip.git && cd autoclip
python3 -m venv venv && source venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install --no-deps .
autoclip --version
```

패키지를 설치하지 않아도 쓸 수 있습니다: `python -m backend.cli ...`(저장소 루트에서).

ffmpeg가 PATH에 있어야 합니다(`brew install ffmpeg`). 자막이 없는 영상은 로컬 Whisper가 필요합니다: `pip install faster-whisper`,
또는 데스크톱 앱의 설정 → 기본 모델 → 음성 자막 변환(「设置 → 默认模型 → 语音转字幕」)에서 한 번에 설치(둘이 모델 폴더를 함께 씀).

먼저 점검:

```bash
autoclip doctor
# 데이터 폴더 ~/Library/Application Support/AutoClip · Python 3.11.9
# ✓ ffmpeg   /opt/homebrew/bin/ffmpeg
# ✓ whisper  faster-whisper 설치됨
# ✓ 모델     ollama · qwen2.5:7b · http://localhost:11434/v1
```

---

## 2. CLI

```bash
autoclip run talk.mp4                                  # 데스크톱 앱 설정 페이지에 맞춰 둔 모델 사용
autoclip run talk.mp4 --provider ollama                # 로컬 Ollama(기본 qwen2.5:7b, key 필요 없음)
autoclip run talk.mp4 --provider lmstudio --model qwen2.5-7b-instruct
# 모델 키는 환경 변수 AUTOCLIP_API_KEY에만 둡니다(먼저 shell에서 설정). 명령에 쓰지 마세요
autoclip run talk.mp4 --provider openai --base-url https://api.deepseek.com/v1 --model deepseek-chat
autoclip run talk.mp4 --srt talk.srt --category knowledge --min-score 0.6
autoclip run talk.mp4 --json                           # 스크립트 / agent용: stdout에는 JSON 하나만

autoclip list                                          # 최근 프로젝트
autoclip show <project_id>                             # 클립, 모음집, 파일 경로
autoclip providers                                     # 제공자와 로컬 프리셋, 현재 쓰는 것 표시
autoclip doctor --provider ollama                      # 지정한 provider로 점검
autoclip mcp                                           # MCP server로 실행(아래 참고)
autoclip export <project_id> --preset douyin           # 9:16 + 자막 + 제목 카드로 렌더링
autoclip export <project_id> --clip 2 --clip 5 --preset shorts --no-title
autoclip publish <project_id> --clip 2 --platform tiktok --platform youtube --wait   # Upload-Post로 해외 플랫폼에 게시
autoclip publish --list-profiles                        # 설정된 Upload-Post profile과 연결된 플랫폼
```

약속:
- 진행 상황과 안내는 **stderr**로, **stdout**에는 `project_id`(또는 `--json`일 때 JSON)만 둬서 파이프에 쓰기 쉽게 합니다.
- 종료 코드: `0` 성공 · `1` 파이프라인 실패 · `2` 인자 / 환경 오류.
- 모델 키는 환경 변수 `AUTOCLIP_API_KEY`나 데스크톱 앱에 이미 저장된 설정을 권장합니다. `--api-key`도 임시로 넘길 수 있지만 stderr에 폐기 예정 경고를 찍습니다. `autoclip publish --api-key`는 Upload-Post의 키이며 `AUTOCLIP_API_KEY`와 관계없습니다.
- `--provider` 같은 모델 인자는 사용자의 정식 설정을 바꾸지 않고, 데이터 폴더에 `cli-settings.json` 하나만 씁니다.
- 영상은 기본으로 프로젝트 폴더에 **하드 링크**합니다(공간을 두 배로 쓰지 않음). 다른 디스크면 자동으로 복사하며, `--copy`는 강제로 복사합니다.
- 데이터 폴더: 기본은 데스크톱 앱과 같습니다(mac `~/Library/Application Support/AutoClip`, Windows `%APPDATA%\AutoClip`, Linux `~/.local/share/AutoClip`).
  `--data-dir`나 `AUTOCLIP_DATA_DIR`로 바꿀 수 있습니다. 로그는 `<데이터 폴더>/logs/cli.log`에 있고, `-v`는 터미널에도 함께 출력합니다.
- `--min-score`는 step3의 기준값을 덮어씁니다(0–1, 기본 0.7). **클립이 0개면 먼저 0.5를 시도하세요**.

`--json` 출력(발췌):

```json
{
  "ok": true,
  "project_id": "3f9c…",
  "name": "talk",
  "clips_dir": "…/projects/3f9c…/output/clips",
  "clips": [
    {"id": "2", "title": "왜 로컬 우선으로 만드는가", "start_time": "00:12:03,000", "end_time": "00:14:40,000",
     "score": 0.91, "score_100": 91, "reason": "…", "file": "…/2_왜 로컬 우선으로 만드는가.mp4"}
  ],
  "collections": [{"id": "1", "title": "제품 철학", "clip_ids": ["2", "5"], "file": "…/제품 철학.mp4"}],
  "counts": {"clips": 6, "collections": 2},
  "elapsed_sec": 412.3,
  "llm": {"provider": "ollama", "model": "qwen2.5:7b", "base_url": "http://localhost:11434/v1"}
}
```

---

## 3. MCP server

stdio 전송이며 `mcp` Python SDK에 의존합니다(`requirements.txt`에 고정됨. 1.x `FastMCP`와 2.x `MCPServer` 모두 호환).

`uvx`로 시작(추천): `uvx autoclip-mcp`는 인자 없이 바로 stdio MCP server를 시작하며 다른 인자가 필요 없습니다. 보통 클라이언트 설정에 적어 두고 클라이언트가 시작합니다. 처음 실행할 때 의존성을 내려받아 수십 초가 걸릴 수 있습니다. 모델 키는 환경 변수 `AUTOCLIP_API_KEY`로 server에 넘기고, args에 쓰지 마세요.

**Claude Code**:

```bash
claude mcp add-json autoclip '{"command":"uvx","args":["autoclip-mcp"],"env":{"AUTOCLIP_API_KEY":"${AUTOCLIP_API_KEY}"}}'
```

작은따옴표 덕분에 `${AUTOCLIP_API_KEY}`가 설정에 그대로 들어가고, Claude Code가 server를 시작할 때 환경 변수에서 펼치므로 설정 파일과 shell 기록 어디에도 평문 키가 남지 않습니다. `--env AUTOCLIP_API_KEY=$AUTOCLIP_API_KEY`는 쓰지 마세요: shell이 먼저 펼쳐서 키를 평문으로 `~/.claude.json`에 씁니다. 이 변수를 설정하지 않고 데스크톱 앱 설정에 모델 키를 바로 넣어도 됩니다.

**Cursor**(`~/.cursor/mcp.json`, 또는 프로젝트 안의 `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "autoclip": {
      "command": "uvx",
      "args": ["autoclip-mcp"],
      "env": { "AUTOCLIP_API_KEY": "${env:AUTOCLIP_API_KEY}" }
    }
  }
}
```

**Codex**(`~/.codex/config.toml`):

```toml
[mcp_servers.autoclip]
command = "uvx"
args = ["autoclip-mcp"]
env_vars = ["AUTOCLIP_API_KEY"]   # 현재 환경에서 전달하며, 설정 파일에 평문 키를 쓰지 않음
startup_timeout_sec = 120         # 기본 10초는 첫 uvx 의존성 다운로드에 부족함
tool_timeout_sec = 3600           # 기본 60초. clip_video는 몇 분 걸리므로, 아니면 start_clip_job + get_job_status를 씀
```

모델 키는 데스크톱 앱 설정에 넣어도 됩니다. 데스크톱 앱에 모델 설정을 저장해 두었으면 `AUTOCLIP_API_KEY`를 넘기지 않아도 됩니다.

소스에서 설치했을 때:

**Cursor**(`~/.cursor/mcp.json`) 또는 **Claude Desktop**(`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "autoclip": { "command": "/path/to/autoclip/venv/bin/autoclip", "args": ["mcp"] }
  }
}
```

**Claude Code**:

```bash
claude mcp add autoclip -- /path/to/autoclip/venv/bin/autoclip mcp
```

패키지를 설치하지 않았으면 `command`를 `/path/to/autoclip/venv/bin/python`으로, `args`를 `["-m", "backend.mcp_server"]`로 바꾸고,
`"env": {"PYTHONPATH": "/path/to/autoclip"}`를 더합니다.

**OpenCode**(`~/.config/opencode/opencode.json`, 또는 프로젝트 안의 `opencode.json`. 주석이 있는 `.jsonc`도 지원):

```json
{
  "mcp": {
    "autoclip": { "type": "local", "command": ["/path/to/autoclip/venv/bin/autoclip", "mcp"], "enabled": true }
  }
}
```

AutoClip이 직접 쓰게 할 수도 있습니다: `autoclip mcp install opencode`(`--scope project --dir .`는 프로젝트 설정에 쓰기, `--print`는 조각만 출력,
`--force`는 기존 설정에 주석이 있을 때 먼저 백업하고 다시 쓰기). 다시 설치해도 같은 이름 항목의 `environment` / `timeout` 등 사용자 정의 필드는 유지됩니다.
`opencode.jsonc`가 있으면 그것을 먼저 쓰고, 두 설정이 충돌하면 쓰기 전에 바로 거부합니다. 연결한 뒤 opencode에서 영상 경로만 주면 영상이 만들어지며, 자세한 내용은 `docs/OPENCODE.md`를 봅니다.

도구:

| 도구 | 설명 |
|---|---|
| `clip_video(video_path, srt_path?, name?, category?, min_score?, provider?, model?, base_url?, api_key?)` | 동기식 영상 제작. 진행 중 MCP progress 알림으로 진행 상황을 보냄. 클립 / 모음집 / 파일 경로를 반환 |
| `start_clip_job(위와 같음)` | 백그라운드 제작. `project_id`를 바로 반환(클라이언트에 단일 호출 시간 제한이 있을 때 사용) |
| `get_job_status(project_id)` | `status` queued / running / completed / failed, `percent` / `stage` / `message`, 완료 후 `result` 포함 |
| `get_project(project_id)` | 처리된 프로젝트 읽기(데스크톱 앱에서 만든 것 포함) |
| `list_projects(limit=20)` | 최근 프로젝트 |
| `list_providers()` | 클라우드 provider + 로컬 프리셋 + 현재 설정 |
| `check_environment(provider?, …)` | ffmpeg / Whisper / 모델 연결 점검 |
| `export_clip(project_id, clip_id, preset?, subtitles?, title_card?)` | 게시 가능한 영상 렌더링(douyin / xiaohongshu / shorts / bilibili / original) |
| `publish_clip(project_id, clip_id, platforms, user?, preset?, title?, description?, scheduled_date?, extra?)` | Upload-Post로 TikTok / Instagram / YouTube Shorts / X / LinkedIn 등에 게시. `request_id` 반환 |
| `get_publish_status(request_id)` / `list_publish_profiles()` | 플랫폼별 게시 결과 / 쓸 수 있는 profile. 설정과 사용법은 `docs/PUBLISH_UPLOAD_POST.md` 참고 |

구현 요점:
- 파이프라인 곳곳에 `print()`가 있어 stdout 프로토콜 통로를 더럽힙니다. server는 시작할 때 `sys.stdout`을 stderr로 돌리고, 진짜 stdout은 MCP 전송 계층에만 줍니다.
- 전역 LLM 설정은 프로세스 단위이므로 작업은 `threading.Lock`으로 차례대로 돌립니다. `start_clip_job`을 연달아 보내면 줄을 섭니다.
- 작업 상태는 메모리에 있습니다. server를 다시 시작하면 `get_job_status`는 디스크에서 프로젝트 결과를 읽는 방식으로 돌아갑니다.

**Agent skill**: `skills/autoclip/SKILL.md`는 agent에게 언제 어떤 도구를 쓰는지, 인자를 어떻게 고르는지, 결과를 어떻게 보여 주는지, 클립이 0개일 때 어떻게 하는지 알려 줍니다.
`~/.cursor/skills/autoclip/`, `~/.claude/skills/autoclip/` 또는 `~/.config/opencode/skills/autoclip/`에 복사하면 바로 적용됩니다.

플러그인으로 설치할 수도 있으며, 그러면 skill과 MCP server가 함께 등록됩니다: 저장소 루트의 [Claude Code 플러그인 목록](../.claude-plugin/plugin.json)에는 `autoclip`과 `template-cloner` 스킬, 그리고 [`.mcp.json`](../.mcp.json)에서 `uvx autoclip-mcp`로 시작하는 stdio server가 들어 있습니다. `AUTOCLIP_API_KEY`는 환경 변수에서만 전달하고 파일에 쓰지 않습니다. 데스크톱 앱에 모델 키를 이미 저장했거나 Key 없는 분리 제작을 쓰면 설정하지 않아도 됩니다. Claude Code: `/plugin marketplace add zhouxiaoka/autoclip` 후 `autoclip` 플러그인을 설치합니다.

### MCPB(Smithery 로컬 stdio)

MCPB(MCP Bundle)는 `manifest.json`이 든 ZIP이며 확장자는 `.mcpb`입니다. Official MCP Registry의 `io.github.zhouxiaoka/autoclip-mcp`는 여전히 PyPI와 `uvx autoclip-mcp`를 씁니다. Smithery의 로컬 stdio 목록에는 `.mcpb`를 따로 올려야 합니다.

`packaging/mcpb/`는 얇은 래퍼이며 `backend/`를 패키지에 넣지 않습니다. `packaging/mcpb/pyproject.toml`은 배포된 `autoclip-mcp`에 의존하고(현재 pin은 저장소 루트 `pyproject.toml`의 버전과 같음), `packaging/mcpb/src/server.py`는 `backend.mcp_server:main`만 넘겨 호출합니다. 호스트는 UV로 이 PyPI 패키지를 설치합니다. 설치된 server는 PATH에 `uv`, `ffmpeg`, `ffprobe`가 있어야 합니다. Python 3.10+는 UV가 준비합니다.

선택 사항인 모델 키는 목록의 `user_config.api_key`에 있으며, 형식은 민감 문자열이고 필수가 아니며, 환경 변수 `AUTOCLIP_API_KEY`에 대응합니다. 데스크톱 앱에 키를 이미 저장했으면 비워 둡니다. 비어 있거나 아직 바꾸지 않은 `${user_config...}`는 진입점에서 버려지므로 데스크톱 설정을 덮어쓰지 않습니다.

목록에서 `server.type`을 `python`으로 쓴 것은 현재 Smithery CLI가 MCPB 0.4의 `uv` 형식을 알아보지 못해 게시할 때 `Could not determine bundle runtime from manifest` 오류가 나기 때문입니다. 시작 명령은 여전히 `uv run --directory <패키지 폴더> src/server.py`이고, 의존성은 PyPI에서 설치합니다. 목록에 `tools`는 쓰지 않습니다: Smithery는 MCPB식으로 이름과 설명만 있는 도구 항목을 완전한 도구 목록으로 여기는데, 그런 항목에는 `inputSchema`가 없어 게시가 거부됩니다. 도구는 server가 실행 중에 내놓는 목록을 기준으로 합니다.

저장소 루트에서 패키징합니다(Node.js에 딸린 `npx` 필요. 결과물은 `dist/`에 있으며 gitignore되어 커밋하지 않음).

```bash
python scripts/pack_mcpb.py
```

검사만 하고 패키징하지 않기:

```bash
python scripts/pack_mcpb.py --validate-only
```

같은 일을 하는 CLI:

```bash
npx --yes @anthropic-ai/mcpb@2.1.2 validate mcpb
npx --yes @anthropic-ai/mcpb@2.1.2 pack mcpb dist/autoclip-mcp.mcpb
```

Smithery에 게시하려면 관리자 본인의 로그인이 필요합니다. 저장소 스크립트는 이 단계를 실행하지 않고 API key도 저장하지 않습니다. `-n`은 Smithery의 실제 namespace/server를 쓰며, Official MCP Registry와 이름이 같을 때는 다음과 같습니다.

```bash
smithery mcp publish ./dist/autoclip-mcp.mcpb -n io.github.zhouxiaoka/autoclip-mcp
```

나중에 Smithery가 `server.type: uv`를 받아들이면 목록의 형식만 바꾸면 되고, 시작 명령과 PyPI 의존성은 바꿀 필요가 없습니다. 이 때문에 PyPI 버전을 올리지 마세요.

---

## 4. 로컬 모델 프리셋(Ollama / LM Studio)

바탕은 OpenAI 호환 인터페이스 + `base_url`이며, 프리셋은 주소와 기본 모델을 채우고 key를 선택 사항으로 바꿀 뿐입니다.

| 프리셋 | 주소 | 기본 모델 | 비고 |
|---|---|---|---|
| `ollama` | `http://localhost:11434/v1` | `qwen2.5:7b` | `ollama pull qwen2.5:7b`. 중국어 자막 분석 결과가 안정적 |
| `lmstudio` | `http://localhost:1234/v1` | (서버가 내놓는 목록 기준) | LM Studio에서 모델을 불러오고 Local Server 시작 |

**설정 페이지**: 모델 제공자 드롭다운에 Ollama(로컬)(「Ollama（本地）」), LM Studio(로컬)(「LM Studio（本地）」)이 추가되었습니다. 고르면 서비스 주소(포트 / 랜 기기로 변경 가능)가 보이고,
`/v1/models`를 자동으로 가져와 고를 수 있는 모델을 보여 주며, API Key는 숨깁니다. 클라우드 provider로 다시 바꾸면 모델 이름이 그 provider의 기본값으로 자동 복원됩니다.

**백엔드**: `settings.json`의 `llm_provider`에 `ollama` / `lmstudio`를 저장하고, `LLMManager._apply_local_preset`이 불러올 때
`openai` + `base_url`로 풀어 씁니다. API key는 자리표시 `EMPTY`를 씁니다(사용자의 OpenAI key를 로컬 서비스에 보내지 않음).
`get_current_provider_info()`는 표시용 `provider`(프리셋 이름)와 `backend_provider`(`openai`)를 함께 돌려줍니다.

Docker / CLI 환경 변수도 똑같이 쓸 수 있습니다: `LLM_PROVIDER=ollama LLM_MODEL=qwen2.5:7b`(컨테이너 안에서 호스트에 접근할 때는
`OPENAI_BASE_URL=http://host.docker.internal:11434/v1`).

**프록시 문제**: macOS에서 Clash 같은 시스템 프록시를 켜 두면 `httpx`가 `localhost` 요청까지 프록시로 보내서 502 / 시간 초과가 납니다.
`llm_providers.is_local_url()`이 loopback / 내부망 / `*.local` / `host.docker.internal` 주소를 알아보고,
이런 주소에는 `trust_env=False`인 `httpx.Client`를 만들어서 사용자가 프록시 규칙을 바꿀 필요가 없습니다.

관련 API(데스크톱 모드):
- `GET /api/v1/settings/local-presets` — 프리셋 목록
- `GET /api/v1/settings/compatible-models?base_url=…` — 호환 서비스의 모델 목록
- `POST /api/v1/settings/test-api` — `provider`에 `ollama` / `lmstudio`를 받음

---

## 5. Cursor / Claude Code / Codex 바로 쓰는 구성

- **Cursor에 MCP 한 번에 설치**: [눌러서 Cursor에 한 번에 추가](cursor://anysphere.cursor-deeplink/mcp/install?name=autoclip&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJhdXRvY2xpcC1tY3AiXX0=).
- **내장 MCP Prompts**(설치 후 Claude Code / Cursor / Codex / Antigravity에서 바로 호출 가능):
  - `clip_obs_gaming_highlights`: `list_recordings`로 어젯밤 OBS 녹화를 찾고 → `start_quick_output(goal="highlight", replay_source="obs", max_clips=5, portrait_layout="crop", template="street")` 한 문장으로 하이라이트 세로 Shorts 5개 내보내기(아주 긴 녹화는 `start_sec` / `end_sec` 구간 지원)
  - `clip_podcast_to_shorts`: 팟캐스트/인터뷰 링크로 여러 플랫폼 게시 패키지를 한 번에 만들기
  - `clip_zero_api_key`: API Key 없는 모드(`prepare_media` → 호스트 Agent가 자막을 읽고 구간 선택 → `render_from_plan`)
  - `clone_viral_style`: 인기 참고 영상의 스타일을 따라 해서 영상 만들기
  - `batch_repurpose_folder`: 폴더 전체를 차례로 일괄 처리
- 한 문장 Prompt 구성 모음 전체는 [skills/autoclip/references/recipes.md](../skills/autoclip/references/recipes.md)를 봅니다.

---

## 6. 테스트

```bash
cd backend && python -m pytest tests/test_local_presets.py tests/test_cli.py -q
```

- `test_local_presets.py`: 프리셋 해석, LLMManager 복원, `test-api`의 프리셋 수용, 로컬 주소의 프록시 우회, `is_local_url`
- `test_cli.py`: 인자 해석, `--help` 하위 프로세스, 프로젝트 폴더 준비와 SQLite 등록(격리 엔진), 결과 요약과 점수 정규화, 진행 수신, MCP 도구 등록
- `test_upload_post_publisher.py`: Upload-Post 설정 우선순위, multipart 폼, 오류 매핑, 상태 정규화, CLI / MCP / API 등록(네트워크 없음)

실제로 한 번 돌리기(Ollama나 클라우드 key 필요):

```bash
autoclip run /path/to/talk.mp4 --provider ollama --min-score 0.5 --json
```
