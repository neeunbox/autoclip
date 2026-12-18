#!/bin/bash

# AutoClip 원클릭 시작 스크립트
# 버전: 2.0
# 기능: 전체 AutoClip 시스템 시작(단일 커널 백엔드 API + 프런트엔드 UI)

set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
STARTED_ROLES=()
DETACH=false
STARTUP_COMPLETE=false
case "${1:-}" in
    --detach) DETACH=true ;;
    --help|-h) echo 'Usage: ./start_autoclip.sh [--detach]'; exit 0 ;;
    '') ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
esac
manage_service() { bash "$ROOT/scripts/runtime/local.sh" "$@"; }
# Parse .env as dotenv data (env.example contains an unquoted logging format).
# Re-exec once so all child services inherit the same configuration.
if [[ "${_AUTOCLIP_ENV_LOADED:-}" != 1 && -x venv/bin/python ]]; then
    export _AUTOCLIP_ENV_LOADED=1
    exec venv/bin/python -c 'import os, sys; from dotenv import load_dotenv; load_dotenv(".env", override=False); os.execvpe("bash", ["bash", sys.argv[1], *sys.argv[2:]], os.environ)' "${BASH_SOURCE[0]}" "$@"
fi


# =============================================================================
# 설정 영역
# =============================================================================

# 서비스 포트 설정
BACKEND_PORT=${BACKEND_PORT:-8000}
FRONTEND_PORT=${FRONTEND_PORT:-3000}

# 서비스 타임아웃 설정
BACKEND_STARTUP_TIMEOUT=60
FRONTEND_STARTUP_TIMEOUT=90
HEALTH_CHECK_TIMEOUT=10

# 로그 설정
LOG_DIR="logs"
BACKEND_LOG="$LOG_DIR/backend.log"
FRONTEND_LOG="$LOG_DIR/frontend.log"

# PID 파일
BACKEND_PID_FILE="backend.pid"
FRONTEND_PID_FILE="frontend.pid"

# =============================================================================
# 색상 및 스타일 정의
# =============================================================================

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
CYAN='\033[0;36m'
WHITE='\033[1;37m'
NC='\033[0m' # No Color

# 아이콘 정의
ICON_SUCCESS="✅"
ICON_ERROR="❌"
ICON_WARNING="⚠️"
ICON_INFO="ℹ️"
ICON_ROCKET="🚀"
ICON_GEAR="⚙️"
ICON_DATABASE="🗄️"
ICON_WORKER="👷"
ICON_WEB="🌐"
ICON_HEALTH="💚"

# =============================================================================
# 유틸리티 함수
# =============================================================================

log_info() {
    echo -e "${BLUE}${ICON_INFO} $1${NC}"
}

log_success() {
    echo -e "${GREEN}${ICON_SUCCESS} $1${NC}"
}

log_warning() {
    echo -e "${YELLOW}${ICON_WARNING} $1${NC}"
}

log_error() {
    echo -e "${RED}${ICON_ERROR} $1${NC}"
}

log_header() {
    echo -e "\n${PURPLE}${ICON_ROCKET} $1${NC}"
    echo -e "${PURPLE}$(printf '=%.0s' {1..50})${NC}"
}

log_step() {
    echo -e "\n${CYAN}${ICON_GEAR} $1${NC}"
}

# 명령이 존재하는지 확인
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# 포트가 사용 중인지 확인
port_in_use() {
    lsof -i ":$1" >/dev/null 2>&1
}

# 서비스 시작 대기
wait_for_service() {
    local url="$1"
    local timeout="$2"
    local service_name="$3"
    
    log_info "$service_name 시작을 기다리는 중..."
    
    for i in $(seq 1 "$timeout"); do
        if curl -fsS "$url" >/dev/null 2>&1; then
            log_success "$service_name 시작됨"
            return 0
        fi
        sleep 1
    done
    
    log_error "$service_name 시작 시간 초과"
    return 1
}

# =============================================================================
# 환경 검사 함수
# =============================================================================

check_environment() {
    log_header "환경 검사"
    
    # 운영 체제 확인
    if [[ "$OSTYPE" == "darwin"* ]]; then
        log_success "macOS 시스템 감지"
    elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
        log_success "Linux 시스템 감지"
    else
        log_warning "인식할 수 없는 운영 체제: $OSTYPE"
    fi
    
    # 필수 명령 확인(Docker 환경에서는 node 검사를 건너뜀)
    if [[ "${ENVIRONMENT:-}" != "production" ]] || [[ ! -f "/.dockerenv" ]]; then
        local required_commands=("python3" "node" "npm" "curl" "lsof")
        for cmd in "${required_commands[@]}"; do
            if command_exists "$cmd"; then
                log_success "$cmd 설치됨"
            else
                log_error "${cmd}이(가) 설치되어 있지 않습니다. 먼저 설치하세요"
                exit 1
            fi
        done
    else
        log_info "Docker 환경이 감지되어 node 환경 검사를 건너뜁니다"
        local required_commands=("python3" "curl" "lsof")
        for cmd in "${required_commands[@]}"; do
            if command_exists "$cmd"; then
                log_success "$cmd 설치됨"
            else
                log_error "${cmd}이(가) 설치되어 있지 않습니다. 먼저 설치하세요"
                exit 1
            fi
        done
    fi
    
    # Python 버전 확인
    local python_version=$(python3 --version 2>&1 | cut -d' ' -f2)
    log_info "Python 버전: $python_version"
    
    # Node.js 버전 확인
    local node_version=$(node --version)
    log_info "Node.js 버전: $node_version"
    
    # 가상 환경 확인
    if [[ ! -d "venv" ]]; then
        log_error "가상 환경이 없습니다. 먼저 만드세요: python3 -m venv venv"
        exit 1
    fi
    log_success "가상 환경 있음"
    
    # 프로젝트 구조 확인
    mkdir -p data
    local required_dirs=("backend" "frontend")
    for dir in "${required_dirs[@]}"; do
        if [[ -d "$dir" ]]; then
            log_success "디렉터리 $dir 있음"
        else
            log_error "디렉터리 $dir 없음"
            exit 1
        fi
    done
}

# =============================================================================
# 서비스 시작 함수
# =============================================================================

setup_environment() {
    log_step "환경 설정"
    
    # 로그 디렉터리 생성
    mkdir -p "$LOG_DIR"
    
    # 가상 환경 활성화
    log_info "가상 환경 활성화 중..."
    source venv/bin/activate
    
    # Python 경로 설정
    : "${PYTHONPATH:=}"
    export PYTHONPATH="${PWD}:${PYTHONPATH}"
    log_info "Python 경로 설정: $PYTHONPATH"
    
    if [[ ! -f .env ]]; then
        cp env.example .env
        log_info ".env를 만들었습니다. 필요에 따라 모델 설정을 편집하세요"
    fi

    # Python 의존성 확인
    log_info "Python 의존성 확인 중..."
    if ! python -c "import fastapi, sqlalchemy, psutil, dotenv" 2>/dev/null; then
        log_error "의존성이 없습니다. 먼저 실행하세요: python -m pip install -r requirements.txt"
        exit 1
    fi
    log_success "Python 의존성 확인 완료"
}

init_database() {
    log_step "데이터베이스 초기화"
    
    # 데이터 디렉터리가 있는지 확인
    mkdir -p data
    
    python scripts/ops/init_database.py
    log_success "데이터베이스 초기화 성공"
}

start_backend() {
    log_step "백엔드 API 서비스 시작"
    
    if port_in_use "$BACKEND_PORT"; then
        log_error "포트 ${BACKEND_PORT}이(가) 사용 중입니다. 어떤 서비스인지 먼저 확인하세요. 다른 프로세스는 종료하지 않습니다"
        exit 1
    fi


    log_info "백엔드 서비스 시작 중 (포트: $BACKEND_PORT)..."
    nohup python -m uvicorn backend.main:app \
        --host 0.0.0.0 \
        --port "$BACKEND_PORT" \
        --reload \
        --reload-dir backend \
        --reload-include '*.py' \
        --reload-exclude 'data/*' \
        --reload-exclude 'logs/*' \
        --reload-exclude 'uploads/*' \
        --reload-exclude '*.log' \
        > "$BACKEND_LOG" 2>&1 &
    
    local backend_pid=$!
    STARTED_ROLES+=(backend)
    manage_service record backend "$backend_pid"
    
    # 백엔드 시작 대기
    if wait_for_service "http://localhost:$BACKEND_PORT/api/v1/health/" "$BACKEND_STARTUP_TIMEOUT" "백엔드 서비스" && manage_service check backend; then
        log_success "백엔드 서비스 시작됨 (PID: $backend_pid)"
    else
        log_error "백엔드 서비스 시작 실패"
        log_info "로그 보기: tail -f $BACKEND_LOG"
        exit 1
    fi
}

start_frontend() {
    log_step "프런트엔드 서비스 시작"
    
    if port_in_use "$FRONTEND_PORT"; then
        log_error "포트 ${FRONTEND_PORT}이(가) 사용 중입니다. 어떤 서비스인지 먼저 확인하세요. 다른 프로세스는 종료하지 않습니다"
        exit 1
    fi

    # 프런트엔드 디렉터리로 이동
    cd frontend || {
        log_error "프런트엔드 디렉터리로 이동할 수 없습니다"
        exit 1
    }
    
    # 프런트엔드 의존성 확인
    if [[ ! -d "node_modules" ]]; then
        log_info "프런트엔드 의존성 설치 중..."
        npm ci
    fi
    
    log_info "프런트엔드 서비스 시작 중 (포트: $FRONTEND_PORT)..."
    nohup npm run dev -- --host 0.0.0.0 --port "$FRONTEND_PORT" --strictPort \
        > "../$FRONTEND_LOG" 2>&1 &
    
    local frontend_pid=$!
    STARTED_ROLES+=(frontend)
    cd "$ROOT"
    manage_service record frontend "$frontend_pid"
    
    # 프로세스 소유를 기록하기 위해 프로젝트 루트 디렉터리로 돌아왔다.
    
    # 프런트엔드 시작 대기
    if wait_for_service "http://localhost:$FRONTEND_PORT/" "$FRONTEND_STARTUP_TIMEOUT" "프런트엔드 서비스" && manage_service check frontend; then
        log_success "프런트엔드 서비스 시작됨 (PID: $frontend_pid)"
    else
        log_error "프런트엔드 서비스 시작 실패"
        log_info "로그 보기: tail -f $FRONTEND_LOG"
        exit 1
    fi
}

# =============================================================================
# 헬스 체크 함수
# =============================================================================

health_check() {
    log_header "시스템 헬스 체크"
    
    local all_healthy=true
    
    # 백엔드 확인
    log_info "백엔드 서비스 확인 중..."
    if curl -fsS "http://localhost:$BACKEND_PORT/api/v1/health/" >/dev/null 2>&1; then
        log_success "백엔드 서비스 정상"
    else
        log_error "백엔드 서비스 비정상"
        all_healthy=false
    fi
    
    # 프런트엔드 확인
    log_info "프런트엔드 서비스 확인 중..."
    if curl -fsS "http://localhost:$FRONTEND_PORT/" >/dev/null 2>&1; then
        log_success "프런트엔드 서비스 정상"
    else
        log_error "프런트엔드 서비스 비정상"
        all_healthy=false
    fi
    
    if [[ "$all_healthy" == true ]]; then
        log_success "모든 서비스 헬스 체크 통과"
        return 0
    else
        log_error "일부 서비스 헬스 체크 실패"
        return 1
    fi
}

# =============================================================================
# 정리 함수
# =============================================================================

cleanup() {
    if [[ "$DETACH" == true && "$STARTUP_COMPLETE" == true ]]; then return; fi
    cd "$ROOT"
    if [[ ${#STARTED_ROLES[@]} -gt 0 ]]; then
        for role in "${STARTED_ROLES[@]}"; do manage_service stop "$role" || true; done
    fi
}

# =============================================================================
# 시스템 정보 표시
# =============================================================================

show_system_info() {
    log_header "시스템 시작 완료"
    
    echo -e "${WHITE}🎉 AutoClip 시스템이 정상적으로 시작되었습니다!${NC}"
    echo ""
    echo -e "${CYAN}📊 서비스 상태:${NC}"
    echo -e "  ${ICON_WEB} 백엔드 API:     http://localhost:$BACKEND_PORT"
    echo -e "  ${ICON_WEB} 프런트엔드 UI:     http://localhost:$FRONTEND_PORT"
    echo -e "  ${ICON_WEB} API 문서:     http://localhost:$BACKEND_PORT/docs"
    echo -e "  ${ICON_HEALTH} 헬스 체크:   http://localhost:$BACKEND_PORT/api/v1/health/"
    echo ""
    echo -e "${CYAN}📝 로그 파일:${NC}"
    echo -e "  백엔드 로그: tail -f $BACKEND_LOG"
    echo -e "  프런트엔드 로그: tail -f $FRONTEND_LOG"
    echo ""
    echo -e "${CYAN}🛑 시스템 중지:${NC}"
    echo -e "  ./stop_autoclip.sh 또는 Ctrl+C"
    echo ""
    echo -e "${YELLOW}💡 사용 안내:${NC}"
    echo -e "  1. http://localhost:$FRONTEND_PORT 에 접속해 프런트엔드 UI를 사용합니다"
    echo -e "  2. 영상 파일을 업로드하거나 Bilibili 링크를 입력합니다"
    echo -e "  3. 시스템이 AI 처리 파이프라인을 자동으로 시작합니다"
    echo -e "  4. 처리 진행 상황과 결과를 실시간으로 확인합니다"
    echo ""
}

# =============================================================================
# 시그널 처리
# =============================================================================

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# =============================================================================
# 메인 함수
# =============================================================================

main() {
    log_header "AutoClip 시스템 런처 v2.0"
    
    # 환경 검사
    check_environment
    
    # 서비스 시작
    setup_environment
    # Refuse duplicate starts instead of overwriting PID records or killing other apps.
    for role in backend frontend; do
        if [[ -f "$role.pid" ]]; then
            if manage_service check "$role"; then
                log_error "${role}이(가) 이미 실행 중입니다. 먼저 ./stop_autoclip.sh를 실행하세요"
                exit 1
            fi
            # A stale record is harmless; a live foreign PID is refused by stop.
            manage_service stop "$role"
        fi
    done
    init_database
    start_backend
    start_frontend
    
    # 헬스 체크
    if health_check; then
        STARTUP_COMPLETE=true
        show_system_info
        if [[ "$DETACH" == true ]]; then return; fi
        
        # 스크립트를 계속 실행 상태로 둔다(반복 검사는 하지 않음)
        log_info "시스템 실행 중... Ctrl+C로 중지"
        log_info "시스템 상태를 확인하려면 다음을 실행하세요: ./status_autoclip.sh"
        while true; do
            sleep 3600  # 한 시간마다 확인해 빈도를 줄인다
        done
    else
        log_error "시스템 시작 실패, 로그를 확인하세요"
        exit 1
    fi
}

# 메인 함수 실행
main "$@"
