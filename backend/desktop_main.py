"""
데스크톱 모드 메인 시작 파일
통합 app_factory로 앱을 생성하며, 포트 자동 할당을 지원한다
"""
import asyncio
import os
import sys
import logging
import signal
import socket
import threading
import time
import uvicorn
from pathlib import Path
from typing import Optional, Dict, Any
from fastapi import FastAPI

# 프로젝트 루트 디렉터리를 Python 경로에 추가한다
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

app_data_dir = Path(os.getenv("AUTOCLIP_APP_DIR", "~/Library/Application Support/AutoClip")).expanduser()
app_data_dir.mkdir(parents=True, exist_ok=True)
(app_data_dir / "logs").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("AUTOCLIP_APP_DIR", str(app_data_dir))
os.environ.setdefault("AUTOCLIP_DATA_DIR", str(app_data_dir))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{app_data_dir / 'autoclip.db'}")
os.environ.setdefault("LOG_FILE", str(app_data_dir / "logs" / "backend.log"))

from backend.app_factory import create_app
from backend.core.desktop_config import (
    get_desktop_config, 
    is_desktop_mode, 
    ensure_desktop_directories
)

_SELF_PIPE_ERRNOS = frozenset({10013, 10054, 10061})


def _is_loopback_self_pipe_error(exc: BaseException) -> bool:
    """True when asyncio ProactorEventLoop._make_self_pipe fails under Windows VPN/firewall loopback blocks."""
    if isinstance(exc, ConnectionError):
        return True
    if isinstance(exc, OSError):
        winerr = getattr(exc, "winerror", None)
        if winerr in _SELF_PIPE_ERRNOS or getattr(exc, "errno", None) in _SELF_PIPE_ERRNOS:
            return True
        msg = str(exc or "").lower()
        return any(tok in msg for tok in ("socketpair", "self_pipe", "10061", "10013", "10054", "actively refused"))
    return False


def _run_uvicorn_with_loop_fallback(server, sockets, logger) -> None:
    """Run uvicorn.Server with Windows self-pipe loopback retry and SelectorEventLoopPolicy fallback (PYTHON-FASTAPI-97)."""
    backoffs = (0.35, 0.8)
    for attempt in range(len(backoffs) + 1):
        try:
            server.run(sockets=sockets)
            return
        except (ConnectionError, OSError) as exc:
            if attempt >= len(backoffs) or not _is_loopback_self_pipe_error(exc):
                raise
            if hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
                try:
                    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
                except Exception:  # noqa: BLE001
                    pass
            # Uvicorn 0.34+/0.52 passes config.get_loop_factory() directly to asyncio.run(),
            # bypassing the global event loop policy; override the factory so retries truly use SelectorEventLoop.
            selector_cls = getattr(asyncio, "SelectorEventLoop", None)
            cfg = getattr(server, "config", None)
            if selector_cls is not None and cfg is not None and hasattr(cfg, "get_loop_factory"):
                cfg.get_loop_factory = lambda _cls=selector_cls: _cls
            delay = backoffs[attempt]
            logger.warning(
                "Uvicorn event-loop self-pipe startup error (%s); retrying in %.2fs (attempt %d/%d)",
                type(exc).__name__,
                delay,
                attempt + 1,
                len(backoffs),
            )
            time.sleep(delay)


class DesktopServiceManager:
    """데스크톱 서비스 관리자. Studio는 이 프로세스의 스레드 풀에서 실행되며 더 이상 Celery를 띄우지 않는다."""
    
    def __init__(self):
        self.config = get_desktop_config()
        self.app: Optional[FastAPI] = None
        self.server_thread: Optional[threading.Thread] = None
        self.is_running = False
        self.start_time: Optional[float] = None
        self.actual_port: Optional[int] = None
        self.server: Optional[uvicorn.Server] = None
        self.parent_watch: Optional[threading.Thread] = None
        
        # 디렉터리가 존재하도록 보장한다
        if not ensure_desktop_directories():
            raise RuntimeError("데스크톱 디렉터리 생성 실패")

        # 로그를 설정한다
        self._setup_logging()
    
    def _setup_logging(self):
        """로그 설정을 구성한다"""
        logging.basicConfig(
            level=getattr(logging, self.config.log_level.upper()),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.config.paths.data_dir / "logs" / "autoclip.log"),
                logging.StreamHandler()
            ]
        )
        from backend.core.log_redaction import install_log_redaction
        install_log_redaction()
        self.logger = logging.getLogger(__name__)
    
    def _create_fastapi_app(self) -> FastAPI:
        """FastAPI 앱을 생성한다"""
        # 통합 app_factory를 사용한다
        app = create_app(mode="desktop")
        
        # 데스크톱 전용 라우트를 추가한다
        @app.get("/desktop/info")
        async def desktop_info():
            """데스크톱 앱 정보"""
            return {
                "app_name": self.config.app_name,
                "app_version": self.config.app_version,
                "data_dir": str(self.config.paths.data_dir),
                "config": self.config.dict()
            }
        
        return app

    # 데스크톱 모드는 Celery를 시작하지 않으며, Studio 작업은 이 프로세스의 스레드 풀에서 실행된다
    def _start_fastapi_server(self):
        """FastAPI 서버를 시작한다"""
        try:
            server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind((self.config.host, 0))
            server_socket.listen(128)
            self.actual_port = server_socket.getsockname()[1]

            config = uvicorn.Config(
                self.app,
                host=self.config.host,
                port=self.actual_port,
                log_level=self.config.log_level.lower(),
                access_log=False
            )
            # D4: uvicorn.Config rebuilds handlers (propagate=False, empty filters).
            # Re-attach the unified redacting filter after that final log setup.
            from backend.core.log_redaction import install_log_redaction
            install_log_redaction()
            server = uvicorn.Server(config)
            self.server = server

            # 포트 정보를 stdout으로 출력한다(Rust가 읽음)
            print(f"PORT={self.actual_port}", flush=True)
            print(f"BACKEND_URL=http://{self.config.host}:{self.actual_port}", flush=True)
            
            # 포트를 파일에 기록한다(보조 방안. Windows 데이터 디스크가 일시적으로 잠기거나 가득 차도 이미 수신 중인 서비스는 절대 막지 않는다)
            port_file = self.config.paths.data_dir / "backend.port"
            try:
                port_file.parent.mkdir(parents=True, exist_ok=True)
                port_file.write_text(str(self.actual_port), encoding="utf-8")
            except OSError as port_err:
                self.logger.warning(f"보조 포트 파일 기록 실패(주 서비스 시작에는 영향 없음): {port_err}")
            
            self.logger.info(f"🚀 백엔드 서비스가 포트에서 시작되었습니다: {self.actual_port}")
            
            # 서버를 실행한다(Windows 로컬 VPN/방화벽이 loopback self-pipe를 막으면 자동으로 폴백하여 재시도)
            _run_uvicorn_with_loop_fallback(server, [server_socket], self.logger)
            
        except Exception as e:
            self.logger.error(f"❌ FastAPI 서버 시작 실패: {e}")
            print(f"BACKEND_ERROR={e}", flush=True)
            self.is_running = False
            raise
    
    def start(self):
        """모든 서비스를 시작한다"""
        if self.is_running:
            self.logger.warning("서비스가 이미 실행 중입니다")
            return
        
        try:
            self.start_time = time.time()
            
            # FastAPI 앱을 생성한다
            self.app = self._create_fastapi_app()

            # Studio renders in-process. Do not start a desktop Celery worker.
            self.is_running = True

            # FastAPI 서버를 시작한다
            self.server_thread = threading.Thread(
                target=self._start_fastapi_server,
                daemon=True
            )
            self.server_thread.start()
            
            self.logger.info(f"🚀 AutoClip Desktop 서비스가 시작되었습니다")
            self.logger.info(f"🌐 API 주소: http://{self.config.host}:<dynamic>")
            
        except Exception as e:
            self.logger.error(f"❌ 서비스 시작 실패: {e}")
            self.stop()
            raise
    
    def stop(self):
        """모든 서비스를 중지한다"""
        if not self.is_running:
            return
        
        try:
            self.logger.info("🛑 서비스를 중지하는 중...")

            # FastAPI 서버를 중지한다 - 신호를 보내는 대신 정상 종료를 사용한다
            if self.server_thread and self.server_thread.is_alive():
                # 서버 스레드가 자연스럽게 끝나기를 기다린다
                self.server_thread.join(timeout=5)
                if self.server_thread.is_alive():
                    self.logger.warning("서버 스레드가 5초 안에 종료되지 않았습니다")
            
            self.is_running = False
            self.start_time = None
            self.logger.info("✅ 서비스가 중지되었습니다")
            
        except Exception as e:
            self.logger.error(f"❌ 서비스 중지 실패: {e}")
    
    def shutdown_for_lost_parent(self, parent_pid: int, *, exit=os._exit, grace: float = 5.0) -> None:
        """The desktop app died without stopping us (kill -9, crash; RC156 #20): exit cleanly.

        - children first (ffmpeg, Whisper/SenseVoice runtimes) so nothing keeps encoding or holding files;
        - uvicorn stops accepting requests and finishes the ones in flight (bounded by `grace`);
        - pooled SQLite connections are closed; studio.json writes are atomic (temp file + replace)
          and interrupted generations are settled by restart recovery on the next launch;
        - then the process exits, without waiting for pipeline worker threads that may be in a
          minutes-long model call.
        """
        from backend.core import parent_watch
        from backend.core import project_cancellation
        project_cancellation.begin_shutdown()
        self.logger.warning('🛑 데스크톱 앱 (pid %s)이 종료되어 백엔드도 함께 종료합니다', parent_pid)
        try:
            killed = parent_watch.terminate_children()
            if killed:
                self.logger.info('자식 프로세스 %d개를 종료했습니다', killed)
        except Exception as error:  # noqa: BLE001 - keep going: exiting matters more
            self.logger.warning('자식 프로세스 종료 실패: %s', type(error).__name__)
        if self.server is not None:
            self.server.should_exit = True
        if self.server_thread and self.server_thread.is_alive():
            self.server_thread.join(timeout=grace)
        try:
            from backend.core.database import engine
            engine.dispose()
        except Exception as error:  # noqa: BLE001
            self.logger.warning('데이터베이스 연결 닫기 실패: %s', type(error).__name__)
        self.is_running = False
        logging.shutdown()
        exit(0)

    def get_status(self) -> Dict[str, Any]:
        """서비스 상태를 가져온다"""
        return {
            "is_running": self.is_running,
            "start_time": self.start_time,
            "uptime": time.time() - self.start_time if self.start_time else 0,
            "config": {
                "host": self.config.host,
                "port": self.config.port,
                "debug": self.config.debug_mode,
                "version": self.config.app_version
            }
        }
    
    def health_check(self) -> Dict[str, Any]:
        """상태 점검"""
        try:
            import requests
            port = self.actual_port or self.config.port
            response = requests.get(
                f"http://{self.config.host}:{port}/health",
                timeout=5
            )
            
            if response.status_code == 200:
                return {
                    "status": "healthy",
                    "response": response.json(),
                    "port": port
                }
            else:
                return {
                    "status": "unhealthy",
                    "error": f"HTTP {response.status_code}",
                    "port": port
                }
                
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "port": self.actual_port or self.config.port
            }

# 전역 서비스 관리자 인스턴스
service_manager = None

def get_service_manager() -> DesktopServiceManager:
    """서비스 관리자 인스턴스를 가져온다"""
    global service_manager
    if service_manager is None:
        service_manager = DesktopServiceManager()
    return service_manager

def main():
    """메인 함수"""
    # 데스크톱 모드 환경 변수를 설정한다
    os.environ["AUTOCLIP_DESKTOP_MODE"] = "true"
    os.environ["AUTOCLIP_MODE"] = "desktop"
    
    # 데스크톱 모드를 확인한다
    if not is_desktop_mode():
        print("❌ 이 앱은 데스크톱 모드에서만 실행됩니다")
        sys.exit(1)
    
    # 서비스 관리자를 가져온다
    manager = get_service_manager()
    config = manager.config
    
    print(f"🚀 AutoClip Desktop 시작 v{config.app_version}")
    print(f"📁 데이터 디렉터리: {config.paths.data_dir}")
    print(f"🌐 서비스 주소: http://{config.host}:0 (포트 자동 할당)")
    
    # 시그널 처리를 설정한다
    def signal_handler(signum, frame):
        print(f"\n🛑 중지 신호를 받았습니다 ({signum}), 서비스를 종료하는 중...")
        if manager.is_running:
            manager.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    # pip children never outlive the backend (registry + atexit + chained SIGTERM/SIGINT).
    from backend.services import child_guard
    child_guard.install_hooks()
    
    # Kill ffmpeg left by a previous backend that was kill -9'd, then stamp our own children.
    from backend.core import orphan_reaper
    orphan_reaper.reap_orphans()
    orphan_reaper.mark_environment()

    # 1.5.9: faulthandler + run heartbeat for crash-scene recovery (A1-C/D).
    try:
        from backend.services.studio import run_heartbeat
        run_heartbeat.enable_faulthandler()
        run_heartbeat.start()
    except Exception:  # noqa: BLE001 - monitoring helpers must not block launch
        pass

    try:
        # 서비스를 시작한다
        manager.start()
        # Launched by the desktop shell: exit with it even after kill -9 / a crash (RC156 #20).
        from backend.core import parent_watch
        manager.parent_watch = parent_watch.start(manager.shutdown_for_lost_parent)
        
        # 메인 스레드를 계속 실행한다
        while manager.is_running:
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n🛑 중단 신호를 받았습니다, 서비스를 종료하는 중...")
        manager.stop()
    except Exception as e:
        print(f"❌ 서비스 실행 실패: {e}")
        manager.stop()
        sys.exit(1)

if __name__ == "__main__":
    main()
