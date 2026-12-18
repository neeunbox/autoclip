"""
통합 백엔드 애플리케이션 팩토리 함수
web과 desktop 두 가지 모드를 지원
"""
import logging
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend import __version__
from backend.services import ytdlp_runtime as _ytdlp_runtime
# Activate any user-installed yt-dlp hot-update before API routers import yt_dlp (Wave 1 1-9).
_ytdlp_runtime.ensure_on_path()
from backend.api.v1 import api_router
from backend.api.v1.health import router as health_router
from backend.core.database import engine
from backend.models.base import Base
from backend.core.config import get_logging_config, get_api_key
from backend.core.error_middleware import (
    global_exception_handler,
    validation_exception_handler,
    http_exception_handler_safe,
)
from fastapi.exceptions import RequestValidationError
from fastapi import HTTPException
from backend.core.local_origin_guard import LocalOriginGuard, allowed_origins

logger = logging.getLogger(__name__)
WEB_DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"

def create_app(mode: str = "web") -> FastAPI:
    """
    FastAPI 애플리케이션 인스턴스 생성
    
    Args:
        mode: 실행 모드, "web" 또는 "desktop" 지원
    """
    # 모드 환경 변수 설정
    os.environ["AUTOCLIP_MODE"] = mode

    if mode == "desktop":
        from backend.core.windows_asyncio import install_windows_proactor_cleanup
        install_windows_proactor_cleanup()

    try:
        from backend.core.sentry_setup import init_sentry
        init_sentry(mode)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Sentry 초기화 실패(무시): {e}")
    
    # 로그 설정
    logging_config = get_logging_config()
    logging.basicConfig(
        level=getattr(logging, logging_config["level"]),
        format=logging_config["format"],
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(logging_config["file"])
        ]
    )
    from backend.core.log_redaction import install_log_redaction
    install_log_redaction()
    
    # FastAPI 애플리케이션 생성
    app = FastAPI(
        title="AutoClip API",
        description="AI 영상 클립 처리 API",
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc"
    )
    
    # 애플리케이션 상태 설정
    app.state.mode = mode
    if mode == "desktop":
        from backend.api.v1.replay_channels import router as replay_router
        app.include_router(replay_router, prefix="/api/v1/replay-channels")
        from backend.api.v1.obs import router as obs_router
        from backend.services.obs.listener import Monitor
        app.state.obs = Monitor()
        app.include_router(obs_router, prefix="/api/v1/obs")
    
    # Origin 가드는 안쪽, CORS는 바깥쪽에 둔다. 사전 요청(preflight)은 CORS가 응답하고, 다른 웹 페이지의 쓰기 요청은 가드가 차단한다.
    # 예전에는 allow_origins=["*"] + allow_credentials였기 때문에 어떤 웹 페이지든 설정에 있는 API Key를 읽을 수 있었다.
    from backend.core.api_auth import ApiTokenAuthMiddleware

    origins = allowed_origins()
    app.add_middleware(ApiTokenAuthMiddleware)
    app.add_middleware(LocalOriginGuard, origins=origins, enforce_local_host=(mode == "desktop"))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # 전역 예외 핸들러 등록(RequestValidationError / HTTPException은 따로 연결해야 한다.
    # 그렇지 않으면 FastAPI 기본 handler가 detail[].input 안의 api_key를 그대로 클라이언트에 돌려준다)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler_safe)
    app.add_exception_handler(Exception, global_exception_handler)
    
    # 시작 이벤트
    @app.on_event("startup")
    async def startup_event():
        logger.info(f"AutoClip API 서비스 시작 (모드: {mode})...")
        from backend.core.settings_auth import warn_if_non_loopback_without_token
        warn_if_non_loopback_without_token()
        try:
            from backend.core.secret_store import migrate_plaintext_secrets_on_startup
            migrate_plaintext_secrets_on_startup()
        except Exception:  # noqa: BLE001
            logger.warning("시작 시 API Key 암호화 마이그레이션 건너뜀")
        
        # 데이터베이스 테이블이 생성되었는지 확인
        Base.metadata.create_all(bind=engine)
        logger.info("데이터베이스 테이블 생성 완료")
        try:
            from backend.services.publish_runner import get_publish_runner
            get_publish_runner().reconcile_interrupted_jobs()
        except Exception:  # noqa: BLE001
            logger.warning("게시 작업 시작 시 복구 건너뜀")
        try:
            from backend.core.project_enum_migration import normalize_legacy_project_enums
            changed = normalize_legacy_project_enums(engine)
            if changed:
                logger.info("프로젝트 기록 %s건의 이전 열거형 값을 현재 버전에서 인식할 수 있는 값으로 고쳤습니다", changed)
        except Exception:
            logger.exception("프로젝트 열거형 이전 값 정리 실패, 목록 조회 시 대체 값을 사용합니다")
        queue_reconciled = False
        try:
            # Read the dead instance's shutdown marker before project recovery
            # releases it; that marker decides crash continuation vs user quit.
            from backend.services.studio import import_queue
            import_queue.reconcile_startup()
            queue_reconciled = True
        except Exception:
            logger.exception("영구 일괄 가져오기 대기열 복구 실패, 대기열 파일은 유지되었습니다")
        recovered_projects: list[str] = []
        try:
            # 이전 프로세스가 종료될 때 실행 중이던 Studio 작업은 더 이상 이어지지 않는다. 실패로 표시하고 원인을 기록한다(RC156 #13)
            from backend.services.studio.restart_recovery import reconcile_interrupted_projects
            recovered_projects = reconcile_interrupted_projects()
        except Exception:
            logger.exception("Studio 재시작 복구 실패, 프로젝트를 열 때 다시 시도합니다")
        try:
            from backend.services.studio.terminal_outbox import replay_unsent
            replay_unsent()
        except Exception:
            logger.exception("미전송 종료 상태 이벤트 재전송 실패")
        try:
            # projects 루트 아래에서 DB에 해당 행이 없는 잔여 디렉터리만 정리한다. DB 읽기에 실패하면 아무것도 삭제하지 않는다(RC156 PR4)
            from backend.services.project_orphan_cleanup import cleanup_orphan_project_directories
            cleanup_orphan_project_directories()
        except Exception:
            logger.exception("DB 행이 없는 잔여 프로젝트 디렉터리 정리 실패")
        try:
            from backend.services import video_encoder
            video_encoder.warm_up_encoder_probe()
        except Exception:
            logger.debug("하드웨어 인코더 백그라운드 사전 탐색 건너뜀", exc_info=True)
        
        # API 키를 환경 변수로 로드
        api_key = get_api_key()
        if api_key:
            os.environ["DASHSCOPE_API_KEY"] = api_key
            logger.info("API 키를 환경 변수에 로드했습니다")
        else:
            logger.warning("API 키 설정을 찾을 수 없습니다")
        
        # 단일 코어 영구 대기열 및 중단된 작업 자동 복구(Desktop과 Web/Docker 모두 동일하게 활성화)
        if queue_reconciled:
            try:
                from backend.services.studio import import_queue
                import_queue.start_background()
            except Exception:
                logger.exception("영구 일괄 가져오기 대기열 스케줄러 시작 실패, 대기열 파일은 유지되었습니다")
        if recovered_projects:
            try:
                from backend.services.studio.restart_recovery import auto_resume_in_background
                auto_resume_in_background(recovered_projects)
            except Exception:
                logger.exception("Studio 중단 작업 자동 재개 실패, 사용자가 화면에서 직접 재시도할 수 있습니다")
        try:
            from backend.pipeline.runner import reconcile_startup_tasks
            reconcile_startup_tasks()
        except Exception:
            logger.exception("단일 코어 잔여 파이프라인 작업 복구 실패")

        # 데스크톱 전용 장치 및 진단 초기화
        if mode == "desktop":
            import asyncio
            from backend.services.diagnostics import queue, upload
            from backend.services.replay_channels import maintain_twitch
            try:
                queue.clean_unclaimed_excerpts()
            except (OSError, ValueError):
                logger.warning("이전 진단 조각을 확인할 수 없어 로컬 파일은 유지했습니다")
            if any(row.get("status") in queue.OPEN or row.get("status") == "delete_pending"
                   for row in queue.list_items()):
                upload.wake()
            app.state.replay_validation = asyncio.create_task(maintain_twitch())
            app.state.obs.start()
            logger.info("데스크톱 모드: 로컬 대기열과 SQLite 사용")
        else:
            logger.info("Web/Docker 단일 코어 모드: 로컬 SQLite 영구 대기열과 제한된 스레드 풀 사용")
        
        logger.info("WebSocket 게이트웨이 서비스가 비활성화되었으며 새로운 간소화 진행률 시스템을 사용합니다")
    
    # 종료 이벤트
    @app.on_event("shutdown")
    async def shutdown_event():
        logger.info("AutoClip API 서비스를 종료하는 중...")
        try:
            if mode != "desktop":
                try:
                    from backend.services.studio import shutdown_marker
                    shutdown_marker.mark("user_quit")
                except Exception:
                    logger.warning("Web/Docker 정상 종료 표시 기록 실패", exc_info=True)
            try:
                from backend.services.studio import import_queue
                import_queue.stop_background()
            except Exception:
                logger.warning("영구 일괄 가져오기 대기열 중지 실패", exc_info=True)
            try:
                from backend.pipeline.runner import shutdown_pipeline_runner
                shutdown_pipeline_runner(timeout=2.0)
            except Exception:
                logger.warning("단일 코어 파이프라인 실행기 중지 실패", exc_info=True)
            if mode == "desktop":
                import asyncio
                from backend.services import replay_channels
                replay_task = getattr(app.state, "replay_validation", None)
                if replay_task is not None:
                    replay_task.cancel()
                    await asyncio.gather(replay_task, return_exceptions=True)
                for provider in list(replay_channels.locks):
                    await asyncio.to_thread(replay_channels.stop_attempt, provider)
                obs = getattr(app.state, "obs", None)
                if obs is not None:
                    await obs.stop()
        finally:
            from backend.services import child_guard
            child_guard.kill_all()
            logger.info("WebSocket 게이트웨이 서비스가 비활성화되었습니다")
    
    # 라우트 등록
    app.include_router(health_router, prefix="/api/health", tags=["health"])
    app.include_router(api_router, prefix="/api/v1")
    # local-only shutdown intent from the desktop shell (token-guarded).
    from backend.api.internal import router as internal_router
    app.include_router(internal_router, tags=["internal"])
    
    # video-categories 라우트 추가(api_router에 통합)
    @app.get("/api/v1/video-categories")
    async def get_video_categories():
        """영상 분류 설정을 가져옵니다."""
        return {
            "categories": [
                {
                    "value": "default",
                    "name": "기본값",
                    "description": "일반 영상 콘텐츠 처리",
                    "icon": "🎬",
                    "color": "#4facfe"
                },
                {
                    "value": "knowledge",
                    "name": "교육·과학",
                    "description": "과학, 기술, 역사, 문화 등 지식 콘텐츠",
                    "icon": "📚",
                    "color": "#52c41a"
                },
                {
                    "value": "entertainment",
                    "name": "엔터테인먼트",
                    "description": "게임, 음악, 영화 등 엔터테인먼트 콘텐츠",
                    "icon": "🎮",
                    "color": "#722ed1"
                },
                {
                    "value": "business",
                    "name": "비즈니스",
                    "description": "비즈니스, 창업, 투자 등 비즈니스 콘텐츠",
                    "icon": "💼",
                    "color": "#fa8c16"
                },
                {
                    "value": "experience",
                    "name": "경험 공유",
                    "description": "개인 경험, 삶의 깨달음 등 경험 콘텐츠",
                    "icon": "🌟",
                    "color": "#eb2f96"
                },
                {
                    "value": "opinion",
                    "name": "의견·논평",
                    "description": "시사 논평, 의견 분석 등 논평 콘텐츠",
                    "icon": "💭",
                    "color": "#13c2c2"
                },
                {
                    "value": "speech",
                    "name": "강연",
                    "description": "공개 강연, 강좌 등 강연 콘텐츠",
                    "icon": "🎤",
                    "color": "#f5222d"
                }
            ],
            "default_category": "default"
        }
    
    # 루트 헬스 체크
    @app.get("/health")
    async def root_health():
        try:
            return {
                "status": "ok",
                "mode": mode,
                "version": __version__
            }
        except Exception as e:
            return JSONResponse(
                status_code=500, 
                content={"status": "error", "detail": str(e)}
            )
    
    # HashRouter only needs index.html at /. Mount last so API routes retain
    # precedence; expose only the built frontend, never the project/data root.
    if mode == "web" and (WEB_DIST_DIR / "index.html").is_file():
        app.mount("/", StaticFiles(directory=WEB_DIST_DIR, html=True), name="frontend")

    return app
