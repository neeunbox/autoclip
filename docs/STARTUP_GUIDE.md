# 소스 Web 서비스 시작 안내

일반 사용자는 [README](README.md)의 데스크톱 앱을 먼저 쓰세요. 이 문서는 macOS/Linux 소스 개발용입니다. 컨테이너 배포는 [DOCKER.md](DOCKER.md), 데스크톱 패키징은 [BUILD_GUIDE.md](BUILD_GUIDE.md)를 보세요.

## 환경 준비

Python 3.11, Node.js 20, 그리고 쓸 수 있는 FFmpeg를 씁니다. CI는 Python 3.11 / Node.js 20을 쓰며, 프런트엔드 의존성은 `frontend/`에서만 관리합니다.

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
(cd frontend && npm ci)
cp env.example .env
```

`.env`를 고쳐 모델을 설정합니다. 설정 항목은 [env.example](../env.example)을 보세요. 단일 코어 구조에 SQLite 기반 다중 작업 배치 큐와 크기 제한 스레드 풀이 들어 있어, Redis와 Celery를 따로 설치하거나 실행할 필요가 없습니다.

## 시작과 관리

```bash
bash scripts/ops/start_autoclip.sh  # 앞에서 실행, Ctrl+C로 이번에 시작한 서비스를 멈춤
bash scripts/ops/quick_start.sh     # 같은 시작 흐름, 상태 확인을 통과하면 백그라운드로 전환
bash scripts/ops/status_autoclip.sh # 0이 아닌 상태를 돌려주면 서비스가 없거나 확인에 실패한 것
bash scripts/ops/stop_autoclip.sh   # 현재 checkout이 기록한 서비스와 하위 프로세스를 멈춤
```

스크립트는 자기가 있는 폴더에서 실행되므로 다른 폴더에서 불러도 됩니다. 백그라운드 모드는 `bash scripts/ops/start_autoclip.sh --detach`로도 쓸 수 있습니다. 기본 API는 `http://localhost:8000`, Web은 `http://localhost:3000`이며, `BACKEND_PORT` / `FRONTEND_PORT` 환경 변수로 바꿉니다. 시작 스크립트는 포트를 쓰는 다른 프로세스를 죽이지 않습니다. 어떤 서비스인지 확인한 뒤 포트 충돌을 처리하세요.

실행 기록은 `backend.pid` / `frontend.pid`와 해당 `.pid.json`에 저장되고, 로그는 `logs/`에 있습니다. 멈추기 전에 프로세스 명령, 작업 폴더, 생성 시간을 확인합니다. 소속을 확인할 수 없으면 오류를 내며, 다른 checkout의 Vite/Uvicorn 프로세스를 전역으로 찾아 끝내지 않습니다.

데이터베이스는 공용 초기화 함수가 만듭니다. 필요하면 `python init_database.py`를 실행할 수 있으며, 기존 데이터를 지우지 않습니다. 시작 실패를 데이터베이스 삭제로 해결하지 마세요.

## 수동 개발

가상 환경을 켜고 환경 변수를 설정한 뒤, 터미널을 따로 열어 각각 실행합니다.

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
(cd frontend && npm run dev -- --port 3000)
```

수동으로 시작한 프로세스에는 스크립트 PID 기록이 없으므로, 각 터미널에서 Ctrl+C로 멈추세요. 상태 스크립트는 기록된 프로세스와 API/Web 사용 가능 여부를 확인합니다. 작업 큐와 전사 진행 상황은 `logs/backend.log`와 프로젝트 페이지에서 보세요.

문제 해결은 [FAQ](FAQ.md), 진입점과 옛 파일 설명은 [저장소 폴더 설명](REPOSITORY_LAYOUT.md)을 보세요.
