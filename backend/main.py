"""FastAPI 앱 진입점 - 웹 모드"""

import logging
from backend.app_factory import create_app

# 앱 인스턴스를 생성한다
app = create_app(mode="web")

logger = logging.getLogger(__name__)

def build_server(host: str, port: int):
    """E5: uvicorn.Config rebuilds the uvicorn handlers (propagate=False, no filters), so the
    unified redacting filter must be attached *after* it — same rule as desktop_main."""
    import uvicorn
    from backend.core.log_redaction import install_log_redaction
    config = uvicorn.Config(app, host=host, port=port)
    install_log_redaction()
    return uvicorn.Server(config)


if __name__ == "__main__":
    import sys
    
    # 기본 포트
    port = 8000
    
    # 명령줄 인자를 확인한다
    if len(sys.argv) > 1:
        for i, arg in enumerate(sys.argv):
            if arg == "--port" and i + 1 < len(sys.argv):
                try:
                    port = int(sys.argv[i + 1])
                except ValueError:
                    logger.error(f"잘못된 포트 번호: {sys.argv[i + 1]}")
                    port = 8000
    
    # 기본적으로 로컬 PC에서만 수신한다. Docker / LAN 접근은 AUTOCLIP_HOST=0.0.0.0을 명시적으로 설정한다(Dockerfile의 CMD에 --host가 포함되어 있다)
    import os
    host = os.getenv("AUTOCLIP_HOST", "127.0.0.1")
    from backend.core.settings_auth import warn_if_non_loopback_without_token
    warn_if_non_loopback_without_token(host)
    logger.info(f"서버 시작, 주소: {host}:{port}")
    build_server(host, port).run()