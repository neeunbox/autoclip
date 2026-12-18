# Auto Clips Frontend

React + TypeScript + Vite + Ant Design 기반 영상 자동 클립 프런트엔드 앱입니다.

## 기능

### 🎯 핵심 기능
- **영상 업로드**: 영상 파일과 자막 파일을 끌어다 놓아 업로드
- **스마트 처리**: AI가 영상의 하이라이트 구간을 자동 추출
- **클립 관리**: 영상 클립 보기, 편집, 다운로드
- **모음집 만들기**: AI 추천 모음집 + 직접 모음집 만들기
- **실시간 모니터링**: 처리 진행 상황 실시간 표시

### 🎨 사용자 인터페이스
- **현대적 디자인**: Ant Design 컴포넌트 라이브러리 기반
- **반응형 레이아웃**: 데스크톱과 모바일 지원
- **직관적 조작**: 끌어서 정렬, 한 번에 다운로드
- **상태 표시**: 처리 상태와 진행률을 명확하게 표시

## 기술 스택

- **프런트엔드 프레임워크**: React 18 + TypeScript
- **빌드 도구**: Vite
- **UI 컴포넌트**: Ant Design
- **상태 관리**: Zustand
- **라우팅**: React Router DOM
- **HTTP 클라이언트**: Axios
- **끌어 놓기**: React Beautiful DnD
- **영상 재생**: React Player
- **파일 업로드**: React Dropzone

## 빠른 시작

### 요구 사항
- Node.js >= 16
- npm 또는 yarn

### 의존성 설치
```bash
npm install
# 또는
yarn install
```

### 개발 서버 실행
```bash
npm run dev
# 또는
yarn dev
```

http://localhost:3000 에 접속

### 프로덕션 빌드
```bash
npm run build
# 또는
yarn build
```

## 프로젝트 구조

```
frontend/
├── public/                 # 정적 리소스
├── src/
│   ├── components/         # 재사용 컴포넌트
│   │   ├── Header.tsx      # 페이지 머리글
│   │   ├── FileUpload.tsx  # 파일 업로드 컴포넌트
│   │   └── ProjectCard.tsx # 프로젝트 카드
│   ├── pages/              # 페이지 컴포넌트
│   │   ├── HomePage.tsx    # 프로젝트 홈
│   │   └── ProjectDetailPage.tsx # 프로젝트 상세 페이지
│   ├── services/           # API 서비스
│   │   └── api.ts          # API 인터페이스 정의
│   ├── store/              # 상태 관리
│   │   └── useProjectStore.ts # 프로젝트 상태
│   ├── App.tsx             # 앱 메인 컴포넌트
│   ├── main.tsx            # 앱 진입점
│   └── index.css           # 전역 스타일
├── package.json
├── vite.config.ts          # Vite 설정
├── tsconfig.json           # TypeScript 설정
└── README.md
```

## 페이지 설명

### 프로젝트 홈 (`/`)
- 프로젝트 목록 표시
- 검색과 필터
- 새 프로젝트(파일 업로드)
- 프로젝트 상태 모니터링

### 프로젝트 상세 페이지 (`/project/:id`)
- 프로젝트 정보와 처리 상태
- 영상 클립 관리
- AI 모음집 표시
- 직접 모음집 만들기
- 다운로드와 내보내기

## 컴포넌트 설명

### FileUpload
- 끌어 놓기와 클릭 업로드 지원
- 파일 형식 검사
- 업로드 진행률 표시
- 프로젝트 자동 생성

### ProjectCard
- 프로젝트 정보 표시
- 상태 표시기
- 빠른 작업 버튼
- 진행률 막대 표시

## API 인터페이스

프런트엔드는 `/api` 프록시로 백엔드와 통신하며, 주요 인터페이스는 다음과 같습니다.

- `GET /api/projects` - 프로젝트 목록 가져오기
- `POST /api/projects` - 새 프로젝트 만들기
- `GET /api/projects/:id` - 프로젝트 상세 가져오기
- `POST /api/projects/:id/upload` - 파일 업로드
- `POST /api/projects/:id/process` - 처리 시작
- `GET /api/projects/:id/status` - 처리 상태 가져오기
- `PUT /api/projects/:id/clips/:clipId` - 클립 수정
- `PUT /api/projects/:id/collections/:collectionId` - 모음집 수정
- `GET /api/projects/:id/download` - 영상 다운로드

## 개발 설명

### 상태 관리
Zustand로 가볍게 상태를 관리하며, 주로 다음을 관리합니다.
- 프로젝트 목록과 현재 프로젝트
- 영상 클립과 모음집 데이터
- 로딩 상태와 오류 정보

### 스타일 규칙
- Ant Design 테마 색상 사용
- 반응형 디자인, 모바일 지원
- 통일된 간격과 모서리 둥글기 규칙
- 사용자 정의 스크롤바와 호버 효과

### 타입 정의
모든 데이터 구조에 TypeScript 타입 정의가 있어 타입 안전성을 보장합니다.

## 배포 설명

### 개발 환경
```bash
npm run dev
```

### 프로덕션 환경
```bash
npm run build
npm run preview
```

### Docker 배포
```dockerfile
FROM node:16-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build
EXPOSE 3000
CMD ["npm", "run", "preview"]
```

## 향후 개선

### 기능 강화
- [ ] 온라인 영상 편집
- [ ] 일괄 작업
- [ ] 여러 형식으로 내보내기
- [ ] 사용자 권한 관리
- [ ] 클라우드 저장소 연동

### 성능 최적화
- [ ] 가상 스크롤
- [ ] 이미지 지연 로딩
- [ ] 코드 분할
- [ ] 캐시 전략

### 사용자 경험
- [ ] 단축키 지원
- [ ] 테마 전환
- [ ] 다국어 지원
- [ ] 접근성

## 기여 안내

1. 프로젝트 Fork
2. 기능 브랜치 만들기
3. 변경 사항 커밋
4. 브랜치에 푸시
5. Pull Request 만들기

## 라이선스

MIT License