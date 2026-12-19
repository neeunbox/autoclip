# Docker 배포와 문제 해결

[English](DOCKER.en.md) · [첫 화면으로](../README.md) · [자주 묻는 질문](FAQ.md)

Linux, Intel Mac, 서버, 또는 Web 화면을 쓰고 싶은 사용자에게 맞습니다. Docker와 Docker Compose v2가 필요하며, 명령은 `docker compose`를 씁니다. 영상, 모델, 캐시, 내보낸 파일이 디스크를 더 차지하므로 소재 규모에 맞게 공간을 남겨 두세요.

## 처음 실행

```bash
git clone https://github.com/zhouxiaoka/autoclip.git
cd autoclip
cp env.example .env
```

`.env`를 고쳐 `LLM_PROVIDER`, `API_MODEL_NAME`과 해당 API Key를 설정합니다. 실행한 뒤 Web 설정 화면에서 설정해도 됩니다. 예:

```dotenv
LLM_PROVIDER=dashscope
API_MODEL_NAME=qwen-plus
API_DASHSCOPE_API_KEY=your_api_key
```

모델을 쓸 수 있는지는 공급자와 계정 권한에 달려 있습니다. 설정 화면에 저장한 모델 설정이 환경 변수보다 우선할 수 있으니, 공급자를 바꾼 뒤에는 연결을 테스트하고 저장하세요.

```bash
mkdir -p data logs uploads
docker compose build
docker compose run --rm --no-deps --user root --entrypoint sh autoclip -c 'chown -R autoclip:autoclip /app/data /app/logs /app/uploads'
docker compose up -d
docker compose ps
```

폴더 소유권 명령은 이미지 안의 `autoclip` 사용자가 프로젝트에 연결된 세 폴더에 쓸 수 있게 하며, 특히 Linux에서 필요합니다. 이 명령은 해당 폴더와 내용의 파일 소유권을 바꿉니다. 새로 배포할 때는 빈 폴더에서 먼저 해 두면 됩니다. 권한을 `777`로 바꿀 필요는 없습니다.

| 입구 | 기본 주소 |
| --- | --- |
| Web 화면 | [http://localhost:3000](http://localhost:3000) |
| API 문서 | [http://localhost:8000/docs](http://localhost:8000/docs) |
| 상태 확인 | [http://localhost:8000/api/v1/health/](http://localhost:8000/api/v1/health/) |

기본 구성은 `autoclip` 메인 컨테이너 하나만 실행하며, 내장 SQLite로 여러 작업의 일괄 대기열 저장, 중단 후 이어 실행, 크기가 제한된 스레드 풀 예약을 처리합니다(외부 Redis, Celery, Flower에 더 이상 의존하지 않음). 포트는 기본적으로 `127.0.0.1`에 묶여(`${AUTOCLIP_BIND_HOST:-127.0.0.1}`) 클라우드 서버가 기본 상태로 공개 인터넷에 노출되지 않게 합니다. 내부망이나 원격 접속이 필요하면 `.env`에서 `AUTOCLIP_BIND_HOST=0.0.0.0`을 명시하고 강력한 무작위 `AUTOCLIP_API_TOKEN`을 설정하세요(Token이 없으면 이 PC가 아닌 곳에서 `/api/v1/settings/*`에 접근할 때 `403`을 돌려줍니다. 설정한 뒤에는 `Authorization: Bearer <token>` 또는 `X-AutoClip-Token`으로 인증해야 합니다). Token 없이 도메인 주소로 접속하면 그 주소를 `AUTOCLIP_ALLOWED_ORIGINS`에 등록해야 합니다(`localhost`와 IP 주소는 등록하지 않아도 됩니다).

운영 이미지는 백엔드가 패키징된 프런트엔드와 API를 함께 제공하며, 컨테이너 안에서 8000을 듣습니다. 호스트의 3000과 8000은 모두 이 포트로 연결됩니다. 페이지는 같은 출처의 `/api/v1`을 쓰므로 호스트 포트를 바꿔도 프런트엔드를 다시 빌드할 필요가 없습니다. 대기열 준비 상태는 `curl -f http://localhost:8000/api/v1/studio/readiness`로 확인할 수 있습니다.

## MCP 연결

이미지에는 stdio MCP 서비스가 들어 있어, 이 PC의 MCP 클라이언트가 실행 중인 컨테이너를 통해 연결할 수 있습니다:

```json
{
  "mcpServers": {
    "autoclip": {
      "command": "docker",
      "args": ["exec", "-i", "autoclip-app", "python", "-m", "backend.mcp_server"]
    }
  }
}
```

OrbStack에서는 `args`의 `exec` 앞에 `"--context", "orbstack"`을 넣을 수 있습니다. 컨테이너 이름을 바꿨다면 `autoclip-app`을 바꿔 주세요. `-i`를 쓰고 `-t`는 붙이지 않습니다. 이 방식은 stdio이며 HTTP `/mcp` 주소를 제공하지 않습니다. Compose의 `AUTOCLIP_DATA_DIR=/app/data` 덕분에 MCP와 Web이 저장된 설정과 프로젝트를 함께 씁니다. 소재 경로는 컨테이너에서 보이는 경로여야 합니다. 백그라운드 작업 하나가 끝날 때까지 MCP 클라이언트 연결을 유지해야 합니다.

## 모델과 자막

지원하는 공급자와 환경 변수는 [env.example](../env.example)과 [docker-compose.yml](../docker-compose.yml)을 기준으로 합니다. Web 설정 화면에서 모델 설정을 저장할 수 있으므로 환경 변수에만 의존할 필요는 없습니다.

로컬 모델은 호스트에서 실행해야 합니다. Docker Desktop에서 호스트의 Ollama에 접속하는 예:

```dotenv
LLM_PROVIDER=ollama
OPENAI_BASE_URL=http://host.docker.internal:11434/v1
API_MODEL_NAME=qwen2.5:7b
```

Linux Docker Engine에서는 `autoclip` 서비스 아래에 다음을 넣어야 할 수 있습니다:

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

이 호스트 이름이 해석된다고 해서 모델에 연결된다는 보장은 없습니다. 호스트의 모델 서비스가 컨테이너에서 접근할 수 있는 인터페이스를 듣고 있어야 하며, 방화벽도 그 연결을 허용해야 합니다. 컨테이너 안의 `localhost`로는 호스트의 모델 서비스에 접근할 수 없습니다. 환경 변수나 구성을 바꾼 뒤에는 `docker compose up -d`를 실행해 영향을 받는 컨테이너를 다시 만드세요. 설정 화면에 예전 주소를 저장해 두었다면 그것도 함께 고쳐야 합니다.

자막이 없는 영상은 로컬 전사 구성 요소와 모델을 준비해야 합니다. 처음 설치는 시간이 걸리므로, 먼저 로컬 영상과 SRT로 주요 흐름을 확인해 보길 권합니다. 자세한 내용은 [설치 안내](USER_INSTALLATION_GUIDE.md)를 보세요.

## 문제 해결

```bash
docker compose ps
docker compose logs --tail=100 autoclip
curl -f http://localhost:8000/api/v1/health/
```

| 증상 | 확인할 것 |
| --- | --- |
| 페이지가 열리지 않음 | `autoclip`이 실행 중인지, 3000 / 8000 포트를 다른 프로세스가 쓰고 있지 않은지 |
| 프로젝트가 계속 대기 중 | 저장된 일괄 대기열이 일시 정지 상태인지(`/api/v1/studio/import-queue`)와 앞선 작업의 로그 |
| Permission denied / 데이터베이스 읽기 전용 | `data/`, `logs/`, `uploads/`에 컨테이너 사용자가 쓸 수 있는지 |
| 모델 테스트 실패 | 공급자, 모델 이름, API Key, 저장된 Base URL. 로컬 모델에 컨테이너에서 접근할 수 있는지 |
| 클립이 생성되지 않음 | 자막, 분석, 채점, 내보내기 단계 순서로 확인, [FAQ](FAQ.md) 참고 |

호스트 포트를 바꿀 때는 연결의 왼쪽만 바꾸고(예: `"3001:8000"`), 새 호스트 포트로 접속하세요. 실행 문제를 해결하려고 데이터베이스를 지우지 마세요.

## 데이터와 백업

기본 Compose는 `autoclip_data`라는 영상 데이터 볼륨이 아니라 연결된 폴더를 씁니다:

| 호스트 | 컨테이너 | 내용 |
| --- | --- | --- |
| `./data` | `/app/data` | 데이터베이스, 프로젝트, 설정 등 |
| `./logs` | `/app/logs` | 로그 |
| `./uploads` | `/app/uploads` | 업로드한 파일 |

백업 전에는 작업이 끝나길 기다려 서비스를 멈춘 뒤, 세 폴더와 `.env`를 복사합니다:

```bash
docker compose stop
tar -czf "../autoclip-backup-$(date +%Y%m%d-%H%M%S).tar.gz" data logs uploads .env
docker compose start
```

백업에는 로컬 영상과 키가 들어 있을 수 있는 설정이 포함되므로 관리되는 곳에 보관하세요. 복원 전에는 서비스를 멈추고 현재 폴더의 사본을 남긴 뒤, 데이터를 복원하고 파일 소유권을 확인하세요. 하나뿐인 데이터를 바로 덮어쓰지 마세요.

## 호환 스크립트

루트 폴더 스크립트도 여전히 쓸 수 있으며, 실제 로직은 `scripts/runtime/docker.sh`에 모여 있습니다:

```bash
./docker-start.sh               # 운영 구성, 빌드 후 실행
./docker-start.sh dev           # 개발 구성
./docker-status.sh dev          # 같은 개발 프로젝트의 모든 서비스 확인
./docker-stop.sh dev            # 개발 컨테이너 중지, 데이터 유지
./docker-stop.sh dev --cleanup  # 개발 컨테이너와 네트워크 제거, 연결 데이터와 이름 있는 볼륨은 유지
```

`--no-build`는 이미 있는 이미지로 실행할 때 씁니다. 상태 확인은 컨테이너가 없거나, 종료됐거나, 아직 정상이 아니면 0이 아닌 값을 돌려줍니다. 예전의 `--force` 전체 정리 입구는 제거했습니다. 스크립트는 다른 프로젝트의 컨테이너, 이미지, 볼륨을 정리하지 않습니다. 실행 성공은 컨테이너가 만들어졌다는 뜻일 뿐이므로, 서비스가 정상인지는 상태 명령으로 다시 확인하세요.

## 업데이트와 중지

백업한 뒤 소스를 업데이트하고 다시 빌드합니다. 로컬 변경이 있으면 먼저 `git status`를 확인해 처리하고, 강제로 덮어쓰지 마세요.

```bash
git pull --ff-only
docker compose up -d --build --remove-orphans
```

잠시 멈출 때는 `docker compose stop`, 컨테이너를 지우되 연결 데이터는 남길 때는 `docker compose down`을 씁니다. 평소 재시작에 `--volumes`를 붙이지 마세요.

## 개발 모드

[개발 구성](../docker/docker-compose.dev.yml)은 소스 개발용입니다. 운영 구성과 같은 포트를 쓸 수 있으므로 동시에 실행하지 마세요:

```bash
docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml logs -f
```

더 많은 문제 해결은 [FAQ](FAQ.md)를, 버전 변경은 [Releases](https://github.com/zhouxiaoka/autoclip/releases)를 보세요.
