# 기여 안내

> English version: [CONTRIBUTING.en.md](CONTRIBUTING.en.md)

AutoClip은 버그 수정, 문서·번역 개선, 범위가 확정된 기능 기여를 받습니다. 처음 참여한다면 [README](../README.md), [저장소 폴더 설명](../docs/REPOSITORY_LAYOUT.md), [제품 로드맵](../docs/ROADMAP.md)을 먼저 보세요. 개인이 여가 시간에 관리하므로 답변 시간은 일정하지 않습니다.

## 먼저 피드백 창구를 고르세요

- 재현 가능한 버그: [Bug 보고](https://github.com/zhouxiaoka/autoclip/issues/new/choose). 실제 버전 또는 소스 커밋, 플랫폼, 관련 모델, 재현 절차, 기대 결과와 실제 결과, 민감 정보를 지운 로그를 적어 주세요.
- 사용 질문: [Q&A](https://github.com/zhouxiaoka/autoclip/discussions/categories/q-a). 먼저 [FAQ](../docs/FAQ.md)와 [알려진 문제](https://github.com/zhouxiaoka/autoclip/issues/96)를 확인하세요.
- 새 아이디어와 기능 제안: [Ideas](https://github.com/zhouxiaoka/autoclip/discussions/categories/ideas). 사용 상황과 겪은 문제를 설명해 주세요. 큰 기능은 범위를 먼저 논의한 뒤 구현을 시작합니다.
- 보안 문제: [SECURITY.md](SECURITY.md)에 따라 비공개로 연락하고, 공개 글에 취약점 세부 내용이나 자격 증명을 올리지 마세요.

Discussions의 아이디어는 개발 약속이 아닙니다. 확정된 작업만 Issue와 로드맵에 들어갑니다. [커뮤니티 보드](../docs/COMMUNITY_BOARD.md)를 보세요.

## 개발 환경 준비

이 저장소를 Fork하고 자신의 Fork를 클론한 뒤 upstream을 추가합니다.

```bash
cd autoclip
git remote add upstream https://github.com/zhouxiaoka/autoclip.git
git fetch upstream
git switch -c fix/your-change upstream/main
```

소스 Web 환경은 [STARTUP_GUIDE.md](../docs/STARTUP_GUIDE.md)를 기준으로 합니다. 현재 CI는 Python 3.11과 Node.js 20을 검증합니다. Python 의존성은 루트 폴더의 `requirements.txt`에 모여 있고, Node 의존성은 `frontend/`에만 있습니다. 설치할 때는 잠긴 의존성을 씁니다.

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
(cd frontend && npm ci)
cp env.example .env
```

위 명령은 macOS/Linux용입니다. Windows 데스크톱 개발과 패키징은 [BUILD_GUIDE.md](../docs/BUILD_GUIDE.md)와 [scripts/README.md](../scripts/README.md)에 따라 도구를 준비하고, POSIX Web 실행 스크립트를 그대로 쓰지 마세요.

Web 개발에는 Redis가 필요하며, 준비한 뒤 `./start_autoclip.sh`를 씁니다. 관리 명령과 수동 실행 방법은 실행 안내를 보세요. 데스크톱 백엔드는 Tauri가 관리하며 진입점은 `backend/desktop_main.py`입니다. 컨테이너 배포는 [DOCKER.md](../docs/DOCKER.md), CLI/MCP는 [해당 안내](../docs/CLI_AND_MCP.md)를 보세요.

## 수정과 검증

변경은 한 가지에 집중하고, 관련 모듈의 기존 구조와 이름 규칙을 따르세요. 어떤 문제를 해결했는지, 어떤 조건에서 그 문제가 생기는지 설명해 주세요. UI 수정은 [DESIGN.md](../docs/DESIGN.md)를 따르고, 동작이 바뀌면 스크린숏이나 조작 설명을 붙여 주세요. 번역 수정은 [번역 관리](../docs/i18n.md)를 따릅니다.

전체 품질 및 설치 파일 검수 요구 사항은 [테스트 검수 워크플로](../docs/TESTING_ACCEPTANCE.md)를 보세요. 제출 전에 `requirements-test.txt`를 설치하고, 격리된 데이터 폴더에서 통합 진입점을 실행합니다. 보고서는 저장소 밖에 써서 테스트 기록이 소스에 섞이지 않게 합니다.

```bash
python scripts/quality_gate.py --report /absolute/local/evidence/quality.json
```

운영 버그의 회귀 테스트는 옛 코드에서 실패하고 수정 후 통과함을 보여야 합니다. CI가 모두 초록이어도 최종 설치 파일 검수까지 거쳐야 배포 가능한 버전이 됩니다. 부분 검증 명령은 아래와 같습니다.

`scripts/ci_guards.py`는 contracts 그룹에 들어 있으며, 제출 전에 따로 실행할 수 있습니다. 테스트 파일 이름을 리뷰 차수로 짓지 마세요. 제품 코드와 테스트의 주석·docstring에는 이유만 쓰고 리뷰 번호는 쓰지 않습니다. 제품 코드의 오류 코드 리터럴은 `event_catalog.json`과 기존 `failure_codes.require_code`를 통과해야 합니다. PR의 job summary는 제품, 테스트, 문서의 줄 수 변화를 나눠 보여 주며, 표시만 하고 막지는 않습니다.

백엔드 테스트는 저장소 루트에서 실행합니다.

```bash
python -m pytest backend/tests -q
# 개발 중에는 변경과 관련된 기존 테스트 파일부터 실행해도 됩니다
```

프런트엔드 검증은 `frontend/package.json`의 실제 스크립트를 씁니다.

```bash
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

CI의 백엔드 lint는 Ruff를 쓰며 현재는 막지 않는 검사입니다. 테스트와 프런트엔드 검사는 통과해야 합니다. 프로젝트에는 Black, isort, Prettier 통합 설정이 없으니, 관계없는 수정 때문에 저장소 전체를 다시 포맷하지 마세요. 재현 가능한 코드 버그를 고칠 때는 의미 있는 회귀 테스트를 추가하세요. 문서만 고쳤다면 명령, 링크, 해당 구현만 확인하면 됩니다.

실행, Docker, 데스크톱 설치, 플랫폼 차이에 관련된 변경은 영향을 받는 경로를 검증하고 플랫폼과 결과를 기록해야 합니다. CI 통과가 설치 파일의 화면 검수나 실제 영상 제작 검수를 마쳤다는 뜻은 아니며, 배포는 반드시 [RELEASE_CHECKLIST.md](../docs/RELEASE_CHECKLIST.md)를 따라야 합니다.

## Pull Request 제출

먼저 변경 내용을 확인한 뒤 파일별로 추가합니다. 아래 예시는 `git add -p`로 기존 파일의 수정을 고르며, 새 파일은 실제 경로로 추가해야 합니다. 커밋 제목에는 `fix:`, `feat:`, `docs:`, `refactor:`, `test:`, `chore:`를 쓸 수 있으며, 구체적인 변화를 짧게 적습니다. 브랜치를 푸시한 뒤 이 저장소의 `main`으로 PR을 엽니다.

```bash
git add -p
git commit -m "fix: describe the problem being resolved"
git push -u origin fix/your-change
```

[PR 템플릿](PULL_REQUEST_TEMPLATE.md)에 따라 문제, 최종 동작, 검증 결과를 설명하고, 관련 Issue가 있으면 링크를 붙여 주세요. 검증하지 못한 플랫폼이나 단계는 분명히 적어서, 실행하지 않은 검사를 통과로 표시하지 않게 하세요. `.env`, API Key, Cookie, 개인 소재, 실행 데이터베이스, 모델 캐시, 빌드 결과물은 커밋하지 마세요. 파일 보관 규칙은 [보관 규칙](../docs/REPOSITORY_ARCHIVE_POLICY.md)을 보세요.

리뷰 피드백을 받으면 같은 PR에서 고칩니다. 큰 방향 변경은 해당 논의에서 먼저 설명하고, 관계없는 변경을 섞지 마세요. 소스 병합과 정식 설치 파일 배포는 다른 단계이며, 배포 정보는 [Releases](https://github.com/zhouxiaoka/autoclip/releases)를 기준으로 합니다.

## 커뮤니티와 연락

다른 참여자를 존중하고, 문제와 근거를 중심으로 논의해 주세요. 괴롭힘, 인신공격, 다른 사람의 개인 정보 공개는 받아들이지 않습니다. 일반 질문은 커뮤니티 창구를 먼저 이용하고, 비공개 연락은 [christine_zhouye@163.com](mailto:christine_zhouye@163.com)으로 보내 주세요.
