# scripts/

빌드와 운영 스크립트입니다. 데스크톱 클라이언트의 패키징 경로는 **하나**뿐입니다(python-build-standalone, 이하 PBS).
예전의 PyInstaller / prepare_resources 경로와 그 스크립트는 모두 제거했습니다.

## 스크립트 목록

| 스크립트 | 용도 |
|------|------|
| `build_macos_arm.sh` | 데스크톱 패키징(macOS Apple Silicon). `.app` + `.dmg` + 업데이트용 `.app.tar.gz`를 처음부터 끝까지 만듭니다. |
| `write_updater_manifest.py` | 서명된 산출물로 Tauri updater의 `latest.json`을 씁니다. CI release job이 호출합니다. |
| `lib/sign_updater.sh` | `TAURI_SIGNING_PRIVATE_KEY`로 업데이트 산출물에 서명합니다. 키가 없으면 건너뜁니다. |
| `build_windows_x64.sh` | 데스크톱 패키징(Windows x64). Git Bash에서 실행하며 NSIS 설치 파일 `*-setup.exe`를 만듭니다. |
| `lib/desktop_build_common.sh` | 위 두 스크립트가 함께 쓰는 플랫폼 무관 단계(휴대용 Python 다운로드, pip, 백엔드 복사, 의존성 검사, 프런트엔드 빌드). 직접 실행하지 않습니다. |
| `verify_desktop.sh` | 백엔드 스모크 테스트: `cargo check` + 백엔드 실행 후 `/health`와 `/api/v1/video-categories`를 확인합니다. `nightly-desktop-smoke.yml`이 호출합니다. |
| `provider_e2e/` | 릴리스용 공급자 엔드투엔드 관문: lavfi 소재 생성, 로컬 mock OpenAI(장애 주입 포함), 계층별 live(nightly / prerelease / verify), 테스트 케이스 모음과 월 예산. Live 기본값은 `matrix.py`에 있으며(Gemini `/openai`, DashScope `qwen-plus`) 제품 JSON에 쓰지 않습니다. `PYTHONPATH=scripts python -m provider_e2e --suite mock`. 설명은 [docs/PROVIDER_E2E_GATE.md](../docs/PROVIDER_E2E_GATE.md)를 보세요. |
| `verify_live_publish.py` | 이 PC의 `UPLOAD_POST_API_KEY`와 `BILIBILI_COOKIE`로 실제 비공개 시험 게시를 한 번 합니다. 소규모 버전을 내기 전에 실행합니다. |
| `runtime/start.sh` | 소스 Web의 유일한 실행 로직이며, 포그라운드와 백그라운드 모드를 지원합니다. |
| `local_services.py` / `runtime/local.sh` | 현재 checkout의 PID 소유, 상태, 중지 로직으로, 루트 폴더 호환 진입점이 함께 씁니다. |
| `runtime/docker.sh` | Docker start/status/stop 공용 진입점이며, Compose v2와 개발용 구성을 지원합니다. |

## 데스크톱 클라이언트 패키징

### macOS arm64

```bash
./scripts/build_macos_arm.sh
```

산출물:
```
src-tauri/target/release/bundle/macos/
├── AutoClip Desktop.app
├── AutoClip Desktop_<version>_aarch64.dmg
└── AutoClip.Desktop_<version>_aarch64.app.tar.gz   # 앱 내 업데이트용. 키가 있으면 .sig도 생김
```

### Windows x64

**Git Bash**에서 실행합니다(Node.js, Rust MSVC 툴체인, Visual Studio Build Tools C++ 구성 요소, cargo-tauri 필요):

```bash
bash scripts/build_windows_x64.sh
```

산출물:
```
src-tauri/target/release/bundle/nsis/
└── AutoClip Desktop_<version>_x64-setup.exe
```

Windows와 macOS의 유일한 구조 차이: macOS는 빌드한 뒤 `python/ backend/ ffmpeg/`를 `.app`에 넣고
다시 서명합니다. Windows 설치 파일은 나중에 넣을 수 없으므로 리소스를 `src-tauri/tauri.windows.conf.json`의
`bundle.resources`에 선언하고 Tauri가 NSIS에 담습니다. 이 파일은 Windows에서 빌드할 때만
Tauri가 합치므로 macOS에는 영향이 없습니다.

### 두 스크립트가 공통으로 하는 일(`lib/desktop_build_common.sh`)

1. 휴대용 Python 런타임 다운로드(python-build-standalone, 버전과 sha256은 `lib/desktop_download_pins.env`, 캐시는 `build/pbs-cache/`. 중국 내 미러를 먼저 쓰고 자동으로 대체하며, 캐시를 써도 sha256은 다시 확인)
2. 휴대용 Python으로 `requirements.txt`의 모든 의존성 설치
3. 백엔드 소스를 `src-tauri/resources/backend/`로 복사(캐시 / tests / 실행 데이터 제외. Windows에는 rsync가 없어 Python `shutil`로 구현)
4. **의존성 완전성 검사**: AST로 백엔드의 모든 서드파티 import를 훑어 하나라도 없으면 빌드를 실패시킴
   ("개발 PC에서는 되는데 패키징하면 500"을 막기 위함)
5. 프런트엔드 빌드(`npm ci && npm run build`)

플랫폼 스크립트가 각각 맡는 일: 정적 ffmpeg/ffprobe(macOS: martin-riedl.de 정적 release 패키지, arm64/x64 각각 scripts/ffmpeg-macos-{arm64,x64}.env. Windows: gyan.dev essentials, scripts/ffmpeg-win64.env. 셋 모두 ffmpeg 9.0.2이며 버전/URL/sha256은 이 파일들에만 있음),
`cargo tauri build`, 패키징과 서명.

### 실행할 때 이 리소스를 찾는 방법(`src-tauri/src/backend_manager.rs`)

- Python: `resources/python/bin/python3`(unix) 또는 `resources/python/python.exe`(Windows)
- ffmpeg: `resources/ffmpeg/ffmpeg[.exe]`, `AUTOCLIP_FFMPEG_PATH` / `AUTOCLIP_FFPROBE_PATH`로 백엔드에 전달
- 데이터 폴더: Rust 쪽에서 `AUTOCLIP_APP_DIR=<플랫폼 데이터 폴더>/AutoClip` 설정
  (macOS `~/Library/Application Support/AutoClip`, Windows `%APPDATA%\AutoClip`)
- Windows 추가: `PYTHONUTF8=1`(백엔드 stdout에 emoji가 있어 없으면 GBK 콘솔에서 바로 UnicodeEncodeError),
  `CREATE_NO_WINDOW`(검은 창을 띄우지 않음)

### 사전 의존성

- Node.js 18+, Rust, `lib/desktop_toolchain.env`와 같은 버전의 cargo-tauri(로컬에서는 `cargo install tauri-cli --locked --version <그 버전>` 가능). Desktop Build는 runner에서 CLI를 컴파일하지 않고, 그 파일에 적힌 공식 zip만 설치한 뒤 `lib/tauri_cli_checksums.env`로 검증합니다
- macOS: `aarch64-apple-darwin` target. Windows: MSVC 툴체인 + VS Build Tools
- 시스템에 Python / ffmpeg를 미리 설치할 **필요가 없습니다** —— 스크립트가 휴대용 버전을 가져옵니다

### 환경 변수

- `PIP_INDEX_URL`: pip 소스, 기본값은 칭화대 미러. CI에서는 `https://pypi.org/simple`로 설정
- `PBS_VERSION` / `PBS_PYTHON_VERSION`: `lib/desktop_download_pins.env`와 같아야 하며, 체크섬이 등록되지 않은 런타임으로 바꿀 수 없음
- `TAURI_SIGNING_PRIVATE_KEY` / `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`: updater 서명. 설정하지 않으면 `.sig`를 건너뜀
- `VITE_PUBLIC_SENTRY_DSN` / `SENTRY_DSN`: 오류 보고. 설정하지 않으면 no-op. 설명은 `docs/UPDATES_AND_SENTRY.md` 참고

## CI

Python wheel의 리소스와 인물 구도 검증: 기본 의존성과 `opencv-python-headless>=4.10`을 설치하고,
먼저 wheel을 빌드한 뒤 실행합니다:

```bash
python scripts/verify_python_wheel.py dist/autoclip_mcp-*-py3-none-any.whl --video backend/assets/example/source.mp4 --report /tmp/wheel-portrait.json
```

스크립트는 wheel을 소스 폴더 밖에 설치하고, ONNX와 MIT 라이선스를 확인한 뒤, 실제 영상에서 프레임을 뽑아 인터뷰 / 팟캐스트 두 가지 자르기 궤적을 만듭니다.
예전 작업의 구도 캐시를 읽지 않고 유료 모델을 호출하지 않습니다. CI는 매번 이 검사를 실행합니다.

`.github/workflows/desktop-build.yml`:
- `workflow_dispatch`: macOS만 또는 Windows만 빌드하도록 고를 수 있음
- `v*` tag: 두 플랫폼을 병렬로 빌드하고, `release` job이 산출물을 모아 GitHub Release에 올림(한 플랫폼이 실패해도 다른 플랫폼 업로드는 막지 않음)

## 커뮤니티 보드

`community_board.py`, `feature_signals.py`, `setup_community_board.py`는 공개 로드맵용이며 패키징에는 관여하지 않습니다. `ingest_app_feedback.py`는 앱 안 피드백을 Issue와 Discussions에 씁니다. 사용법은 `docs/COMMUNITY_BOARD.md`를 보세요.

## 개발 모드(패키징 없음)

Tauri 개발 모드를 바로 쓰며, 핫 리로드됩니다:
```bash
cd src-tauri && cargo tauri dev
```
(프런트엔드 :3000 + 백엔드 동적 포트, `backend_manager.rs`가 실행)
