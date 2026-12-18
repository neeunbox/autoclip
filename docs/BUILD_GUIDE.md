# 🚀 AutoClip Desktop 빌드 안내

데스크톱 클라이언트 패키징 경로는 **하나**뿐입니다: python-build-standalone(PBS). 휴대용 Python 런타임,
백엔드 소스, 정적 ffmpeg/ffprobe를 모두 `.app`에 넣으므로 사용자 컴퓨터에 **Python이나 ffmpeg를 미리 설치할 필요가 없습니다**.

> 예전 PyInstaller / prepare_resources 경로(와 그에 딸린 6개 이상의 CI 워크플로)는 쓸 수 있는 패키지를 한 번도 만들지 못해 모두 지웠습니다.

## 로컬 빌드(macOS Apple Silicon)

```bash
./scripts/build_macos_arm.sh
```

결과물:
```
src-tauri/target/release/bundle/macos/
├── AutoClip Desktop.app                    # 앱 패키지(~550M)
└── AutoClip Desktop_1.0.0_aarch64.dmg      # DMG 설치 파일(~260M)
```

스크립트 단계별 설명은 [`scripts/README.md`](scripts/README.md)를 보세요.

### 사전 준비

| 도구 | 버전 | 설명 |
|------|------|------|
| Node.js | 18+ | 프런트엔드 빌드 |
| Rust | stable | `aarch64-apple-darwin` target 포함 |
| cargo-tauri | 2.x | `cargo install tauri-cli` |

시스템에 Python / ffmpeg를 미리 설치할 **필요가 없습니다** —— 스크립트가 휴대용 버전을 가져옵니다(첫 빌드 때 내려받아 `build/`에 캐시함).

## CI / 배포(GitHub Actions)

`.github/workflows/desktop-build.yml`이 같은 `build_macos_arm.sh`를 실행합니다.

```bash
# 수동 실행: 저장소 페이지 → Actions → "Desktop Build (macOS arm64)" → Run workflow

# 또는 tag를 찍어 실행하면 DMG를 GitHub Release에 자동으로 붙임:
git tag v1.0.0
git push origin v1.0.0
```

## 설치와 첫 실행

DMG는 ad-hoc 서명(Apple 공증 안 함)이므로:

1. DMG를 더블클릭하고 `AutoClip Desktop`을 Applications로 끌어다 놓습니다
2. **처음 열 때 앱을 오른쪽 클릭 → 「열기」를 골라** Gatekeeper를 우회합니다
3. 백엔드가 자동으로 시작되고 `~/Library/Application Support/AutoClip`에 데이터 폴더를 만듭니다

## 문제 해결

명령줄에서 앱을 바로 실행해 백엔드 출력을 봅니다.
```bash
'/Applications/AutoClip Desktop.app/Contents/MacOS/autoclip-desktop'
```
`Backend started on port: XXXXX`와 `Application startup complete`가 보여야 합니다.

| 증상 | 확인 |
|------|------|
| `ModuleNotFoundError: No module named 'X'` | `X`를 `requirements.txt`에 넣고 다시 빌드(빌드 때 의존성 검사가 이미 막았어야 하므로 보통은 생기지 않음)|
| 창이 검은 화면 | 프런트엔드가 마운트되지 않음. WebView 콘솔을 봄. 대개 패키징/리소스 문제 |
| 영상 처리 실패 | `Contents/Resources/resources/ffmpeg/{ffmpeg,ffprobe}`가 있고 실행 가능한지 확인 |
| 빌드 실패 후 처음부터 다시 | `rm -rf src-tauri/target build/pbs-cache build/ffmpeg-cache` 뒤 다시 실행(다시 내려받음)|

## 알려진 제한

- Apple Silicon(arm64)만 지원. 아직 Intel / Windows / Linux 패키지 없음
- ad-hoc 서명, 공증 안 함. 처음에는 오른쪽 클릭으로 열어야 함
