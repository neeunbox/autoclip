# 보안 정책

보안 수정은 현재 `main`에 모으고, 이후 정식 버전을 통해 설치 파일 사용자에게 제공합니다. 이전 버전에는 따로 유지보수하는 브랜치가 없습니다. [Releases](https://github.com/zhouxiaoka/autoclip/releases)와 릴리스 노트를 보고 사용 중인 버전에 수정이 들어갔는지 확인해 주세요. 소스에 병합됐다고 해서 설치 파일이 배포된 것은 아닙니다.

## 문제 신고

이 프로젝트는 현재 GitHub 비공개 취약점 신고를 켜 두지 않았습니다. 관리자의 공개 연락 메일 [christine_zhouye@163.com](mailto:christine_zhouye@163.com)으로 비공개 연락할 수 있습니다. Issue로 연락할 때는 보안 연락이 필요하다는 것만 적고, 취약점 악용 단계, API Key, Cookie, 개인 소재, 키가 담긴 로그는 공개하지 마세요. 비공개 채널이 생긴 뒤에 영향받는 버전, 재현 조건, 민감 정보를 가린 증거를 보내 주세요.

이 프로젝트는 보안 전용 메일, 응답 기한, 제3자 감사 약속을 공개하지 않았습니다. 공개된 보안 정보는 [보안 공지](https://github.com/zhouxiaoka/autoclip/security/advisories), 릴리스 노트, 해당 수정 기록을 기준으로 합니다.

## 사용과 업데이트

데스크톱 앱과 기본 Docker 설정은 이 컴퓨터나 신뢰할 수 있는 네트워크용입니다. 공용 인터넷에 배포하려면 인증, TLS, 네트워크 접근 제어를 직접 설정해야 합니다. Redis, Flower, 보호되지 않은 백엔드 API를 그대로 공개하지 마세요. 제공업체 API Key를 앱 접속 비밀번호로 쓰지 마세요.

업그레이드 전에 데이터베이스, 프로젝트 파일, 설정을 백업하세요. 소스로 배포할 때는 `requirements.txt`대로 Python 의존성을 설치하고 `frontend/`에서 `npm ci`를 실행합니다. 제한 없는 업그레이드나 자동 수정 명령으로 프로젝트의 의존성 버전을 우회하지 마세요. 자세한 시작·백업 절차는 [DOCKER.md](docs/DOCKER.md)와 [STARTUP_GUIDE.md](docs/STARTUP_GUIDE.md)를 보세요.
