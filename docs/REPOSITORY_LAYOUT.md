# 저장소 폴더 구조와 예전 파일의 용도

수정 시각이 최근이라고 유효한 것은 아닙니다. 파일을 지워도 되는지는 Dockerfile / CI / 문서 / 코드가 아직 참조하는지, 그리고 동작이 현재 구현과 맞는지로 판단합니다. 이번 확인 날짜: 2026-09-30. 범위는 루트 진입점, 빌드 설정, 자주 쓰는 설치/개발 문서이며, 모든 업무 문서를 하나씩 검수하지는 않았습니다.

## 현재 유지보수하는 진입점

| 폴더 / 파일 | 현재 용도 |
| --- | --- |
| `frontend/` | Web과 데스크톱이 함께 쓰는 UI, 유일한 Node 의존성과 잠금 파일 |
| `backend/` | Web, 데스크톱, CLI, MCP와 받아쓰기/편집 처리 |
| `src-tauri/` | 데스크톱 호스트와 Rust 설정. 빌드는 `cargo tauri` 사용 |
| `scripts/` | 빌드, 검증, 커뮤니티 관리, 공용 실행 관리 로직 |
| `docs/README.md` | 사용·개발 문서 목차 |
| `requirements.txt` / `pyproject.toml` | Python 의존성과 CLI/MCP 패키지 진입점. 중복 파일이 아님 |
| `Dockerfile*` / `docker-compose*.yml` | 운영 Web용과 소스 개발용의 서로 다른 컨테이너 경로 |
| `data/` / `logs/` / `uploads/` | 로컬 실행 데이터. 소스로 커밋하지 않음 |

## 스크린샷에 보이는 예전 파일 처리

| 파일 | 확인 결과와 처리 |
| --- | --- |
| `docker-entrypoint.sh` | 운영 이미지가 아직 ENTRYPOINT로 사용합니다. 유지하고 공용 데이터베이스 초기화를 쓰도록 바꿨습니다. Redis 실패는 분명히 오류로 알리고, 거짓인 "SQLite가 broker를 대신함" 안내는 지웠습니다. |
| `docker-dev-entrypoint.sh` | 개발 이미지 진입점이 Compose 안의 다른 명령에 덮여 있었습니다. 유지하고 유일한 진입점으로 되돌렸으며, 빌드 때 소스를 복사하기 전에 build를 실행하던 문제, `sh`에서 `source`를 쓰던 문제, Worker가 지원하지 않는 `--reload` 등을 고쳤습니다. |
| `docker-start/status/stop.sh` | 원래 구현은 Compose v1만 지원했고, 개발 모드에서 잘못된 설정을 골랐으며, 상태 표시와 정리 범위가 실제와 달랐습니다. 호환용 전달 스크립트로 바꿔 `scripts/runtime/docker.sh`를 함께 쓰고, 선택한 프로젝트만 관리합니다. |
| `init_database.py` | 수동 관리 진입점으로 아직 쓸모가 있지만, 테이블을 중복 생성하고 없는 시작 스크립트를 안내했습니다. 공용 초기화 진입점으로 유지하며, import할 때 작업 폴더를 바꾸지 않고 실패하면 0이 아닌 값을 돌려줍니다. |
| `status_autoclip.sh` / `stop_autoclip.sh` | 시작 안내서가 아직 씁니다. 호환용 전달 스크립트로 바꿔 현재 checkout의 프로세스 소유와 생성 시각을 확인하며, 더 이상 전역 `pkill`을 쓰지 않습니다. |
| `start_autoclip.sh` / `quick_start.sh` | Web 소스 개발에 아직 필요합니다. 구현을 `scripts/runtime/start.sh`로 옮겨 시작 로직을 합쳤고, 빠른 진입점은 백그라운드 모드만 맡습니다. 실패했는데 시작 성공이라고 말하지 않습니다. |
| `CONTRIBUTING.md` / `.github/` 커뮤니티 템플릿 | 기여 안내는 계속 관리해야 합니다. 현재 CI에 맞춰 테스트 명령과 도구 요구 사항을 고치고 PR 템플릿을 추가했습니다. 커뮤니티 양식은 더 이상 예전 버전 번호와 오래된 공급자 목록에 기대지 않습니다. |
| `SECURITY.md` | 원래 파일에 임시 이메일, 가짜 CVE, 오래된 지원 표, 지키지 않은 약속이 있었습니다. 실제 유지보수와 연락 정책으로 다시 썼습니다. |

파일 이름을 그대로 둔 것은 기존 명령, 북마크, 사용 습관이 계속 통하게 하기 위해서입니다. 구현은 한 벌만 유지합니다. 데스크톱 클라이언트 사용자는 이 Web 관리 스크립트를 직접 실행할 필요가 없습니다.

## 지운 중복 파일

- 루트 `package.json` / `package-lock.json`: 예전 Tauri 2 RC CLI만 들어 있었고, 현재 스크립트와 CI는 Cargo를 씁니다. Node 의존성은 `frontend/`로 모았습니다.
- `install_llm_dependencies.py`: SDK는 이미 `requirements.txt`에 고정 버전으로 들어 있습니다. 예전 설치기는 따로 제약 없이 업그레이드했고, 실패해도 성공을 돌려줬습니다.
- `check_whisper_status.sh` / `scripts/monitor_whisper.py`: 시스템 명령줄로 Whisper 작업을 추측해 "중복" 프로세스를 전역으로 끝냈으며, 현재 프로세스 안의 받아쓰기와 SenseVoice 하위 프로세스의 실제 작업 상태를 나타내지 못했습니다. 작업 상태는 프로젝트 화면과 처리 로그를 기준으로 봅니다.

## 문서와 기록

- 현재 작업 진입점: 루트 README, STARTUP_GUIDE, DOCKER, BUILD_GUIDE, RELEASE_CHECKLIST, 그리고 `docs/README.md` 목차.
- 연구 노트는 `docs/research/`에 있습니다. 2026-10-09 짧은 영상 조회수 노트는 `docs/research/2026-10-what-drives-views/`를 보세요.
- QUICK_START_GUIDE, QUICK_REFERENCE, MULTI_LLM_PROVIDER_GUIDE는 원래 링크를 유지하되 현재 안내서를 가리켜, 서로 어긋나는 사본을 관리하지 않게 했습니다.
- DEVELOPER_GUIDE는 템플릿 저장소 주소와 없는 빌드 경로를 지우고, 실제 유지보수 진입점을 참조합니다.
- SYSTEM_REBUILD_GUIDE는 과거 문제 해결 기록으로 표시했습니다. HANDOFF 아래 예전 스냅숏, CHANGELOG, 기존 검수 기록은 추적 가능한 증거로 남기며, 현재 작업 절차로 쓰지 않습니다.
- 임시 백업, 키, 내려받은 모델, 결과물은 [보관 규칙](REPOSITORY_ARCHIVE_POLICY.md)에 따라 Git 밖에 두며, 이번 정리 때문에 사용자 컴퓨터의 데이터를 지우면 안 됩니다.

앞으로 파일을 정리할 때는 먼저 참조를 고치고 영향을 받는 경로를 검증한 다음, 쓸모없는 구현을 지웁니다. GitHub의 `last year` 표시만 보고 판단하지 마세요.
