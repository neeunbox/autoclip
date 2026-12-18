# 멀티 모델 설정 가이드(호환용 입구)

이 페이지는 기존 링크를 위해 남겨 둡니다. 현재 설명은 [AI 모델 설정](AI_MODEL_CONFIGURATION.md)에서 한곳으로 관리합니다. 지원 서비스, 환경 변수, 모델은 그 가이드, 설정 화면, [env.example](../env.example)을 기준으로 합니다.

Python 제공자 SDK는 버전이 고정된 `requirements.txt`에 이미 들어 있어 설치 스크립트를 따로 실행할 필요가 없습니다.

```bash
python -m pip install -r requirements.txt
```

소스 실행은 [STARTUP_GUIDE.md](STARTUP_GUIDE.md), 컨테이너 배포는 [DOCKER.md](DOCKER.md)를 봅니다. 옛 가이드의 `python backend/main.py`는 쓰지 말고, SDK를 제약 없이 따로 업그레이드하지도 않습니다.
