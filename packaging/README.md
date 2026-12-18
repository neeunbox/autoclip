# 데스크톱 패키지 관리자 매니페스트

`homebrew/autoclip.rb`와 `winget/*.yaml`은 현재 버전의 로컬 스냅숏입니다. `templates/`에서 레시피를 고친 뒤 동기화 스크립트로 스냅숏을 갱신합니다. WinGet은 다중 파일 형식(version, installer, en-US 기본 언어, zh-CN 추가 언어)을 씁니다. 생성기는 GitHub를 읽기만 하며 브랜치, tag, Release, PR을 만들지 않습니다.

**공개된 안정 버전 하나 동기화.** 저장소 루트에서 실행합니다(Python 3.11+, GitHub Release를 읽을 수 있는 `gh`가 PATH에 있어야 함).

```bash
python3 scripts/update_pkg_manifests.py --version 1.7.3
python3 scripts/update_pkg_manifests.py --version 1.7.3 --check
```

v1.7.5가 정식 출시되고 대상 자산 업로드가 끝나면 버전 번호를 `1.7.5`로 바꾸면 됩니다. `--output-dir PATH`를 주면 다른 폴더에서 미리 돌려 볼 수 있습니다. 스크립트는 안정 tag, 소스 커밋, provenance 파일 자체의 Release digest, 두 설치 파일의 정확한 파일 이름·공식 URL·SHA-256을 확인합니다. 자산 누락, digest 누락, 중복, 초안, 사전 릴리스, 검증 충돌은 모두 매니페스트를 갱신하기 전에 오류를 냅니다. 이전 버전의 해시를 재사용하지 않습니다. provenance 계약이 없는 옛 버전도 생성을 거부합니다. 정상 동기화는 `reports/vVERSION-hashes.json`을 만듭니다. `--check`는 매니페스트 다섯 개의 바이트가 같은지만 확인합니다.

**바이너리 재계산.** 기본적으로 큰 파일 두 개를 내려받을 필요는 없습니다. 바이트 단위 증거를 남기려면 Release에서 정식 자산을 받아 폴더를 넘깁니다.

```bash
version=1.7.3
assets=$(mktemp -d)
gh release download "v$version" -R zhouxiaoka/autoclip -p '*.dmg' -p '*-setup.exe' -D "$assets"
python3 scripts/update_pkg_manifests.py --version "$version" --asset-dir "$assets"
```

**규칙과 검증.**

- Homebrew Cask는 Ruby DSL이며 별도의 JSON Schema가 없습니다. [Cask Cookbook](https://docs.brew.sh/Cask-Cookbook)과 실제 Homebrew 로드, `brew style --cask`, `brew audit --cask --strict`를 기준으로 합니다. `livecheck`는 GitHub 최신 안정 Release를 추적합니다. Cask는 macOS arm64만 지원합니다. 일반 제거는 app을 지우고, 명시적 `--zap`은 데스크톱 bundle ID 전용 상태를 지웁니다. 공유 프로젝트, 데이터베이스, CLI 데이터가 있는 `~/Library/Application Support/AutoClip`은 정리 대상에 넣지 않습니다.
- WinGet 파일 네 종류는 각각 [Microsoft 1.6.0 JSON Schema 고정 리비전](https://github.com/microsoft/winget-cli/tree/36a56314370770cee3d411bf42578909fdfadf70/schemas/JSON/manifests/v1.6.0)으로 검증합니다. 원문과 라이선스는 저장소에 함께 들어 있어 pytest가 온라인으로 schema를 받을 필요가 없습니다. 설치 대상은 x64, NSIS, 현재 사용자입니다. v1.7.3은 2개 언어 설치 선택 창을 켜므로 무음·비대화 요청 모두 대문자 `/S`를 씁니다. 진행 화면은 보장하지 않습니다. 제어판 Publisher는 고정된 Tauri 패키저의 기본값 `autoclip`을 쓰며, WinGet 패키지 ID `zhouxiaoka.AutoClip`과는 다른 필드입니다.
- 앞으로 설치 프로그램, 설치 범위, 서명, 등록 정보를 바꿀 때는 먼저 템플릿을 고치고 실제 패키지를 다시 확인한 뒤 동기화합니다. 버전 번호만 바꿔서는 설치 방식 변화를 감지하지 못합니다.

```bash
python3 -m pip install -r packaging/requirements-test.txt
python3 -m pytest -q -rs packaging/tests
```

macOS에서는 생성된 `autoclip.rb`를 직접 신뢰하는 로컬 tap의 `Casks/a/`에 넣고 `AUTOCLIP_TEST_CASK=owner/tap/autoclip`을 설정한 뒤 pytest를 실행합니다. `AUTOCLIP_BREW`로 별도 Homebrew 실행 파일을 지정할 수 있습니다. 테스트는 tap의 파일이 작업 트리와 바이트 단위로 같은지 비교한 뒤 공식 검증을 실행합니다. 업데이트 감지만 따로 확인하려면 `brew livecheck --cask --json owner/tap/autoclip`을 씁니다.

Windows에서는 `winget validate --manifest packaging/winget`을 바로 실행할 수 있습니다. PATH에 winget이 있으면 pytest도 이 항목을 자동으로 실행합니다. 현재 폴더는 로컬용 평면 구조입니다. 나중에 커뮤니티 저장소에 제출하기로 하면 YAML 네 개를 함께 `manifests/z/zhouxiaoka/AutoClip/<version>/`에 둡니다. 이번에 실제로 확인한 항목은 [v1.7.3 검증 보고서](reports/v1.7.3-validation.md)를 봅니다.
