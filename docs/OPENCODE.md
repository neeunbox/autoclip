# opencode CLI 연결(AutoClip MCP)

[opencode](https://opencode.ai)는 터미널 안의 AI agent입니다. AutoClip을 로컬 MCP server로 연결하면,
opencode에서 영상 경로 하나를 주면 AutoClip을 불러 영상을 만듭니다. 하이라이트 자르기, 결과 보기, 9:16 내보내기, 플랫폼 게시까지 하며,
`autoclip` 인자를 직접 조합할 필요가 없습니다.

| 하고 싶은 것 | 방법 |
|---|---|
| 명령 하나로 연결(추천) | `autoclip mcp install opencode` |
| 특정 프로젝트에 쓰기 | `autoclip mcp install opencode --scope project --dir <프로젝트 폴더>` |
| 설정 조각만 보고 파일은 안 고치기 | `autoclip mcp install opencode --print` |
| 기존 설정에 주석이 있는데 다시 쓰기로 함 | `--force` 추가(먼저 `opencode.json.bak`으로 백업) |

## 1. 전제 조건

- AutoClip CLI 설치(MCP server와 CLI는 같은 소스): `pip install -r requirements.txt && pip install -e .`,
  [CLI / MCP 안내](CLI_AND_MCP.md) 1절 참고. 패키지를 설치하지 않아도 저장소의 `python -m backend.mcp_server`를 쓸 수 있음
- `ffmpeg`가 PATH에 있고 모델에 연결 가능: `autoclip doctor`로 확인(클라우드 key, 또는 로컬 Ollama / LM Studio)
- opencode 설치됨(`opencode --version`)

## 2. 한 번에 연결

```bash
autoclip mcp install opencode
# ✓ ~/.config/opencode/opencode.json에 썼습니다(Windows: %USERPROFILE%\.config\opencode\opencode.json)
```

명령이 하는 일:

- `autoclip` → `autoclip-mcp` → `python -m backend.mcp_server` 순서로 실행 명령을 찾습니다(결과는 출력의 `entry`에 있음)
- `mcp.autoclip`을 설정에 **병합**해 씁니다(`type: local`). 다른 키는 그대로 두고, 파일이 이미 있으면 먼저 `opencode.json.bak`으로 백업합니다
- 다시 설치해도 **같은 이름 항목의 사용자 필드를 잃지 않습니다**: `type` / `command`를 갱신하고, 모듈로 물러날 때는 `cwd`를 새로 고치며,
  현재 설치 경로를 `PYTHONPATH` 맨 앞에 두고 나머지 모듈 경로, 환경 변수, `timeout`, `enabled=false`는 유지합니다(마지막 것은 안내를 띄움)
- 기존 설정 파일을 먼저 알아봅니다: `opencode.jsonc`만 있으면 그것에 씁니다. `opencode.json`과 `opencode.jsonc`가 함께 있고 jsonc에 이미 `mcp` 부분이 있으면,
  **쓰기 전에 바로 거부합니다**(jsonc가 json을 덮으므로 "썼는데 실제로는 예전 설정을 불러오는" 일을 막음)
- 설정에 주석 / 끝 쉼표가 있으면(JSONC, opencode가 지원) 기본으로 **파일을 건드리지 않고** 조각만 출력합니다. `--force`를 붙여야 백업 뒤 순수 JSON으로 다시 씁니다

| 인자 | 역할 |
|---|---|
| `--scope global`(기본) | 전역 설정 `~/.config/opencode/opencode.json` |
| `--scope project --dir <폴더>` | 이 프로젝트에서만 적용: `<폴더>/opencode.json` |
| `--name <이름>` | 설정 안의 서비스 이름(기본 `autoclip`. opencode에서 도구 이름에 `autoclip_` 접두사가 붙음) |
| `--print` / `--json` | 조각만 출력 / 기계가 읽는 보고서 출력 |

환경 변수: `OPENCODE_CONFIG`를 설정하면 그것이 가리키는 파일에만 쓰고 같은 폴더의 `.jsonc`는 고치지 않습니다. `XDG_CONFIG_HOME`을 설정하면 `$XDG_CONFIG_HOME/opencode/opencode.json`을 씁니다.

## 3. 직접 설정

`opencode.json`(또는 `opencode.jsonc`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "autoclip": {
      "type": "local",
      "command": ["C:\\Users\\<사용자>\\autoclip\\venv\\Scripts\\autoclip.exe", "mcp"],
      "enabled": true
    }
  }
}
```

- macOS / Linux: `"command": ["/path/to/autoclip/venv/bin/autoclip", "mcp"]`
- 패키지 미설치(저장소에서 실행): `"command": ["<python 절대 경로>", "-m", "backend.mcp_server"], "cwd": "<저장소 루트>", "environment": {"PYTHONPATH": "<저장소 루트>"}`

opencode는 여러 곳의 설정(전역 + 프로젝트)을 합치며, 프로젝트의 같은 이름 server가 전역을 덮습니다.

## 4. opencode에서 영상 만들기

opencode를 다시 시작하거나(또는 새 세션을 열어) MCP를 불러오게 한 뒤 바로 말합니다:

```text
D:\Videos\lecture.mp4 클립으로 잘라 줘                        # 데스크톱 앱에 설정한 모델 사용
C:\Users\me\Downloads\podcast.mp4 클립으로 잘라 줘, ollama로   # 로컬 모델, key 필요 없음
방금 그 프로젝트의 2번째 클립을 Shorts로 내보내 줘
```

opencode는 `check_environment`, `clip_video`(긴 영상은 `start_clip_job` + `get_job_status` 조회)를 차례로 호출하고,
**점수 · 구간 · 제목**으로 결과를 정리해 줍니다. 결과물은 데스크톱 앱과 같은 데이터 폴더를 쓰므로 데스크톱 첫 화면에서 바로 보입니다.

## 5. Agent skill(선택, 설치 권장)

`skills/autoclip/SKILL.md`는 agent에게 언제 어떤 도구를 쓰는지, `min_score`를 어떻게 조정하는지, 결과를 어떻게 보여 주는지 알려 줍니다:

```bash
cp -r skills/autoclip ~/.config/opencode/skills/autoclip   # 전역(Windows는 %USERPROFILE%\.config\opencode\skills\에 둠)
```

한 프로젝트에서만 쓰려면 `.opencode/skills/autoclip/`에 둡니다. opencode는 `~/.claude/skills/`도 읽으므로 Claude Code에 이미 설치했다면 다시 설치할 필요가 없습니다.

## 6. 문제 해결

| 증상 | 처리 |
|---|---|
| opencode에 `autoclip` 도구가 없음 | `--print`로 대상 파일 경로를 확인. 같은 폴더에 `opencode.json` / `.jsonc` 하나만 남기기. 새 세션에서 다시 시도 |
| "jsonc에 이미 mcp 부분이 있음" 오류 | `opencode.jsonc`가 `opencode.json`을 덮음: 설정을 하나만 남기거나 조각을 jsonc에 직접 합침 |
| 도구 목록은 보이는데 부르자마자 오류 | 먼저 터미널에서 `autoclip doctor`: 대개 ffmpeg가 PATH에 없거나, Whisper 미설치(`srt_path`를 넘기면 우회 가능), 모델 key 없음 |
| 클립 수가 0 | opencode에게 `min_score=0.5`로 다시 시도하게 함. 음악만 있거나 대화 없는 영상은 원래 하이라이트 자르기에 맞지 않음 |
| 첫 영상 만들기가 매우 느림 | 자막이 없으면 로컬 Whisper로 받아쓰며 처음엔 모델을 내려받음. SRT가 있으면 넘기거나 `ollama`로 바꿈 |
| MCP 프로토콜이 로그로 오염됨 | AutoClip은 stdout을 프로토콜용으로 남겨 둠(print는 모두 stderr로). 직접 래퍼 스크립트를 만들 때 stdout에 로그를 찍지 않음 |

관련: [CLI / MCP 전체 설명](CLI_AND_MCP.md) · [opencode MCP 문서](https://opencode.ai/docs/mcp-servers/) · [opencode skills 문서](https://opencode.ai/docs/skills/)
