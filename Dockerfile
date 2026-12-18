# AutoClip Dockerfile
# 다단계 빌드로 이미지 크기 최적화

# 1단계: 프론트엔드 빌드
FROM node:18-slim AS frontend-builder

WORKDIR /app/frontend

# 필요한 시스템 의존성 설치
RUN apt-get update && apt-get install -y \
    python3 \
    make \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# 프론트엔드 의존성 파일 복사
COPY frontend/package*.json ./

# 프론트엔드 의존성 설치(devDependencies 포함 전체 설치)
RUN npm ci

# 프론트엔드 소스 코드 복사
COPY frontend/ ./
# Vite reads the shared application version for the web build.
COPY src-tauri/tauri.conf.json /app/src-tauri/tauri.conf.json
# Frontend imports the shared provider presets, measured quality tiers, and the failure-code catalog.
COPY backend/presets/provider_presets.json /app/backend/presets/provider_presets.json
COPY backend/assets/example/cover.jpg /app/backend/assets/example/cover.jpg
COPY backend/presets/provider_quality.json /app/backend/presets/provider_quality.json
COPY backend/core/event_catalog.json backend/core/failure_messages.json /app/backend/core/

# 프론트엔드 빌드
RUN npm run build

# 2단계: 백엔드 빌드
# yt-dlp 는 Python 3.9 지원을 끊음(3.9 에서는 YouTube 추출이 android client 대체 경로뿐이고 360p 만 됨)
FROM python:3.11-slim AS backend-builder

# 환경 변수 설정
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_NO_CACHE_DIR=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 시스템 의존성 설치
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Python 의존성 파일 복사
COPY requirements.txt ./

# Python 의존성 설치
RUN pip install --no-cache-dir -r requirements.txt

# 3단계: 최종 이미지
FROM python:3.11-slim

# 환경 변수 설정
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH=/app

# root 가 아닌 사용자 생성
RUN groupadd -r autoclip && useradd -r -g autoclip autoclip

# 런타임 의존성 설치
RUN apt-get update && apt-get install -y \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# 작업 디렉터리 설정
WORKDIR /app

# 빌드 단계에서 파일 복사
COPY --from=backend-builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=backend-builder /usr/local/bin /usr/local/bin
COPY --from=frontend-builder /app/frontend/dist /app/frontend/dist

# 프로젝트 파일 복사
COPY backend/ ./backend/
COPY scripts/ ./scripts/
COPY scripts/ops/init_database.py ./
COPY env.example .env
COPY docker/docker-entrypoint.sh ./

# 필요한 디렉터리 생성
RUN mkdir -p data/projects data/uploads data/temp data/output logs

# 권한 설정
RUN chown -R autoclip:autoclip /app
RUN chmod +x *.sh
RUN chmod +x docker-entrypoint.sh
RUN chmod -R 755 data logs

# root 가 아닌 사용자로 전환
USER autoclip

# 포트 노출
# Web UI and API share the same listener; Compose publishes it on 3000 and 8000.
EXPOSE 8000

# 헬스 체크
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health/ || exit 1

# 시작 명령
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
