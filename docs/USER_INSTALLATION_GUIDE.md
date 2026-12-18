# 설치와 첫 영상 만들기

[English](USER_INSTALLATION_GUIDE.en.md) · [첫 화면으로](../README.md) · [문제 해결 안내](FAQ.md)

## 사용 방식 고르기

| 환경 | 추천 방식 |
| --- | --- |
| macOS · Apple Silicon(M 시리즈) | [데스크톱판 다운로드](https://github.com/zhouxiaoka/autoclip/releases/latest), 이름에 `aarch64`가 들어간 `.dmg` 선택 |
| Windows 10 / 11 · x64 | [데스크톱판 다운로드](https://github.com/zhouxiaoka/autoclip/releases/latest), 이름에 `x64-setup.exe`가 들어간 설치 패키지 선택 |
| Intel Mac / Linux / 자체 서버 | 지금은 데스크톱 설치 패키지가 없습니다. [Docker](DOCKER.md)나 [CLI](CLI_AND_MCP.md)를 씁니다 |

Release 화면에서 실제로 제공하는 설치 패키지와 시스템 요구 사항을 기준으로 합니다. 소스 압축 파일 `Source code`를 설치 패키지로 쓰지 않습니다. 데스크톱판에는 Python과 FFmpeg가 들어 있습니다. 로컬 언어 모델, 음성 받아쓰기 구성 요소, 모델 파일은 따로 준비해야 합니다.

큰 파일 처리와 로컬 모델 실행에는 추가 메모리와 디스크 공간이 필요합니다. 공간 예산에는 원본 영상, 받아쓰기 모델, 임시 파일, 클립과 내보낸 결과를 넣어야 합니다. 고정된 처리 속도나 최저 사양에서의 결과는 약속하지 않습니다.

## 데스크톱판 설치

### macOS

`.dmg`를 열고 AutoClip Desktop을 "응용 프로그램"으로 끌어다 놓은 뒤 바로 더블 클릭해 엽니다. **v1.7.3**부터 macOS(Apple Silicon) 설치 패키지는 Apple Developer ID 서명과 Apple 공증을 거쳤으므로 Gatekeeper를 우회할 필요가 없습니다. 설치 패키지가 이 저장소의 Releases에서 왔는지 확인합니다.

### Windows

`x64-setup.exe`를 실행하고 안내에 따라 설치합니다. 설치 패키지는 사용자 단위로 설치되므로 평소에는 관리자 권한이 필요 없습니다. WebView2가 없으면 설치 프로그램이 인터넷에서 내려받아야 할 수 있습니다. SmartScreen이 막으면 "추가 정보 → 실행(更多信息 → 仍要运行)"을 누릅니다. 먼저 설치 패키지가 이 저장소의 Releases에서 왔는지 확인합니다.

### 코드 서명과 SHA-256 확인

**v1.7.3**부터 macOS(Apple Silicon) 설치 패키지는 Apple Developer ID 서명과 Apple 공증을 거쳤습니다. Windows x64 설치 패키지는 아직 코드 서명 인증서를 사지 않았고(진행 상황은 [#119](https://github.com/zhouxiaoka/autoclip/issues/119)), 휴대용 Python과 FFmpeg가 들어 있어서 Windows 새 버전은 여전히 SmartScreen이나 백신 프로그램의 휴리스틱 오탐을 일으킬 수 있습니다. 모든 정식 설치 패키지는 공개 GitHub Actions(`Desktop Build`)가 해당 tag에서 자동으로 빌드하며, 해당 Release의 첨부 파일 `build-provenance.json`에서 소스 commit과 설치 패키지 SHA-256을 대조할 수 있습니다:

- Windows PowerShell: `Get-FileHash AutoClip.Desktop_<version>_x64-setup.exe -Algorithm SHA256`
- macOS 터미널: `shasum -a 256 AutoClip.Desktop_<version>_aarch64.dmg`

서명 없는 설치 패키지를 실행하고 싶지 않으면 Docker(`DOCKER.md`), CLI/MCP(`uvx autoclip-mcp`)를 쓰거나 소스에서 실행합니다.

## 처음 쓰기

1. **먼저 모델을 설정합니다.** "설정"을 열고 Qwen, OpenAI, Gemini, DeepSeek, Doubao Seed, Kimi, GLM, Grok 또는 로컬 모델을 고릅니다. 클라우드 서비스는 자신의 API Key와 모델 이름을 넣고 연결 테스트를 누른 뒤 저장합니다. 호환 인터페이스는 Base URL을 설정할 수 있습니다. 로컬 모델은 먼저 Ollama / LM Studio에서 서비스를 시작하고 모델을 불러옵니다. 기본 경로는 자막 분석입니다. 게임 시각 분석은 **v1.4.0**부터 선택할 수 있습니다: 멀티모달 모델이 필요하고, 유료 시각 1차 선별을 명시적으로 켜야 합니다. 모델을 설정했다고 매번 시각 호출을 허락한 것은 아닙니다.
2. **자막을 준비합니다(기본 경로).** 시간 축이 정확한 `.srt`가 있으면 영상과 함께 가져옵니다. 자막이 없거나, 로컬 Whisper가 설치되지 않거나 너무 느리면 "설정 → 기본 모델 → 음성을 자막으로(设置 → 默认模型 → 语音转字幕)"를 열고 바이롄(百炼) 클라우드 받아쓰기(`qwen-audio-3.1-asr-flash`, 오디오 1시간에 약 0.1위안, 정확한 금액은 알리바바 클라우드 청구서 기준)로 바꿉니다. 오디오가 클라우드로 올라갑니다. 가져오기가 막히면 "클라우드 받아쓰기로 바꾸기(改用云端转写)"를 누릅니다. API Key는 두 단계입니다: 먼저 작성자 추천 링크로 가입하거나 혜택을 받고(<https://www.aliyun.com/benefit?userCode=qmyj6jch>), 그다음 <https://bailian.console.aliyun.com/>에서 만듭니다. 로컬 Whisper를 계속 쓴다면: 자막 없는 영상은 처음에 로컬 받아쓰기 구성 요소(약 220 MB, 중국 내 네트워크로 약 15분)를 내려받아야 합니다.
3. **가져오고 확정합니다.** 사용 권한이 있는 짧은 영상을 준비합니다. 첫 화면에서 "파일 가져오기(文件导入)"로 영상과 선택 사항인 SRT를 가져오거나, "링크 가져오기(链接导入)"에 빌리빌리(B站) / YouTube 링크를 붙여 넣습니다. 먼저 제작 유형을 확정하며, 직접 고칠 수도 있습니다. 확정하지 않은 가져오기는 되살릴 수 있고, 확정한 뒤에야 본격적으로 이해하고 편집합니다. 소재 요구 사항과 예시는 아래 "먼저 예시를 보고, 그다음 자신의 짧은 영상으로"를 봅니다.
4. **공용 편집기에서 확인합니다.** 클립의 시작과 끝, 제목, 문구를 봅니다. 결과는 여전히 사람이 경계, 자르기, 문구를 확인해야 합니다. 실패하면 화면 안내에 따라 자막, 분석, 내보내기 중 어느 단계인지 찾고, [FAQ](FAQ.md)를 봅니다.
5. **완성 영상을 내보냅니다.** 내보내기 진입점에서 게시할 플랫폼에 맞는 프리셋을 고릅니다. 세로 내보내기에는 자막과 제목 카드를 넣을 수 있습니다. 내보낸 뒤 먼저 재생해 확인하고 직접 게시합니다.

기본 경로는 자막 분석이며, 인터뷰, 팟캐스트, 강의처럼 말이 중심인 영상에 맞습니다. **v1.4.0**부터 게임 녹화는 시각 분석을 따로 켤 수 있으며, 멀티모달 모델이 필요하고 유료 시각 1차 선별을 명시적으로 켜야 합니다. 표본 하나가 모든 게임을 대표하지 않습니다. 결과는 여전히 사람이 확인해야 하며, 광고 집행 효과는 약속하지 않습니다. v1.4.0에는 CTA 모션, 생성형 브랜드 엔딩 카드, 노래방 / 단어별 자막이 없습니다.

## 먼저 예시를 보고, 그다음 자신의 짧은 영상으로

설치 뒤 첫 화면에 아직 프로젝트가 없으면 "예시 프로젝트로 결과 보기(用示例项目看看效果)"를 누릅니다. 예시는 설치 패키지 안에 있으며(`source.mp4`와 `source.srt`), API Key가 필요 없습니다.

그다음 사용 권한이 있는 자신의 짧은 영상을 씁니다:

- 길이 약 3–5분, 대사가 또렷한 것.
- 되도록 시간 축이 정확한 `.srt`를 함께 넣습니다. 자막이 없거나, 로컬 Whisper가 설치되지 않거나 너무 느리면 위 단계대로 바이롄 클라우드 받아쓰기로 바꿉니다. 오디오가 클라우드로 올라갑니다.
- 출처는 로컬 파일이나 빌리빌리를 씁니다. 그 미디어를 쓸 권한이 있는지 확인합니다.

첫 영상 만들기에서 자주 막히는 곳은 [토론 #128](https://github.com/zhouxiaoka/autoclip/discussions/128)을 봅니다.

## 클라우드와 로컬 모델

| 방식 | 준비할 것 |
| --- | --- |
| 클라우드 API | 서비스 제공자 계정, 쓸 수 있는 API Key, 해당 모델 접근 권한과 네트워크. 호출 비용은 서비스 제공자가 받음 |
| Ollama | Ollama를 실행하고 `ollama pull qwen2.5:7b`를 돌린 뒤 AutoClip에서 Ollama 선택. 긴 영상은 문맥을 16384 이상으로 올림(`OLLAMA_CONTEXT_LENGTH` 또는 `num_ctx`) |
| LM Studio | 모델을 내려받아 불러오고 Local Server를 시작한 뒤 AutoClip에서 실제로 쓸 수 있는 모델 선택. 긴 영상은 모델을 불러올 때 Context Length를 16384 이상으로 올림 |

로컬 프리셋은 클라우드 API Key가 필요 없지만, 추론 부담은 로컬 하드웨어가 집니다. Whisper는 음성을 글로 바꿉니다. 자막 경로는 언어 모델로 자막이나 문구를 분석하고, 시각 경로는 멀티모달 모델이 따로 필요하며 명시적으로 켜야 표본 화면을 보냅니다. 둘 다 따로 설정해야 합니다.

## 업데이트와 백업

처리 중인 작업을 끄고 앱을 종료한 뒤 데이터 폴더를 백업하고, [Releases](https://github.com/zhouxiaoka/autoclip/releases/latest)에서 새 설치 패키지를 받습니다. v1.3.0 이하는 먼저 v1.3.1을 직접 설치해야 합니다. v1.3.1부터는 "설정 → 앱 → 업데이트 확인(设置 → 应用 → 检查更新)"에서 이후 버전을 받을 수 있으며, 확인하면 내려받아 설치하고 다시 시작합니다. 시작할 때 자동 확인은 같은 버전을 하루 최대 한 번 알려 주며, 설정이나 알림 창에서 끌 수 있습니다. 꺼도 직접 확인할 수 있습니다.

기본 데스크톱 데이터 폴더:

| 플랫폼 | 폴더 |
| --- | --- |
| macOS | `~/Library/Application Support/AutoClip` |
| Windows | `%APPDATA%\AutoClip` |
| Linux / CLI | `~/.local/share/AutoClip` |

CLI에서 `--data-dir` / `AUTOCLIP_DATA_DIR`로 직접 지정하면 실제 설정한 폴더를 기준으로 합니다. 로그는 보통 데이터 폴더의 `logs`에 있습니다. 백업에는 프로젝트 파일, 데이터베이스, 설정을 함께 넣어야 합니다. 이 설정에는 API Key가 들어 있을 수 있으니 잘 보관합니다. 제거, 데이터베이스 삭제, 데이터 폴더 비우기를 일상적인 문제 해결 단계로 쓰지 말고, 자동 백업이 이미 있다고 가정하지도 않습니다. Windows 제거는 기본적으로 데이터 폴더를 남깁니다. 제거 화면에서 "AutoClip 데이터도 함께 삭제(프로젝트, 설정, API 키)(同时删除 AutoClip 数据（项目、设置、API 密钥）)"를 체크해야만 `%APPDATA%\AutoClip`을 지우며, 업그레이드 설치는 절대 지우지 않습니다.

## 도움 받기

먼저 [자주 묻는 질문](FAQ.md)과 [알려진 문제](https://github.com/zhouxiaoka/autoclip/issues/96)를 봅니다. 첫 영상 만들기에서 막히면(모델, 자막 없음, 시스템 경고) [첫 영상 만들기 문답](https://github.com/zhouxiaoka/autoclip/discussions/128)으로 갑니다. 환영 안내와 분류는 [환영과 분류](https://github.com/zhouxiaoka/autoclip/discussions/127)를 봅니다. 그래도 해결되지 않으면 이메일로 시스템, 앱 버전, 모델, 실패 단계, 재현 단계, 민감 정보를 지운 로그를 보내 주세요.

개인이 여가로 관리하므로 답변 시간이 일정하지 않으며, 실시간 고객 지원이나 1:1 배포 서비스는 제공하지 않습니다.

이메일: [christine_zhouye@163.com](mailto:christine_zhouye@163.com)
