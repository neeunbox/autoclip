# 변경 이력

이 문서는 AutoClip 프로젝트의 중요한 변경 사항을 모두 기록합니다.

형식은 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)를 따르고,
프로젝트는 [유의적 버전](https://semver.org/lang/zh-CN/)을 따릅니다.

## [未发布]

_（本周尚无改动）_

## [1.7.8] - 2026-12-17

### 要点

#### English
- **Four Security Pillars (`#1243`, `#1244`, `#1248`, `#1249`, `#1250`)**: encrypted API keys at rest via OS secret stores (Windows DPAPI / macOS Keychain / Linux `0600` file fallback with transparent migration, `#1249`); masked keys in settings responses with token/loopback auth enforcement and loopback-bound Docker (`#1243`); hardened project file path containment, SSRF defense, non-loopback API auth, and proxy host trust (`#1244`); added Studio Chromium rendering sandbox and split `settings.py` (`#1250`); made `sponsor_promo` schema forward-compatible and added CI dependency audit (`#1248`)
- **Zero-Config 4-Layer Smart Model Routing (`#1245`, `#1213`)**: automatically resolves optimal analysis/vision/ASR connections when pasting an API key with zero manual setup, fixes `compatible` provider attribution (`#1245`), and surfaces Get API Key / docs links on dynamic cloud provider cards (`#1213`)
- **2-Tier Deterministic Render Fallback & Template / Orientation Fixes (`#1239`, `#1237`, `#1235`, `#1108`)**: introduced a 2-tier deterministic software render fallback ladder (`#1239`), honored explicit `landscape` override (`#1005`), fixed `podcast_en` overlap (`#1103`) and `streamer_pip`/`gta_wasted` framing (`#1155`/`#1158`) (`#1237`), standardized canonical `StyleDocument` across Style Clone & synthesis (`#1235`), and validated zero-key render plans before output generation (`#1108`)
- **Pipeline, Runtime & CI Hardening (`#1255`, `#1238`, `#1234`, `#1236`, `#1233`, `#1104`, `#1241`, `#1242`)**: hardened `srt_acoustics` against `numpy` import/OOM (`CQ`/`D6`) and `download_recovery` against yt-dlp `RequestError` `UnicodeEncodeError` (`D8`) (`#1255`); tagged cloner `download_failed` (`D3`), guarded `formatDateTime` (`FRONTEND-Z`), and enforced UTF-8 subprocess I/O (`J`) (`#1238`); enforced subprocess timeouts and SQLite `busy_timeout`/WAL via AST contract (`#1234`); modularized `pipeline_adapter_parts/` (`#1236`); added Persian (`fa`) tray/quit labels (`#1104`) and official Homebrew Cask install docs across all 20 READMEs (`#1233`)

#### 中文
- **4대 보안 기둥 전면 강화(`#1243`, `#1244`, `#1248`, `#1249`, `#1250`)**: OS 기본 암호화 키 저장소 도입(Windows DPAPI / macOS Keychain / Linux `0600` 파일 대체, 사용자 모르게 자동 이전, `#1249`); 설정 API의 키 가림 + 비루프백 토큰 인증 가드 + Docker 루프백 바인딩(`#1243`); 프로젝트 파일 경로 격리, SSRF 방어, 비루프백 API 인증, 프록시 신뢰 호스트 검사 강화(`#1244`); Studio Chromium 샌드박스 렌더링과 `settings.py` 모듈 분리(`#1250`); `sponsor_promo`가 모르는 필드를 앞으로도 받아들이도록 호환 처리하고 CI 의존성 보안 감사 연결(`#1248`)
- **키만 붙여 넣으면 되는 무설정 4단계 스마트 모델 라우팅(`#1245`, `#1213`)**: 키를 붙여 넣으면 4단계 기능 매칭과 최적 모델 구성을 자동으로 끝내고, `compatible` 사용자 정의 연결의 귀속 기준을 수정(`#1245`), 동적 클라우드 업체 상세 페이지에 API 키 받기(获取 API Key)와 문서 링크를 바로 표시(`#1213`)
- **렌더링 2단계 결정적 자가 복구 대체와 가로 화면/템플릿 수정(`#1239`, `#1237`, `#1235`, `#1108`)**: 2단계 결정적 소프트웨어 렌더링 자가 복구 대체 단계 추가(`#1239`); 직접 선택한 `landscape` 가로 화면 덮어쓰기 존중(`#1005`), `podcast_en` 자막 겹침(`#1103`)과 `streamer_pip`/`gta_wasted` 구도 수정(`#1155`/`#1158`)(`#1237`); Style Clone과 합성 경로의 표준 `StyleDocument` 통일(`#1235`); 키 없는 렌더링 계획 사전 검사 도입(`#1108`)
- **안정성 근본 수정과 국제화/문서 정비(`#1255`, `#1238`, `#1234`, `#1236`, `#1233`, `#1104`, `#1241`, `#1242`)**: `srt_acoustics`의 `numpy` 가져오기/OOM 예외 대응(`CQ`/`D6`)과 `download_recovery`의 yt-dlp `RequestError` 인코딩 예외 처리(`D8`) 강화(`#1255`); 복제기 `download_failed` 표시(`D3`), `formatDateTime` 보호(`FRONTEND-Z`), 하위 프로세스 UTF-8 강제(`J`)(`#1238`); AST 계약으로 하위 프로세스 시간 제한과 SQLite `busy_timeout`/WAL 강제(`#1234`); `pipeline_adapter_parts/` 분리(`#1236`); 페르시아어(`fa`) 트레이 메뉴와 macOS 종료 문구 보강(`#1104`), 20개 언어 README에 Homebrew Cask 설치 안내 추가(`#1233`)

### Fixes & Improvements

- **Security Architecture (PR #1243, #1244, #1248, #1249, #1250)**: Implemented OS-level encrypted secret store (DPAPI / Keychain / `0600` file) with transparent migration (`#1249`), Studio Chromium rendering sandbox (`#1250`), masked settings API keys & loopback/Docker guards (`#1243`), project file containment / SSRF / proxy host trust (`#1244`), and forward-compatible `sponsor_promo` + CI dependency audit (`#1248`).
- **Zero-Config Model Routing & Provider UX (PR #1245, #1213)**: Added 4-layer dynamic sponsor model routing on key paste and fixed `compatible` provider attribution (`#1245`); surfaced Get API Key & docs links on dynamic cloud provider cards (`#1213`).
- **Deterministic Rendering & Template Fixes (PR #1239, #1237, #1235, #1108)**: Added 2-tier deterministic software render fallback (`#1239`), fixed `landscape` override, `podcast_en` overlap, and `streamer_pip`/`gta_wasted` framing (`#1237`), canonicalized `StyleDocument` across synthesis & clone jobs (`#1235`), and validated zero-key render plans before writing outputs (`#1108`).
- **Reliability, Telemetry & Packaging Docs (PR #1255, #1238, #1234, #1236, #1104, #1233, #1241, #1242)**: Hardened `srt_acoustics` (`CQ`/`D6`) & `download_recovery` (`D8`) (`#1255`), tagged cloner `download_failed` (`D3`), guarded `formatDateTime` (`FRONTEND-Z`), and forced UTF-8 subprocesses (`J`) (`#1238`), enforced subprocess timeouts & SQLite `busy_timeout`/WAL (`#1234`), split `pipeline_adapter_parts/` (`#1236`), added `fa` tray/quit labels (`#1104`), added Homebrew Cask docs (`#1233`), restored root `CODE_SIGNING_POLICY.md` (`#1242`), and added CI caches (`#1241`).

### 수정 및 개선

- **보안 체계 업그레이드(PR #1243, #1244, #1248, #1249, #1250)**: OS 기본 암호화 키 저장소와 자동 이전(`#1249`), Studio Chromium 렌더링 샌드박스(`#1250`), 설정 키 가림과 루프백/Docker 보안 가드(`#1243`), 경로 이탈/SSRF/신뢰 프록시 방어(`#1244`), `sponsor_promo` 향후 호환과 의존성 감사(`#1248`)를 도입했습니다.
- **무설정 스마트 라우팅과 업체 사용 경험(PR #1245, #1213)**: 키만 붙여 넣으면 바로 쓰는 4단계 동적 모델 라우팅을 구현하고 `compatible` 귀속을 수정했으며(`#1245`), 동적 업체 상세 페이지에 키와 문서 바로가기를 추가했습니다(`#1213`).
- **렌더링 대체와 템플릿 구도 수정(PR #1239, #1237, #1235, #1108)**: 2단계 결정적 소프트웨어 렌더링 자가 복구를 도입하고(`#1239`), 가로 화면 덮어쓰기, `podcast_en` 자막 겹침, `streamer_pip`/`gta_wasted` 구도를 수정했으며(`#1237`), 표준 `StyleDocument`를 통일하고(`#1235`) 키 없는 렌더링 계획을 검사합니다(`#1108`).
- **안정성, 인코딩 가드와 개발 기반(PR #1255, #1238, #1234, #1236, #1104, #1233, #1241, #1242)**: `srt_acoustics`(`CQ`/`D6`)와 `download_recovery`(`D8`)를 강화하고(`#1255`), `D3`/`FRONTEND-Z`/하위 프로세스 UTF-8을 수정했으며(`#1238`), AST 계약으로 하위 프로세스 시간 제한과 SQLite `busy_timeout`/WAL을 강제하고(`#1234`), `pipeline_adapter_parts/`를 분리했으며(`#1236`), `fa` 트레이 문구를 보강하고(`#1104`), 모든 README에 Homebrew Cask 설치 명령을 추가했으며(`#1233`), 루트 `CODE_SIGNING_POLICY.md`를 복구하고(`#1242`) CI 캐시를 켰습니다(`#1241`).

## [1.7.7] - 2026-12-16

### 要点

#### English
- **Windows Render Watchdog & Crash Diagnostics (`#1177`)**: eliminated false-positive watchdog kills on Windows during active FFmpeg/AI rendering and added structured Windows crash diagnostics collection
- **Unified Live `/models` 404 Self-Healing Across Providers (`#1178`, `#1198`)**: replaced static hardcoded Gemini fallback tables with a unified live `/models` 404 recovery flow across all providers, plus frame-extract tolerance, download cleanup guards, and export disk prechecks
- **Optional Native-Extension Safety & Deterministic `timeline_empty` Fallback (`#1167`, `#1192`, `#1230`)**: unified lazy native-extension loading with an AST CI guard blocking bare C-extension imports (`numpy` / `cv2` / `onnxruntime`), closed `srt_acoustics` & `editorial_v2` optional-dependency crash paths, and hardened `timeline_empty` deterministic fallback and `CV`/`CY`/`CT` runtime resilience
- **Style Clone Beta & Externalized JS Renderers (`#1161`, `#1193`)**: added Style Clone Beta observability, text-only routing, and preview fallbacks (`#1161`), and externalized caption/layer JS renderers under a `node --check` verification gate (`#1193`)
- **Commerce 402 Recharge UX, PoYo Delisting & Repo Declutter (`#1171`, `#1172`, `#1176`, `#1179`, `#1224`, `#1225`)**: added amber HTTP 402 recharge UX with dynamic sponsor `rechargeTarget` and attributed APIMart `topup_url` recovery backed by a single provider/sponsor policy SoT, delisted PoYo AI cleanly with legacy compatibility preserved, added conversion/sponsor link contracts, and decluttered the repository root (`docs/CHANGELOG.md`, `packaging/mcpb/`)

#### 中文
- **Windows 렌더링 중 감시기 오작동 방지와 충돌 진단(`#1177`)**: Windows에서 렌더링(FFmpeg/AI)이 활발할 때 감시기가 프로세스를 잘못 종료하는 문제를 근본적으로 고치고, 구조화된 Windows 충돌 진단 수집을 추가
- **모든 업체 공통 실시간 `/models` 404 자가 복구(`#1178`, `#1198`)**: 하드코딩된 Gemini 모델 대체 표를 없애고, 모든 모델 업체에 실시간 `/models` 조회 기반 404 자동 전환 자가 복구 경로를 통일 적용했으며, 프레임 추출 오류 허용, 다운로드 가드, 내보내기 디스크 사전 검사를 보강
- **저장소 전체 네이티브 C 확장 안전 가드와 `timeline_empty` 결정적 대체(`#1167`, `#1192`, `#1230`)**: 선택적 네이티브 C 확장 로더를 하나로 모으고 저장소 전체 AST 검사로 직접 가져오기를 막았으며, `srt_acoustics` / `editorial_v2` 예외 우회를 수정하고 `timeline_empty` 결정적 대체와 `CV`/`CY`/`CT` 안정성 수정을 보완
- **Style Clone Beta 관측성과 외부 JS 렌더러(`#1161`, `#1193`)**: Style Clone Beta 관측 지표, 텍스트 전용 라우팅, 미리보기 대체를 추가하고(`#1161`), 자막/레이어 JS 렌더링 템플릿을 외부 파일로 빼서 `node --check` 문법 검사에 포함(`#1193`)
- **후원사 402 충전 안내, PoYo 내림, 저장소 정리(`#1171`, `#1172`, `#1176`, `#1179`, `#1224`, `#1225`)**: 호박색 HTTP 402 충전 안내 UX, 동적 후원사 `rechargeTarget`과 귀속 `topup_url`의 단일 정책 원천을 도입하고, PoYo AI를 매끄럽게 내렸으며(기존 설정 호환 유지), 설정 전환 지표와 CI 계약 검사를 보완하고 저장소 루트 폴더를 간소화

### Fixes & Improvements

- **Windows Watchdog & Crash Diagnostics (PR #1177)**: Prevented false watchdog restarts during active renders on Windows and captured crash diagnostic context.
- **Unified Provider 404 Model Recovery & Preflights (PR #1178, #1198)**: Unified live `/models` 404 recovery across providers, retired static Gemini fallback tables (`#1198`), and hardened frame-extract tolerance, download cleanup guards, and export disk prechecks (`#1178`).
- **Native-Extension Loader Guard & `timeline_empty` Resilience (PR #1167, #1192, #1230)**: Guarded broken `numpy` init in `srt_acoustics` with `editorial_v2` fallback (`#1167`), unified optional native-extension loading with an AST bare-import CI contract (`#1192`), and closed remaining bare native imports, `production`/`timeline_empty` bypasses, and `CV`/`CY`/`CT` edge failures (`#1230`).
- **Style Clone Beta Reliability (PR #1161, #1193)**: Added Style Clone Beta observability, text-only model routing, and preview fallbacks (`#1161`); externalized caption/layer JS renderers with a `node --check` gate (`#1193`).
- **Provider Commerce, Delisting & Repo Hygiene (PR #1152, #1171, #1172, #1176, #1179, #1224, #1225)**: Added amber 402 recharge UX, dynamic sponsor `rechargeTarget`, and unified `topup_url` policy SoT (`#1176`, `#1179`); delisted PoYo AI cleanly while keeping legacy configs functional (`#1172`); added provider save conversion telemetry & sponsor link CI contract (`#1171`); decluttered repository root (`#1225`) and updated README showcase (`#1152`) & ops triage routing (`#1224`).

### 수정 및 개선

- **Windows 감시기 오작동 방지와 충돌 진단(PR #1177)**: Windows 렌더링 중 감시기의 잘못된 종료를 없애고 충돌 진단 수집을 보완했습니다.
- **모든 업체 실시간 `/models` 404 자가 복구와 사전 가드(PR #1178, #1198)**: 업체별 실시간 `/models` 404 자가 복구를 통일하고 하드코딩된 Gemini 대체 표를 없앴으며(`#1198`), 프레임 추출 오류 허용, 다운로드 정리 가드, 내보내기 디스크 사전 검사를 강화했습니다(`#1178`).
- **네이티브 확장 안전 로딩과 `timeline_empty` 대체(PR #1167, #1192, #1230)**: `srt_acoustics`의 깨진 `numpy` 환경을 보호하고 `editorial_v2`로 안전하게 대체되게 했으며(`#1167`), 선택적 네이티브 C 확장 로딩을 통일하고 AST 검사를 연결했고(`#1192`), 직접 가져오기 정리, `timeline_empty` 결정적 대체, `CV`/`CY`/`CT` 수정을 보완했습니다(`#1230`).
- **Style Clone Beta 안정성 향상(PR #1161, #1193)**: 관측성, 텍스트 전용 라우팅, 미리보기 대체를 보완하고(`#1161`), 자막/레이어 JS 렌더러를 외부 파일로 빼서 `node --check` 검사에 연결했습니다(`#1193`).
- **상업화 402 안내, PoYo 내림, 저장소 정돈(PR #1152, #1171, #1172, #1176, #1179, #1224, #1225)**: 402 충전 안내 UX, 동적 후원사 충전 대상, 통일된 `topup_url` 정책 원천을 도입했습니다(`#1176`, `#1179`). PoYo AI 입구를 내리고 기존 설정 호환을 유지했습니다(`#1172`). 업체 설정 저장 지표와 후원 링크 계약을 도입했습니다(`#1171`). 루트 폴더 정돈(`#1225`)과 문서/피드백 분류 개선(`#1152`, `#1224`)을 마쳤습니다.

## [1.7.6] - 2026-12-14

### 要点

#### English
- **Wave 7 & 7.5 Reliability Hardening (`#1135`, `#1148`)**: expanded SQLite `QueuePool` capacity and released media streaming connections early to eliminate pool starvation; tightened chapter bounds and rescue paths for `timeline_empty` and `vision`/`provider_error` (`#1135`); added dynamic disk headroom thresholds with HTTP 507 intake guard and automatic batch-queue pause on low disk, `ModelResponseInvalid` rescue, and dynamic HTTP 504 timeout handling for clean source exports (`#1148`)
- **Style Clone Beta (`#1138`, `#1140`, `#1141`, `#1143`, `#1147`, `#1151`)**: upgraded Style Clone (Beta) with the 7-axis orthogonal `CaptionStyleSpec` IR & `StyleDocument v2` source, offline glyph font fitting with bundled OFL CJK/Latin fonts, pixel color calibration, dual-aspect (landscape/portrait) rendering, face & source-text avoidance cues for portrait layouts, natural-language refinement with undo & editable copy workflow, independent Labs toggle handling, and a subtle `Beta` badge pill
- **Zero-Modal Text-Based Quote Remix (`#1079`, `#1139`)**: remix quotes across drafts in the same Studio project inline (`Segments | Transcript | Remix`) reusing the main player, with audition preview, optional AI quote picks on the selected text connection, duration-capped copy saving, and FCPXML line-break & playback-order subtitle fixes (integrated from `#1099`, thanks `@Deeeeex`)
- **Highlight Ordering, Multilingual Covers & Packaging (`#1131`, `#1136`, `#1137`, `#1145`)**: validated ordered highlight quotes across rolling subtitles (`#1131`); unified Hangul + Latin-Extended cover font fallback and added `portrait_layout` option for zero-key flows (`#1136`, integrated from `#1109`, thanks `@neeunbox`); synced Homebrew Cask (`autoclip.tv` homepage, macOS Ventura+) & WinGet 1.6.0 manifests (`#1137`), and updated MetaSota sponsor copy (`#1145`)

#### 中文
- **Wave 7 & 7.5 안정성 집중 작업(`#1135`, `#1148`)**: SQLite `QueuePool`을 늘리고 스트리밍 조회 연결을 일찍 풀어 연결 풀 고갈을 근본적으로 막았으며, 챕터 경계, `timeline_empty`, `vision`/`provider_error` 구제 우회를 수정(`#1135`); 동적 디스크 여유 임계값, 디스크 가득 참 시 가져오기 HTTP 507 차단과 일괄 대기열 자동 일시정지, `ModelResponseInvalid` 대체 구제, 포장 없는 깨끗한 원본 내보내기의 동적 시간 초과 504 보호 도입(`#1148`)
- **Style Clone Beta 스타일 복제 체계(`#1138`, `#1140`, `#1141`, `#1143`, `#1147`, `#1151`)**: Style Clone(Beta)을 7축 직교 `CaptionStyleSpec`과 `StyleDocument v2` 스타일 원천으로 올리고, 오프라인 글리프 맞춤과 동봉 OFL 중·영 글꼴, 픽셀 단위 색 보정, 가로·세로 두 화면비 렌더링, 세로 화면 얼굴·원본 글자 피하기 입력, 자연어 미세 조정/되돌리기/사본 편집, 독립 Labs 스위치 수정, `Beta` 배지를 추가
- **Studio 창 없는 텍스트 편집(文本剪辑) 초안 간 리믹스(`#1079`, `#1139`)**: 제자리에서 `분할 | 전문 | 편집`(`分段 | 全文 | 剪辑`)을 지원하고 메인 플레이어를 재사용하며, 초안을 넘나들며 원래 대사를 고르고 순서를 바꾸고 꼭 남길 구간을 고정하고 미리 듣고, 현재 텍스트 모델로 AI 문장 선택(선택 사항)을 써서 길이 제한 사본으로 저장 가능; 프로젝트 패키지 자막을 완성본 순서로 정렬하고 FCPXML 줄바꿈 문제도 수정(`#1099`에서 통합, `@Deeeeex`님 감사합니다)
- **하이라이트 순서, 다국어 표지, 배포 동기화(`#1131`, `#1136`, `#1137`, `#1145`)**: 생략 인용과 흐르는 자막에서의 하이라이트 순서 검사와 동점 정렬 수정(`#1131`); 한글과 라틴 확장 표지 글꼴 대체를 통일하고 키 없는 `portrait_layout` 옵션 추가(`#1136`, `#1109`에서 통합, `@neeunbox`님 감사합니다); Homebrew Cask(`autoclip.tv` 홈페이지와 macOS Ventura 최소 버전)와 WinGet 1.6.0 배포 목록 동기화(`#1137`), 미타 테크(秘塔科技) 후원 문구 갱신(`#1145`)

### Fixes & Improvements

- **Wave 7 & 7.5 Reliability (PR #1135, #1148)**: Fixed chapter boundary edge cases, expanded SQLite `QueuePool` & released streaming DB sessions early, closed `timeline_empty` & `vision`/`provider_error` rescue bypasses (`#1135`); introduced dynamic disk-headroom guard with HTTP 507 intake rejection and batch-queue auto-pause, `ModelResponseInvalid` rescue, and clean-export dynamic 504 timeout (`#1148`).
- **Style Clone Beta (PR #1138, #1140, #1141, #1143, #1147, #1151)**: Expanded blueprint geometry/paint schema, fixed animation cache digest, and failed fast on vision errors (`#1138`); added offline glyph font fitting, bundled OFL fonts, glow/angles/emoji, and Latin word-wrap fix (`#1140`); shipped 7-axis orthogonal `CaptionStyleSpec` IR, bilingual CJK fitting, pixel color calibration, and dual-aspect rendering (`#1141`); added `StyleDocument v2`, dynamic measurement, semantic bindings, multi-layer layout, and edit-copy workflow (`#1143`); improved fidelity and portrait face/source-text avoidance (`#1147`); added subtle `Beta` badge pill (`#1151`).
- **Cross-Draft Text Quote Remix (PR #1139, #1079)**: Added zero-modal quote remix across drafts in the same Studio project with audition, optional AI picks on the active text connection, duration-capped copy saving, and playback-ordered subtitles / FCPXML line breaks (thanks `@Deeeeex`).
- **Highlights, Multilingual Covers & Packaging (PR #1131, #1136, #1137, #1145)**: Validated ordered highlight quotes across rolling subtitles (`#1131`); unified Hangul + Latin-Extended cover font fallback and `portrait_layout` option (`#1136`, thanks `@neeunbox`); synced Homebrew Cask (`autoclip.tv` / `macos: :ventura`) & WinGet 1.6.0 manifests (`#1137`); updated MetaSota sponsor copy (`#1145`).

### 수정 및 개선

- **Wave 7 & 7.5 안정성 수정(PR #1135, #1148)**: 챕터 경계를 수정하고 SQLite `QueuePool`을 늘리며 스트리밍 세션을 일찍 풀었고, `timeline_empty`와 `vision`/`provider_error` 구제 경로를 보완했습니다(`#1135`). 동적 디스크 임계값 + 507 가져오기 차단 + 디스크 가득 참 시 일괄 대기열 일시정지, `ModelResponseInvalid` 대체, 깨끗한 원본 내보내기 동적 시간 초과 504를 도입했습니다(`#1148`).
- **Style Clone Beta(PR #1138, #1140, #1141, #1143, #1147, #1151)**: 블루프린트 기하/그리기 schema를 넓히고 애니메이션 캐시 요약과 비전 빠른 실패를 수정했습니다(`#1138`). 오프라인 글리프 맞춤, 동봉 OFL 글꼴, 발광/각도/Emoji와 라틴 줄바꿈 수정을 추가했습니다(`#1140`). 7축 직교 `CaptionStyleSpec`, 2개 언어 CJK 맞춤, 픽셀 색 보정, 가로·세로 두 화면비 렌더링을 도입했습니다(`#1141`). `StyleDocument v2`, 동적 측정, 의미 바인딩, 다층 레이아웃, 사본 편집을 출시했습니다(`#1143`). 복제 재현도와 세로 화면 얼굴/원본 글자 피하기를 개선했습니다(`#1147`). 가벼운 `Beta` 배지를 추가했습니다(`#1151`).
- **Studio 초안 간 텍스트 편집(PR #1139, #1079)**: 같은 프로젝트 안에서 초안을 넘나들며 제자리에서 문장을 골라 리믹스하고, 미리 듣고, 현재 텍스트 모델의 AI 문장 선택(선택 사항)을 쓰고, 길이 제한 사본으로 저장하며, 자막을 완성본 순서로 정렬하고 FCPXML 줄바꿈을 수정했습니다(`@Deeeeex`님 감사합니다).
- **하이라이트 순서, 다국어 표지, 배포 목록(PR #1131, #1136, #1137, #1145)**: 생략 인용과 흐르는 자막의 동점 정렬을 수정했습니다(`#1131`). 한글과 라틴 확장 표지 글꼴 대체를 통일하고 `portrait_layout`을 추가했습니다(`#1136`, `@neeunbox`님 감사합니다). Homebrew Cask와 WinGet 1.6.0 목록을 동기화했습니다(`#1137`). 미타 테크(秘塔科技) 후원 문구를 갱신했습니다(`#1145`).

## [1.7.5] - 2026-12-13

### 要点

#### English
- **Unified Publish Studio, Global Calendar & Smart Batch Scheduler (`#1116`, `#1118`, `#1120`–`#1122`, `#1125`, `#1127`–`#1129`)**: launched the unified 55/45 Publish Composer, global interactive Publish Calendar with detail drawer, `PlatformCapabilityContract` / `PublishJobRunner`, smart batch scheduling (`/publish/records` & `/batch-schedule`), fail-closed private-publish guard blocking private Upload-Post submissions to X (`#1116`), segmented top header navigation, fixed Export MP4 CTA, Calm Premium AntD selects, reauth shortcut, and equal-height redesigned Home project cards with live cancel action
- **Wave 6 Reliability Hardening & Live Bug Fixes (`#1097`, `#1100`, `#1105`, `#1110`, `#1113`–`#1115`)**: isolated Windows Whisper worker with priority/OMP thread cap, heartbeat, and stderr capture plus bounded SQLite `QueuePool` WAL (`#1115`); landed Wave 6 P0 4-shot fixes (Windows watchdog/exit marker, `timeline_empty`, vision/analyze rescue, ASR/SenseVoice, `#1113`) and P1 live fixes (`#1111` Latin cover glyphs, download 404 UX, SQLite AM retry, render disk guard, `#1103`/`#1098` captions, `#1114`); packaged `gsap.min.js` + Windows Chrome/Edge discovery (`#1110`), fixed Japanese caption overlap on Douyin (`#1091`/`#1097`), and cleaned up Sentry noise & screening disk preflight (`#1100`, `#1105`)
- **Global LLM Concurrency, Resumable Shard Cache & Persian (`fa`) UI (`#979`, `#1048`)**: added provider-scoped admission control across text and vision inference without blocking validation probes, safe caps for Gemini and local models, live 1–8 cloud concurrency settings, resumable transcript window caching (`#1048`), and full Persian (`fa`) UI translation (`#979`)
- **Architecture Slimming, Package Distribution & Labs Polish (`#1090`, `#1106`, `#1117`, `#1119`)**: retired legacy AutoMotion v8/v10 engines (net `-29,054` lines) with packaged offline asset integrity guard (`#1117`), converged `AnalysisRecoveryPolicy` & shared LLM/vision retry helpers (`#1119`), added Homebrew Cask & WinGet 1.6.0 distribution manifests (`#1106`), and landed Sprint 1 AutoMotion blind-test fixes behind Labs (`#1090`)

#### 中文
- **새 통합 게시 스튜디오, 전체 게시 달력, 스마트 일괄 예약, 홈 카드 재디자인(`#1116`, `#1118`, `#1120`–`#1122`, `#1125`, `#1127`–`#1129`)**: 55/45 통합 게시 편성 화면, 전체 대화형 게시 달력과 상세 서랍, 통합 플랫폼 기능 계약(`PlatformCapabilityContract`)과 `PublishJobRunner`, 일괄 예약 API(`/publish/records` & `/batch-schedule`), X 플랫폼 비공개 게시 Fail-Closed 차단(`#1116`), 상단 구간 탐색, 고정 MP4 내보내기(导出 MP4) 주 버튼, Calm Premium 드롭다운과 재인증 바로가기를 출시하고, 홈의 처리 중 프로젝트 카드를 같은 높이로 재디자인하고 취소 동작을 추가
- **Wave 6 안정성 집중 작업과 실서비스 P0/P1 수정(`#1097`, `#1100`, `#1105`, `#1110`, `#1113`–`#1115`)**: Windows Whisper 하위 프로세스 격리(우선순위/OMP 스레드 상한/하트비트/stderr 수집)와 상한 있는 SQLite `QueuePool` WAL 도입(`#1115`); Wave 6 P0 네 가지 연속 수정(Windows 감시기와 종료 표시, `timeline_empty`, 비전/분석 구제, ASR/SenseVoice, `#1113`)과 실서비스 P1 수정 5건(`#1111` 표지 라틴 글리프, 다운로드 404 안내, SQLite 재시도, 렌더링 디스크 사전 검사, `#1103`/`#1098` 자막, `#1114`) 전달; `gsap.min.js` 동봉과 Windows Chrome/Edge 자동 탐지(`#1110`), 더우인(抖音) 일본어 자막 겹침 수정(`#1091`/`#1097`), Sentry 잡음 줄이기와 선별 전 디스크 사전 검사 완료(`#1100`, `#1105`)
- **전체 LLM 동시 실행 관문, 조각 이어하기 캐시, 페르시아어(`fa`) 화면(`#979`, `#1048`)**: provider별로 분리된 텍스트·비전 추론 동시 실행 허가 제어를 추가(검증 탐침은 막지 않음)하고, Gemini와 로컬 모델에 안전 상한을 두며, 클라우드 동시 실행 1–8 즉시 적용과 중단 뒤 검증된 자막 창 이어하기를 지원(`#1048`), 페르시아어(`fa`) 화면 번역 전체 추가(`#979`)
- **구조 대폭 경량화, 패키지 관리자 배포 목록, Labs 다듬기(`#1090`, `#1106`, `#1117`, `#1119`)**: 폐기된 AutoMotion v8/v10 엔진을 완전히 없애고(순감 29,054줄) 동봉 오프라인 자산 무결성 검사를 추가(`#1117`); `AnalysisRecoveryPolicy`를 하나로 모으고 LLM/비전 재시도 도우미를 통일(`#1119`); Homebrew Cask와 WinGet 1.6.0 배포 목록과 자동 테스트 추가(`#1106`), 기본 꺼짐 Labs 아래에 AutoMotion 블라인드 테스트 수정 병합(`#1090`)

### Fixes & Improvements

- **Unified Publish Studio, Calendar & Batch Scheduler (PR #1116, #1118, #1120–#1122, #1125, #1127–#1129)**: Added `PlatformCapabilityContract`, `PublishJobRunner`, `/publish/records`, and `/batch-schedule` (`#1118`); interactive global Publish Calendar & detail drawer (`#1120`); unified 55/45 Publish Composer & Studio batch scheduler (`#1121`); fail-closed private Upload-Post guard for X (`#1116`); Calm Premium AntD selects, segmented header nav, fixed Export MP4 CTA, responsive batch footer, 2×2 domestic grid, equal-height processing Home cards with cancel action, first-time-user copy polish, reauth shortcut, and `toFixed` crash guard (`#1122`, `#1125`, `#1127`–`#1129`).
- **Wave 6 Reliability & Live Bug Fixes (PR #1097, #1100, #1105, #1110, #1113–#1115)**: Hardened isolated Windows Whisper worker (priority/OMP cap/heartbeat/stderr) & bounded SQLite `QueuePool` (`#1115`); fixed Windows watchdog/exit marker, `timeline_empty`, vision/analyze rescue, and ASR/SenseVoice fallback (`#1113`); fixed `#1111` Latin cover glyphs, download 404 UX, SQLite AM retry, render disk guard, and `#1103`/`#1098` captions (`#1114`); packaged `gsap.min.js` + Windows Chrome/Edge discovery (`#1110`); fixed Japanese caption overlap on Douyin (`#1091`/`#1097`); silenced expected Bilibili SSL, model download network, and SenseVoice fallback Sentry noise with screening disk preflight (`#1100`, `#1105`).
- **Global LLM Concurrency, Shard Cache & Persian (`fa`) Locale (PR #979, #1048)**: Added provider-scoped admission control across text & vision inference with 1–8 live cloud concurrency and resumable transcript shard cache (`#1048`), plus Persian (`fa`) UI localization (`#979`).
- **Slim Architecture, Package Managers & Labs AutoMotion (PR #1090, #1106, #1117, #1119)**: Retired legacy AutoMotion v8/v10 engines (`-29,054` lines) with packaged offline asset integrity guard (`#1117`); converged `AnalysisRecoveryPolicy` and shared LLM/vision retry helpers (`#1119`); added Homebrew Cask & WinGet 1.6.0 manifests (`#1106`); landed Sprint 1 PiP 9:16 split & burned-caption guard behind Labs (`#1090`).

### 수정 및 개선

- **통합 게시 스튜디오, 전체 게시 달력, 일괄 예약(PR #1116, #1118, #1120–#1122, #1125, #1127–#1129)**: 통합 플랫폼 기능 계약, `PublishJobRunner`, `/publish/records`, `/batch-schedule`(`#1118`), 전체 대화형 게시 달력과 상세 서랍(`#1120`), 55/45 통합 게시 편성 화면과 일괄 예약(`#1121`), X 비공개 게시 Fail-Closed 차단(`#1116`)을 추가했습니다. Calm Premium 선택기, 상단 구간 탐색, 고정 MP4 내보내기 주 버튼, 국내 2×2 격자, 홈의 같은 높이 처리 중 프로젝트 카드와 취소 버튼, 처음 쓰는 사람용 문구, 재인증 바로가기, `toFixed` 충돌 방지 보호를 전반적으로 다듬었습니다(`#1122`, `#1125`, `#1127`–`#1129`).
- **Wave 6 안정성 강화와 실서비스 수정(PR #1097, #1100, #1105, #1110, #1113–#1115)**: Windows Whisper 격리 작업 프로세스(우선순위/OMP 상한/하트비트/stderr)와 상한 있는 SQLite `QueuePool`을 강화했습니다(`#1115`). Windows 감시기와 종료 표시, `timeline_empty`, 비전/분석 구제, ASR/SenseVoice를 수정했습니다(`#1113`). `#1111` 표지 라틴 글리프, 다운로드 404 안내, SQLite 재시도, 렌더링 디스크 가드, `#1103`/`#1098` 자막을 수정했습니다(`#1114`). `gsap.min.js` 동봉과 Windows Chrome/Edge 자동 탐지를 넣었습니다(`#1110`). 더우인(抖音) 일본어 자막 겹침을 수정했습니다(`#1091`/`#1097`). 빌리빌리(B站) SSL, 모델 다운로드 네트워크, SenseVoice 대체 관련 Sentry 잡음을 정리하고 선별 전 디스크 사전 검사를 추가했습니다(`#1100`, `#1105`).
- **전체 LLM 동시 실행, 조각 이어하기 캐시, 페르시아어 화면(PR #979, #1048)**: provider별로 분리된 텍스트/비전 추론 동시 실행 관문, 클라우드 동시 실행 1–8 즉시 적용, 조각 이어하기 캐시를 도입했습니다(`#1048`). 페르시아어(`fa`) UI 번역을 추가했습니다(`#979`).
- **구조 경량화, 패키지 관리자 목록, Labs 개선(PR #1090, #1106, #1117, #1119)**: 폐기된 AutoMotion v8/v10 엔진을 없애고(순감 29,054줄) 동봉 오프라인 자산 검사를 추가했습니다(`#1117`). `AnalysisRecoveryPolicy`를 하나로 모으고 재시도 도우미를 통일했습니다(`#1119`). Homebrew Cask와 WinGet 1.6.0 배포 목록을 추가했습니다(`#1106`). Labs 아래에 AutoMotion PiP 9:16 화면 분할과 자막 중복 굽기 방지 수정을 병합했습니다(`#1090`).

## [1.7.4] - 2026-12-11

### 要点

#### English
- **99% Success Rate Waves 4 & 5 Hardening (`#1051`, `#1052`, `#1055`, `#1056`, `#1058`, `#1080`–`#1084`)**: offloaded blocking sync calls in async routes to keep `/health` responsive (`PYTHON-FASTAPI-5Z`, `#1058`); added intake `disk_full` HTTP 507, cloner guards, ETA overflow root fix (`#1051`), visual-first & transient subtitle `local_quick_cut` rescue (`#1052`, `#1080`), HTTP 413 oversized-window halving (`#1055`), `yt-dlp` MKV/single-stream remux recovery & macOS `Resources` ffmpeg path fix (`#1081`), `ffmpeg` progress-heartbeat timeout extension & render-phase auto-resume (`#1082`), SenseVoice `RuntimeError` fallback to `whisper_local` (`#1083`), Windows self-pipe loopback startup retry (`#1084`), and `editorial_serif` CJK / subtitle burn recovery (`#1039`, `#1056`)
- **Zero-Modal Smart Range Picker & Live Home Progress (`#1061`, `#1062`, `#1074`)**: added an inline Smart Range Picker supporting URL `?t=` timestamps, video chapters, 12-frame filmstrip thumbnails, aspect-ratio bubbles, and URL preview range deduplication; surfaced live progress bars, current stages, and ETAs directly on in-progress Home project cards
- **Calm Premium UI Craft & 1-Click Settings (`#1045`, `#1063`, `#1069`, `#1070`, `#1076`, `#1077`)**: rolled out page-level loading skeletons, shared-axis transitions, unified `Dialog` migration, top-right Calm Stacked Toast (`acToast`) with inline copy micro-feedback, 2-line provider choice card clamping with tooltips (`#1076`), and 1-click AI provider switching in Settings
- **Community Fixes, MiniMax M4, AutoMotion v11 Labs & Slim Waves 21–31 (`#1020`, `#1040`, `#1043`, `#1050`, `#1053`, `#1054`, `#1059`, `#1060`, `#1064`, `#1067`, `#1068`, `#1071`, `#1073`, `#1075`, `#1078`, `#1085`–`#1088`)**: added MiniMax M4 transcript & vision support (`#1020` by `@octo-patch`), preserved wrapped lines in single-language SRT cues (`#1043` by `@agerescue`), skipped zero-length (`start == end`) ASR cues (`#1087` by `@myml`), enabled `.ts` / `.mts` / `.m2ts` MPEG-TS uploads on project import (`#1088` by `@myml`); integrated fail-closed AutoMotion v11 behind Labs (`#1040`), upgraded macOS notarization to `notarytool submit --no-wait` with resilient status polling (`#1054`), updated macOS notarized release docs (`#1050`) and CogFoundry sponsor listing (`#1067`), and modularized core pipelines across Slim Waves 21–31

#### 中文
- **99% 성공률 Wave 4 & Wave 5 전 과정 강화(`#1051`, `#1052`, `#1055`, `#1056`, `#1058`, `#1080`–`#1084`)**: 비동기 라우트의 블로킹 동기 호출을 스레드 풀로 넘겨 `/health`가 계속 응답하게 함(`PYTHON-FASTAPI-5Z`, `#1058`). 가져오기 디스크 부족 507 사전 점검, 클로너 동시 실행 보호, ETA 오버플로 근본 수정(`#1051`), 비전 우선·자막 분석 일시 장애 시 `local_quick_cut` 초안 구제(`#1052`, `#1080`), HTTP 413 큰 창 재귀 반분할(`#1055`), `yt-dlp` 병합 실패 시 MKV/단일 스트림 복구와 macOS `Resources` 경로 수정(`#1081`), `ffmpeg` 진행 하트비트 연장과 렌더 단계 이어 하기(`#1082`), SenseVoice 오류 시 `whisper_local` 자동 대체(`#1083`), Windows 셀프 파이프 루프백 시작 재시도(`#1084`), `editorial_serif` 중국어 글꼴과 자막 번인 일관성 수정(`#1039`, `#1056`)
- **팝업 없는 인라인 Smart Range Picker와 홈 실시간 진행 카드(`#1061`, `#1062`, `#1074`)**: 팝업 없는 3단계 인라인 구간 선택기 추가. URL `?t=` 타임스탬프, 챕터, 12프레임 필름 썸네일 띠, 비율 말풍선, 중복 구간 제거를 기본 지원함. 홈의 진행 중 프로젝트 카드에 실시간 진행 막대, 현재 단계, 남은 예상 시간을 바로 표시함
- **사이트 전체 Calm Premium 시각 효과 다듬기와 설정 페이지 원클릭 서비스 제공자 전환(`#1045`, `#1063`, `#1069`, `#1070`, `#1076`, `#1077`)**: 사이트 전체 페이지 단위 스켈레톤 화면, 공유 축 전환 효과, 기본 `Dialog`로 이전, 오른쪽 위 Calm Stacked Toast(`acToast`), 인라인 복사 피드백, 서비스 제공자 선택 카드 설명 2줄 자르기 + Tooltip(`#1076`)을 통일함. 설정 페이지에서 AI 서비스 제공자 원클릭 전환과 라이트 모드 폼 개선을 지원함
- **커뮤니티 기여 수정, MiniMax M4, AutoMotion v11 실험실, Slim Waves 21–31(`#1020`, `#1040`, `#1043`, `#1050`, `#1053`, `#1054`, `#1059`, `#1060`, `#1064`, `#1067`, `#1068`, `#1071`, `#1073`, `#1075`, `#1078`, `#1085`–`#1088`)**: MiniMax M4 텍스트·비전 모델 지원 추가(`#1020`, `@octo-patch`), 단일 언어 줄바꿈 SRT가 이중 언어로 잘못 나뉘어 둘째 줄이 사라지던 문제 수정(`#1043`, `@agerescue`), `start == end` 길이 0 ASR 자막을 건너뛰어 블록 전체 전사 실패 방지(`#1087`, `@myml`), 프로젝트 가져오기 API에 `.ts` / `.mts` / `.m2ts` MPEG-TS 영상 업로드 지원(`#1088`, `@myml`). 기본 꺼짐 Labs에 AutoMotion v11 메인 경로 통합(`#1040`), macOS 공증을 `notarytool submit --no-wait` + `-1001` 대비 상태 폴링으로 개선(`#1054`), macOS 공증 배포 안내(`#1050`)와 CogFoundry 후원 자리(`#1067`) 갱신, Slim Waves 21–31 백엔드 핵심 엔진 모듈 분리 완료

### Fixes & Improvements

- **99% Reliability Wave 4 (PR #1051, #1052, #1055, #1056, #1058)**: Added intake `disk_full` HTTP 507 guard, cloner guards, and ETA overflow fix (`#1051`); Visual-First `local_quick_cut` rescue and `cover_frame` 429 circuit breaker (`#1052`); prevented retrying HTTP 413 as `rate_limited` with deep oversized-window halving (`#1055`); fixed cover title, explicit subtitle burn recovery, and `editorial_serif` CJK parity (`#1039`, `#1056`); offloaded blocking sync calls in async routes to eliminate `/health` watchdog stalls (`PYTHON-FASTAPI-5Z`, `#1058`).
- **99% Reliability Wave 5 (PR #1080–#1084)**: Salvaged `local_quick_cut` drafts on transient subtitle ANALYZE failures (`#1080`); recovered `yt-dlp` remux failures via MKV/single-stream and fixed macOS `Resources` ffmpeg path (`#1081`); added `ffmpeg` progress-heartbeat timeout extension and render-phase auto-resume (`#1082`); fell back SenseVoice `RuntimeError` to `whisper_local` and classified network model download errors (`#1083`); retried Windows self-pipe loopback startup with `SelectorEventLoopPolicy` fallback (`#1084`).
- **Community Contributions & Model Expansion (PR #1020, #1043, #1076, #1087, #1088)**: Added MiniMax M4 transcript and frame analysis support (`#1020`, thanks `@octo-patch`); kept wrapped lines of single-language SRT cues instead of dropping the second line (`#1043`, thanks `@agerescue`); clamped provider choice card descriptions to 2 lines with ellipsis and tooltip (`#1076`); skipped zero-length (`start == end`) ASR cues instead of failing the chunk (`#1087`, thanks `@myml`); accepted `.ts` / `.mts` / `.m2ts` MPEG-TS uploads on the project import route (`#1088`, thanks `@myml`).
- **Smart Range Picker, Live Home Progress & Calm UI Craft (PR #1045, #1061–#1063, #1069, #1070, #1074, #1077)**: Delivered zero-modal Smart Range Picker with 12-frame filmstrip thumbnails, chapters, `?t=`, aspect-ratio bubble, and UrlPreview range deduplication (`#1062`, `#1074`); inline live progress bar, stage & ETA on Home cards (`#1061`); Calm Premium skeletons, shared-axis motion, Dialog migration, and top-right `acToast` (`#1063`, `#1069`, `#1070`, `#1077`); Settings 1-click provider switching and OBS/light-mode cleanup (`#1045`).
- **AutoMotion v11 Labs, macOS Notarization & Slim Waves 21–31 (PR #1040, #1050, #1053, #1054, #1059, #1060, #1064, #1067, #1068, #1071, #1073, #1075, #1078, #1085, #1086)**: Integrated AutoMotion v11 behind fail-closed Labs (`#1040`); upgraded macOS notarization to `--no-wait` with resilient status polling (`#1054`); documented macOS Apple Developer ID notarization (`#1050`) and CogFoundry sponsor (`#1067`); modularized `chatgpt_siwc`, `llm_manager`, `sentry_setup`, `llm_emit`, `nle_export`, `llm_stream`, `legacy_migration`, `discourse_index`, `cover_brief`, `image_providers`, `cli`, `mcp_server`, `overlay_fill`, `render`, `cloner`, `stage4_compositor`, `stage1_profiler`, `pipeline`, `closure_verifier`, `game_highlights`, `import_queue`, and `intelligence`.

### 수정 및 개선

- **99% 성공률 Wave 4(PR #1051, #1052, #1055, #1056, #1058)**: 가져오기 `disk_full` HTTP 507, 클로너 오류 방지, ETA 오버플로 근본 수정 추가(`#1051`). 비전 우선 `local_quick_cut` 구제와 표지 429 차단기(`#1052`). HTTP 413을 속도 제한으로 오판하지 않고 창을 재귀로 반분할(`#1055`). 표지 제목, 명시적 자막 번인 복구, `editorial_serif` 중국어 글꼴 일관성 수정(`#1039`, `#1056`). 비동기 라우트의 동기 블로킹 호출을 떼어 내 `/health` 감시 타임아웃 근본 수정(`PYTHON-FASTAPI-5Z`, `#1058`).
- **99% 성공률 Wave 5(PR #1080–#1084)**: 자막 분석이 일시 실패할 때 `local_quick_cut` 초안 구제(`#1080`). `yt-dlp` 병합 실패 시 MKV/단일 스트림 복구로 전환하고 macOS `Resources` 아래 `ffmpeg` 경로 수정(`#1081`). `ffmpeg` 진행 하트비트 연장과 렌더 단계 자동 이어 하기 추가(`#1082`). SenseVoice `RuntimeError` 시 `whisper_local` 자동 대체, 모델 다운로드 네트워크 오류 분류 세분화(`#1083`). Windows 셀프 파이프 루프백 시작 재시도와 `SelectorEventLoopPolicy` 대비책(`#1084`).
- **커뮤니티 기여 수정과 모델 확장(PR #1020, #1043, #1076, #1087, #1088)**: MiniMax M4 텍스트·비전 모델 지원 추가(`#1020`, `@octo-patch` 감사). 단일 언어 줄바꿈 SRT가 이중 언어로 잘못 나뉘어 둘째 줄이 사라지던 문제 수정(`#1043`, `@agerescue` 감사). 서비스 제공자 선택 카드 설명 2줄 자르기와 Tooltip 지원(`#1076`). `start == end` 길이 0 ASR 자막을 건너뛰어 블록 전체 전사 실패 방지(`#1087`, `@myml` 감사). 프로젝트 가져오기 API에 `.ts` / `.mts` / `.m2ts` MPEG-TS 영상 업로드 지원(`#1088`, `@myml` 감사).
- **Smart Range Picker, 홈 실시간 진행, Calm UI 다듬기(PR #1045, #1061–#1063, #1069, #1070, #1074, #1077)**: 팝업 없는 Smart Range Picker 출시(URL `?t=`, 챕터, 12프레임 필름 썸네일 띠, 비율 말풍선, 미리보기 구간 중복 제거, `#1062`, `#1074`). 홈 카드 실시간 진행 막대/단계/ETA(`#1061`). 사이트 전체 스켈레톤 화면/공유 축 효과/`Dialog` 통일과 오른쪽 위 `acToast`(`#1063`, `#1069`, `#1070`, `#1077`). 설정 페이지 원클릭 서비스 제공자 전환과 폼 개선(`#1045`).
- **AutoMotion v11 Labs, macOS 공증 연결 끊김 대비, Slim Waves 21–31(PR #1040, #1050, #1053, #1054, #1059, #1060, #1064, #1067, #1068, #1071, #1073, #1075, #1078, #1085, #1086)**: 기본 꺼짐 Labs에 AutoMotion v11 메인 경로 연결(`#1040`). macOS 공증을 네트워크 흔들림에 강한 `--no-wait` 폴링으로 개선(`#1054`). macOS 공증 배포 안내(`#1050`)와 CogFoundry 후원 자리(`#1067`) 갱신. 핵심 백엔드와 Studio 모듈 분리 11차례 완료.

## [1.7.3] - 2026-12-10

### 要点

#### English
- **Official Apple Developer ID Signing & Notarization for macOS (`#1028`, `#1036`)**: signed the macOS arm64 desktop app, nested Mach-O binaries inside bundled `.whl` archives (with PEP 427 `RECORD` re-hashing), and DMG with an Apple Developer ID certificate, Hardened Runtime, `xcrun notarytool` notarization, stapled ticket, and `spctl -a -vvv` release verification so macOS users can open AutoClip Desktop without Gatekeeper warnings
- **Bilingual Subtitles, Unified `CaptionAppearance` & Clean-Source Export (`#1025`, `#1027`)**: added end-to-end bilingual subtitles (`D#855`), unified `CaptionAppearance` presets with batch sync, full-transcript copy, clean-source (subtitle-free) export (`#999`), and `editorial` vertical safe-zone alignment (`#1026`)
- **1-Key AI Capability Router & Calm Overview Card (`#1022`, `#1029`)**: configure one API key and automatically route analysis, vision, and transcription with runtime fallback and friendly built-in provider brand names on a calm AI overview card
- **99% Reliability Waves 1–3, `PYTHON-FASTAPI-BA` Fix & Modular Slim Waves 16–20 (`#1009`–`#1021`, `#1024`, `#1030`–`#1037`)**: added pre-submit disk guards, completed MP4 render reuse, low-RAM dual-load protection, dirty/truncated JSON salvage, `timeline_empty` rescue, `capabilities` 500 guard, analysis auto-bind, and `PYTHON-FASTAPI-BA` confirmed-preferences sanitization (`#1034`); expanded fail-closed Labs AutoMotion v10–v11.4 (20 Style Kits, Semantic B-Roll Director & pluggable `VideoGenProvider` kernel, `#1024`, `#1030`, `#1032`, `#1033`, `#1035`, `#1037`), added MetaSota sponsor (`#1031`), and modularized core backend/frontend engines (`#1009`, `#1012`, `#1013`, `#1016`, `#1017`)

#### 中文
- **macOS 공식 Apple Developer ID 정식 서명과 Apple 공증(`#1028`, `#1036`)**: macOS arm64 설치 파일, 내장 `.whl` 안의 중첩 Mach-O 바이너리(PEP 427에 따라 `RECORD` 해시 갱신), DMG에 처음으로 개인 Apple Developer ID 인증서 서명, Hardened Runtime, `xcrun notarytool` 공식 공증, `stapler` 티켓 부착, `spctl -a -vvv` 엄격 검사를 적용함. 더블클릭으로 열 때 Gatekeeper 미확인 팝업이 더는 뜨지 않음
- **이중 언어 자막 전 과정, 통합 자막 모양 프리셋, 깨끗한 원본 내보내기(`#1025`, `#1027`)**: 이중 언어 자막을 처음부터 끝까지 지원(`D#855`). 통합 `CaptionAppearance` 자막 스타일 프리셋과 일괄 동기화, 전체 원고 복사, 자막 없는 깨끗한 원본 내보내기(`#999`), `editorial` 세로 화면 안전 영역 정렬(`#1026`) 출시
- **키 하나로 모든 기능 스마트 라우팅과 깔끔한 AI 개요 카드(`#1022`, `#1029`)**: API Key 하나만 넣으면 분석/비전/전사 기능을 자동 배분하고 실행 중 대체 경로도 갖춤. 개요 카드는 연결된 서비스 제공자를 친숙한 브랜드 이름으로 또렷이 보여 줌
- **99% 성공률 3차 강화, `PYTHON-FASTAPI-BA` 수정, Slim Waves 16–20 모듈화(`#1009`–`#1021`, `#1024`, `#1030`–`#1037`)**: 제출 전 디스크 점검, 완성된 MP4 렌더 재사용, 메모리 부족 시 이중 로드 충돌 방지, 깨지거나 잘린 JSON 구제, `timeline_empty` 구제, `capabilities` 500 방어, 분석 모델 자동 연결, 확인 설정 필드 정리(`PYTHON-FASTAPI-BA`, `#1034`) 추가. 실험실(기본 꺼짐)을 AutoMotion v10–v11.4로 올림(Style Kits 20종, 의미 기반 B-Roll 연출, 교체 가능한 영상 생성 엔진, `#1024`, `#1030`, `#1032`, `#1033`, `#1035`, `#1037`). 미타 테크놀로지(秘塔科技) 후원 자리 추가(`#1031`). 백엔드/프런트엔드 핵심 모듈 분리 완료(`#1009`, `#1012`, `#1013`, `#1016`, `#1017`)

### Fixes & Improvements

- **macOS Developer ID Signing & Apple Notarization (PR #1028, #1036)**: Enabled Apple Developer ID codesigning, Hardened Runtime entitlements, nested Mach-O signing + PEP 427 `RECORD` re-hashing inside bundled `.whl` archives (`scripts/sign_macos_wheels.py`), `xcrun notarytool` notarization, `stapler` ticketing, and `spctl -a -vvv` verification.
- **Bilingual Subtitles, CaptionAppearance & Clean-Source Export (PR #1025, #1027)**: Delivered end-to-end bilingual subtitle generation/rendering (`D#855`), unified `CaptionAppearance` style presets with batch sync across clips, full-transcript copy, clean-source video export (`#999`), and `editorial` vertical safe-zone protection (`#1026`).
- **1-Key Capability Router & Calm Overview Card (PR #1022, #1029)**: Routed analysis, vision, and ASR automatically from a single verified API key with runtime fallback execution and friendly built-in provider brand names on the overview card.
- **99% Reliability Waves 1–3 & Pre-RC Feedback Fixes (PR #1011, #1014, #1019, #1021, #1034)**: Added pre-submit disk guards, model/vision fallback, SQLite/boot/Zernio hardening, `transcription_empty` diagnosis (`#1011`); added completed MP4 render reuse, low-RAM dual-load guard, dirty/truncated JSON salvage, and `timeline_empty` rescue (`#1014`); fixed `capabilities` 500 guard, telemetry blind spots, analysis auto-bind (`#1019`), pre-RC quick wins `B9/B3/#1005/D#1004` (`#1021`), and stripped extra `target_languages` / `ui_locale` fields from confirmed `Preferences` (`PYTHON-FASTAPI-BA`, `#1034`).
- **Labs AutoMotion v10–v11.4, VideoGenProvider Kernel & Sponsors (PR #1024, #1030, #1031, #1032, #1033, #1035, #1037)**: Added AutoMotion v10.1 4-layer plugin kernel & cinema blocks (`#1024`), pluggable `VideoGenProvider` (Metaso + Dreamina CLI, `#1030`), Semantic B-Roll Director (`#1032`), HTML/GSAP Style Kit engine & face auto-flip (`#1033`), high-info-gain mechanism beats & face-safe 9:16 split (`#1035`), and 20 distinct extract-taste Style Kits (`#1037`, all fail-closed behind Labs), plus MetaSota sponsor documentation (`#1031`).
- **Slim Waves 16–20 Modularization & Observability (PR #1009, #1012, #1013, #1016, #1017)**: Added `RunLogContext` filter, project-isolated `run_heartbeat`, and silent fallback logging (`#1009`); modularized `quick-output.css`, `useModelSettings`, `EditingStylePicker` (`#1012`), `store_parts/`, `framing_parts/` (`#1013`), `llm_providers_parts/`, `provider_validation_parts/` (`#1016`), and `speech_parts/` (`#1017`).

### 수정 및 개선

- **macOS Apple Developer ID 정식 서명과 공증(PR #1028, #1036)**: 개인 Developer ID 정식 서명, Hardened Runtime, `scripts/sign_macos_wheels.py`(`.whl` 안 Mach-O에 서명하고 PEP 427에 따라 `RECORD` 재계산), `xcrun notarytool` Apple 공증, `stapler` 티켓 부착, `spctl -a -vvv` 엄격 검사 적용.
- **이중 언어 자막, 통합 자막 모양 프리셋, 깨끗한 원본 내보내기(PR #1025, #1027)**: 이중 언어 자막 생성과 렌더링을 처음부터 끝까지 연결(`D#855`). 통합 `CaptionAppearance` 스타일 프리셋, 여러 클립 일괄 동기화, 전문 복사, 자막 없는 깨끗한 원본 내보내기(`#999`), `editorial` 세로 화면 안전 영역 보정(`#1026`) 추가.
- **키 하나 기능 라우팅과 깔끔한 개요 카드(PR #1022, #1029)**: 키 하나로 분석/비전/전사 자동 라우팅과 실행 중 대체 경로 지원. 연결됨 개요 카드의 내장 서비스 제공자 식별자를 친숙한 브랜드 이름으로 매핑.
- **99% 성공률 3차 강화와 `PYTHON-FASTAPI-BA` 수정(PR #1011, #1014, #1019, #1021, #1034)**: 제출 전 디스크 사전 점검, 모델/비전 대체 경로, SQLite/시작/Zernio 강화, `transcription_empty` 진단 보완(`#1011`). 완성된 MP4 렌더 재사용, 메모리 부족 시 이중 로드 충돌 방지, 깨지거나 잘린 JSON 구제, `timeline_empty` 구제 추가(`#1014`). `capabilities` 500 방어, 텔레메트리 사각지대, 분석 모델 자동 연결(`#1019`), `B9/B3/#1005/D#1004` 피드백 항목(`#1021`), 확인 설정의 `target_languages` / `ui_locale` 정리(`PYTHON-FASTAPI-BA`, `#1034`) 수정.
- **Labs AutoMotion v10–v11.4, 영상 생성 엔진, 후원 갱신(PR #1024, #1030, #1031, #1032, #1033, #1035, #1037)**: 기본 꺼짐 Labs에 AutoMotion v10.1 4계층 플러그인 엔진(`#1024`), 교체 가능한 `VideoGenProvider`(Metaso + Dreamina CLI, `#1030`), 의미 기반 B-Roll 연출(`#1032`), HTML/GSAP 스타일 킷과 얼굴 자동 반전(`#1033`), 정보량 높은 메커니즘 카드와 얼굴 안전 9:16 분할 화면(`#1035`), 서로 다른 Style Kit 20종(`#1037`) 적용. 미타 테크놀로지(秘塔科技, MiniMax H3) 후원 안내 추가(`#1031`).
- **Slim Waves 16–20 모듈 분리와 관찰 가능성(PR #1009, #1012, #1013, #1016, #1017)**: `RunLogContext` 로그 컨텍스트, 프로젝트별로 분리된 `run_heartbeat`, 조용한 기능 축소 로그 추가(`#1009`). `quick-output.css`, `useModelSettings`, `EditingStylePicker`(`#1012`), `store_parts/`, `framing_parts/`(`#1013`), `llm_providers_parts/`, `provider_validation_parts/`(`#1016`), `speech_parts/`(`#1017`) 분리.

## [1.7.2] - 2026-12-09

### 要点

#### English
- **Unified Dynamic ASR & Smooth Transcription UX (`#995`, `#1002`)**: added a signed dynamic ASR model catalog with `large-v3-turbo` rollout, on-demand calm ASR setup card, visual-first skip-ASR workflow, and streamlined 2-group dynamic ASR Settings
- **21-Language Multilingual Production Architecture (`#1000`)**: decoupled target output language from platform presets with a unified 21-language registry, root-fixing cross-language subtitle/packaging drift (`#975`)
- **Editorial Clip Engine v2 & UX Polish (`#978`, `#984`, `#989`, `#991`, `#1003`)**: upgraded clip selection to discourse-indexed, quote-aligned discovery with thesis-grounded closure (`#978`) and portable-Python optional `numpy`/`PIL` guards (`#1003`); added the Settings Labs module across all 20 locales with a silent fail-safe AutoMotion backend (`#984`), a flag-gated 1-click single-box home launcher (`studio_one_click_launcher_v1`, `#991`), and smoother onboarding, import readiness, key setup, and StudioEditor layouts (`#989`)
- **Pipeline Hardening, Telemetry Clarity & Slim Waves 8–15 (`#981`–`#983`, `#985`, `#987`, `#988`, `#990`, `#996`–`#998`, `#1001`)**: hardened single-kernel import handoff against duplicate reentry (`#982`), streamed Upload-Post multipart uploads with independent write timeouts (`#981`), separated watchdog timeouts from clean `exit:0` with wake-grace telemetry and lower Sentry noise (`#983`), retired the legacy 6-step orchestrator, and modularized backend/frontend/Tauri core modules with 4-way CI sharding and feature-flag parity (`#985`–`#1001`)

#### 中文
- **통합 동적 음성 전사 목록과 매끄러운 전사 경험(`#995`, `#1002`)**: 서명된 동적 ASR 모델 목록과 `large-v3-turbo` 단계적 배포 지원 추가. 필요할 때만 뜨는 조용한 안내 카드, 영상만 보고 전사를 건너뛰는 모드, 더 명확한 2그룹 동적 음성 설정 제공
- **21개 언어 다국어 제작 구조(`#1000`)**: 출력 언어와 배포 플랫폼을 완전히 분리하고 21개 언어 통합 등록표를 적용함. 언어 간 자막·포장 어긋남을 근본부터 수정(`#975`)
- **편집 수준 클립 선택 엔진 v2와 홈/실험실 경험 개선(`#978`, `#984`, `#989`, `#991`, `#1003`)**: 클립 선택을 담화 색인, 원문 고정, 논점 마무리 방식으로 개선(`#978`). 데스크톱 휴대용 Python에 `numpy`/`PIL`이 없을 때 선택 의존성 축소 동작 강화(`#1003`). 20개 언어 전체에 설정 실험실(Labs)과 조용히 오류를 견디는 AutoMotion 백엔드 추가(`#984`). 홈 단일 입력창 원클릭 시작을 단계적으로 연결(`studio_one_click_launcher_v1`, `#991`). 신규 사용자 안내, 가져오기 준비 상태, 키 설정, 편집기 레이아웃 다듬기(`#989`)
- **메인 경로 강화, 텔레메트리 정제, Slim Waves 8–15 모듈 경량화(`#981`–`#983`, `#985`, `#987`, `#988`, `#990`, `#996`–`#998`, `#1001`)**: 단일 코어 가져오기 인계에서 중복 재진입 방지(`#982`). Upload-Post를 스트리밍 업로드와 별도 쓰기 타임아웃으로 변경(`#981`). 텔레메트리가 감시 타임아웃과 정상 `exit:0`을 정확히 구분하고, 절전 해제 유예 시간과 Sentry 노이즈 감소 추가(`#983`). 예전 6단계 오케스트레이터를 완전히 은퇴시키고 백엔드/프런트엔드/Tauri 핵심 모듈 분리, CI 4분할, 기능 플래그 일관성 검사 완료(`#985`–`#1001`)

### Fixes & Improvements

- **ASR Unified Catalog & Smooth UX (PR #995, #1002)**: Introduced a signed dynamic ASR catalog supporting `large-v3-turbo` rollout with offline fallback, an on-demand calm ASR card during import, visual-first skip-ASR flow, and 2-group dynamic ASR Settings.
- **21-Language Multilingual Production Architecture (PR #1000)**: Built a canonical 21-language registry decoupling language from platform presets across transcription, analysis, captions, and packaging, root-fixing `#975`.
- **Editorial Clip Engine v2 & Portable Runtime Guards (PR #978, #1003)**: Added discourse indexing, quote-aligned clip discovery, and thesis-grounded closure to improve hook coherence and complete thought boundaries (`#978`); guarded optional `numpy`/`PIL` imports across `editorial_v2` and `automotion` for minimal portable desktop Python runtimes (`#1003`).
- **Labs, AutoMotion, 1-Click Launcher & UX Polish (PR #984, #989, #991)**: Added Settings Labs across 20 locales with a fail-safe AutoMotion backend (`#984`), flag-gated 1-click single-box home launcher (`#991`), and refined onboarding, import readiness, API key setup, and `StudioEditor` layout (`#989`).
- **Import Handoff, Streaming Publish & Telemetry Accuracy (PR #981, #982, #983)**: Prevented duplicate single-kernel import reentry (`#982`), switched Upload-Post multipart uploads to streaming with an independent write timeout (`#981`), and distinguished watchdog timeouts from clean `exit:0` with wake-grace handling and Sentry noise reduction (`#983`).
- **Slim Waves 8–15 Modularization & CI Parity (PR #985, #987, #988, #990, #996, #997, #998, #1001)**: Retired the legacy 6-step orchestrator, dead settings/sync routes, offline scripts, and unused CSS; split `src-tauri/backend_manager`, `settings.py`, `jobs.py`, `studio.py`, `stage4_composer`, `PlatformConnectors`, `StudioEditor`, and `PublishClipPage` into focused modules; sharded CI backend tests 4-way and enforced feature-flag parity.

### 수정 및 개선

- **통합 동적 ASR 목록과 매끄러운 전사 UX(PR #995, #1002)**: 오프라인 대체 경로가 있는 서명된 동적 ASR 모델 목록과 `large-v3-turbo` 단계적 배포 기능 추가. 필요할 때만 뜨는 조용한 안내 카드, 영상만 보고 전사를 건너뛰는 흐름, 2그룹 동적 음성 설정 출시.
- **21개 언어 다국어 제작 구조(PR #1000)**: 21개 언어 통합 등록표를 만들고 플랫폼 프리셋과 대상 언어를 분리. 전사, 클립 선택, 자막, 포장 전 과정을 연결해 `#975`를 근본 해결.
- **편집 수준 클립 선택 엔진 v2와 휴대용 런타임 선택 의존성 강화(PR #978, #1003)**: 담화 색인, 명대사/원문 정렬 발견, 논점 마무리 방식을 도입해 짧은 영상 도입부 흡인력과 이야기 완결성을 크게 높임(`#978`). 데스크톱 휴대용 Python에 `numpy`/`PIL`이 없는 환경에서 `editorial_v2`와 `automotion`의 선택적 import와 안전한 기능 축소 강화(`#1003`).
- **설정 실험실, 1-Click 홈 시작기, 상호작용 다듬기(PR #984, #989, #991)**: 20개 언어 전체에 Labs 실험 모듈과 조용히 오류를 견디는 AutoMotion 백엔드 추가(`#984`). 기능 플래그 아래 홈 단일 입력창 원클릭 시작 연결(`#991`). 신규 사용자 안내, 가져오기 준비 안내, 키 입력, 편집기 레이아웃 개선(`#989`).
- **가져오기 인계, 스트리밍 배포, 텔레메트리 정제(PR #981, #982, #983)**: 단일 코어 가져오기 인계에서 중복 재진입 방지 강화(`#982`). Upload-Post 멀티파트 업로드를 스트리밍 전송으로 바꾸고 별도 쓰기 타임아웃 설정(`#981`). 감시 타임아웃과 정상 `exit:0`을 구분하고, 절전 해제 유예 시간을 보완하고, Sentry 노이즈 이벤트 정리(`#983`).
- **Slim Waves 8–15 구조 경량화와 CI 분할(PR #985, #987, #988, #990, #996, #997, #998, #1001)**: 예전 6단계 오케스트레이터, 폐기된 라우트, 오프라인 스크립트, 쓰지 않는 스타일 제거. `src-tauri/backend_manager`, `settings.py`, `jobs.py`, `studio.py`, `stage4_composer`, `PlatformConnectors`, `StudioEditor`, `PublishClipPage`를 모듈로 분리. 백엔드 CI를 4개 병렬 분할로 나누고 기능 플래그 일관성 검사를 강제함.

## [1.7.1] - 2026-12-09

### 要点

#### English
- **Studio Editor Playback & Full-Transcript Editing (`#945`/`#974`)**: added source vs. rendered clip preview toggle (aligned with download output), fast-seek lossless preview for long recordings, segmented & full-transcript one-click copy/paste, dual-timestamp subtitle jump, trailing-punctuation toggle, resizable split pane, and per-clip template retention across all 20 locales
- **Single-Track Studio Architecture & Durable Multi-Task Queue (`#916`, `#961–#971`)**: unified desktop and single-container Docker onto an SQLite-backed durable batch import queue (retiring Celery/Redis/Flower), retired legacy dual-track manual clip/collection UI routes with idempotent zero-copy migration of legacy projects into Studio Drafts, removed 136 dead files (`-36,346` lines), and cut frontend initial bundle size by `-76%` with lazy-loaded 20 locales (including new Persian/Farsi support `#872`)
- **Windows HTML Templates, Burned-In Subtitles, NLE Export & Multilingual Packaging (`#952`, `#955`, `#958`, `#967`, `#968`)**: fixed Windows Playwright `ProactorEventLoop` subtitle/template rendering (`#959`/`#960`), VFR audio-video subtitle sync (`#946`), 20-locale packaging (`#948`), Simplified/Traditional Chinese subtitle script matching (`#952`), silence-valley clip boundaries with causal cold-open absorption (`#958`), fractional-rate (`23.976/29.97/59.94 fps`) CMX 3600 EDL alignment (`#967`), and duplicate burned-in source caption prevention in NLE exports (`#968`)
- **Failover, Desktop Lifecycle & Publish Hardening (`#953`, `#954`, `#956`, `#957`, `#973`, `#976`)**: repaired `v1.7.0` cross-provider failover, provider-model mismatch guards, vision budget handling, and SenseVoice diagnostics (`#954`); hardened Tauri macOS process-group shutdown, Windows upgrade cleanup, IPC security pinning, 20-locale tray menus (`#956`), isolated subprocess `cv2` probing (preventing macOS first-import GIL stalls), and a `>=60s` health-watchdog tolerance (`#976`); added per-project store locks, queue cancellation deadlock fixes (`#953`), cross-filesystem `EXDEV`-safe publish-kit ZIP staging, and null-safe publish connector overview handling (`#973`)

#### 中文
- **새 Studio 편집기 재생과 전체 자막 편집 경험(`#945`/`#974`)**: 원본 순차 재생과 완성본 미리보기를 원클릭 전환(미리보기와 다운로드는 반드시 같은 소스), 긴 화면 녹화 무손실 빨리 감기 미리보기, 자막 구간·전문 원클릭 복사/전체 붙여넣기, 자막 클릭 시 두 시간축 이동, 문장 끝 문장부호 켜기/끄기, 끌어서 옮기는 구분선, 클립마다 선택한 템플릿 유지 지원. 20개 언어 모두 갖춤
- **단일 경로 Studio 구조 대통합과 영구 저장 다중 작업 대기열(`#916`, `#961–#971`)**: 데스크톱과 Docker를 단일 컨테이너 SQLite 영구 일괄 대기열로 통합(Celery/Redis/Flower 5컨테이너 구성 완전 은퇴). 예전 이중 경로 수동 자르기/모음 입구를 은퇴시키고, 복사 없는 멱등 브리지로 기존 프로젝트를 Studio 초안으로 매끄럽게 연결. 죽은 파일 136개 삭제(순감 36,346줄), 프런트엔드 첫 화면 bundle 76% 감소, 20개 언어 필요 시 지연 로딩 지원(페르시아어 Farsi 전 과정 지원 추가 `#872`)
- **Windows HTML 템플릿 자막 번인, NLE 내보내기, 다국어 자막 정밀 매칭(`#952`, `#955`, `#958`, `#967`, `#968`)**: Windows Playwright `ProactorEventLoop`에서 템플릿과 자막 번인이 사라지던 문제 근본 수정(`#959`/`#960`), VFR 음성·화면·자막 동기화(`#946`), 20개 언어 스마트 포장(`#948`), 중국어 자막 간체/번체 문자 정밀 매칭(`#952`). 클립 앞뒤 무음 구간 맞춤과 인과 관계 첫 문장 맞추기 개선(`#958`). 정수가 아닌 프레임 레이트(`23.976/29.97/59.94 fps`)에서 NLE EDL 컷 위치 어긋남(`#967`)과 원본에 이미 번인된 자막이 중복 추가되던 문제(`#968`) 수정
- **서비스 제공자 간 장애 대응, 데스크톱 생명 주기, 배포 경로 강화(`#953`, `#954`, `#956`, `#957`, `#973`, `#976`)**: `v1.7.0` 서비스 제공자 간 Failover, 서비스 제공자-모델 불일치 방어, 비전 예산, SenseVoice 진단 수정(`#954`). Tauri macOS 프로세스 그룹 고아 없는 종료, Windows 덮어쓰기 업그레이드 정리, IPC 보안 잠금, 20개 언어 트레이 강화(`#956`). `cv2` 생존 확인을 별도 하위 프로세스로 바꿔 macOS 첫 가져오기 GIL 막힘을 근본 수정하고 상태 감시 허용 시간을 `>=60s`로 늘림(`#976`). 백엔드 프로젝트 세밀한 잠금과 대기열 취소 교착 방지 보완(`#953`), Docker 볼륨 간 ZIP 묶기 `EXDEV` 방지, 프런트엔드 배포 커넥터 null 참조 대비(`#973`)

### Fixes & Improvements

- **Studio Editor Playback & Transcript Upgrades (PR #945, #974)**: Added source-vs-rendered preview toggle with rendered timeline and cut-point subtitle jumping (preview and download share the exact rendered version, retries supported after interrupted compatible-preview preparation, auto-prepare uses fast remux only); added segmented and full-transcript editing, whole-transcript copy/paste, dual-timestamp jumps, trailing-punctuation toggle, hardened legacy cue matching & out-of-scene cue seeding, resizable split pane, auto-distributed template cards, per-clip template retention, and full-frame preservation on auto-framing fallback.
- **NLE Export & Chinese Subtitle Script Matching (PR #952, #967, #968)**: Aligned non-drop-frame CMX 3600 EDL source and timeline cut points for fractional-rate footage (`23.976`, `29.97`, `59.94 fps`, #967); stopped adding duplicate source subtitles to NLE exports when captions are already burned into the picture while preserving explicitly edited/translated cues (#968); matched equivalent Chinese script and region tags on Studio link imports and skipped mismatched-script auto-captions when the video specifies Simplified or Traditional Chinese (#952).
- **Single-Track Studio Convergence, Legacy Migration & Durable Queue (PR #916, #961, #962, #965, #966, #969, #970, #971)**: Added an idempotent zero-copy bridge migrating legacy projects/clips into Studio drafts and jobs (#969); retired legacy manual clip/collection workbench UI and exclusive routes (#970); unified desktop and single-container Docker onto an SQLite-backed durable multi-task batch import queue without Celery/Redis/Flower (#916, #971); removed 136 unreachable files (`-36,346` net lines), consolidated templates onto shared `ACSvgKit` (`-55%`), unified multi-gen `title_art`, and hardened template archive packing (#961, #962, #965, #966).
- **Windows Playwright Templates, Multilingual Packaging, Subtitles & Clip Boundaries (PR #864/#872, #932, #937, #946, #948, #955, #958)**: Fixed Windows Playwright `ProactorEventLoop` HTML template and burned-in subtitle rendering (#959/#960), VFR subtitle sync (#946), 20-locale packaging (#948), Traditional Chinese handling (#937), `UserVars` / `camera_path` guards (#955), and zero-length Shorts scenes (#932); added Persian/Farsi (`fa`) support across ASR, packaging, captions, and UI (#872); improved clip boundary trimming for leading tail bleed, cold-open causal anchor absorption, and trailing stub removal (#958).
- **Failover, Backend Concurrency, Tauri Lifecycle, Frontend Perf & Publish Hardening (PR #884, #886, #940, #953, #954, #956, #957, #973, #976)**: Repaired cross-provider failover, Gemini/DashScope endpoint and provider-model mismatch guards, vision budget accounting, and SenseVoice diagnostics (#954); added per-project store locks, queue cancellation deadlock fixes, event-loop unblocking, and subprocess hardening (#953); hardened Tauri macOS process-group sidecar shutdown, startup timeout, IPC pinning, CSP, 20-locale tray menus, Windows upgrade cleanup (#956), isolated subprocess `cv2` readiness probing with install-owner guard, and `>=60s` runtime health-watchdog tolerance (#976); lazy-loaded 20 locales & routes (`-76%` initial bundle) and fixed desktop pollers, editor lag, telemetry fields, cached project list refresh, batch instructions, branded outro discoverability, and quit guards (#884, #886, #940, #957); staged publish-kit ZIPs in the target directory for cross-filesystem `EXDEV` safety and guarded partial publish connector overview payloads (`AUTOCLIP-FRONTEND-W`, #973).

### 수정 및 개선

- **Studio 편집기 재생과 자막 편집 개선(PR #945, #974)**: 원본 순차 재생과 완성본 미리보기 전환 지원(완성본 타임라인과 내보내기 컷 기준 자막 이동 포함, 미리보기와 다운로드는 같은 완성본 사용, 호환 미리보기가 끊기면 재시도 가능, 자동 준비는 빠른 패키징만 하고 전체 트랜스코딩은 사용자가 직접 시작). 자막 구간·전문 편집, 전체 복사·붙여넣기, 두 시간축 이동, 문장 끝 문장부호 제거 스위치 지원. 예전 자막 매칭, 장면 밖 자막 보충, 입력창 초기화 강화. 편집 패널 너비를 손 따라 끌어서 조정, 템플릿 카드 자동 배치. 해당되는 모든 자동 클립이 선택한 스타일을 따르고, 자동 구도 잡기가 대체 경로로 갈 때 전체 화면 유지.
- **NLE 내보내기 수정과 중국어 자막 간체/번체 정밀 매칭(PR #952, #967, #968)**: `23.976`, `29.97`, `59.94 fps` 소스를 non-drop-frame CMX 3600 EDL로 내보낼 때 원본과 타임라인 컷 위치가 어긋나던 문제 수정(#967). 소스에 이미 번인된 자막이 있으면 NLE 내보내기에서 원래 자막을 다시 넣지 않고, 직접 편집하거나 번역한 자막은 유지(#968). Studio 링크 가져오기에서 중국어 자막을 고르면 같은 자형의 문자 체계와 지역 태그를 정확히 매칭하고, 영상에 간체/번체가 명시되어 있으면 다른 자형의 자동 자막은 건너뜀(#952).
- **단일 경로 Studio 대통합, 기존 프로젝트 이전, 영구 저장 대기열(PR #916, #961, #962, #965, #966, #969, #970, #971)**: 기존 프로젝트와 과거 클립을 복사 없이 멱등하게 Studio 초안과 작업으로 연결하는 이전 브리지 추가(#969). 예전 수동 자르기/모음 이중 경로 작업대 UI와 전용 라우트 은퇴(#970). Celery/Redis/Flower 5컨테이너 구성을 은퇴시키고 데스크톱과 단일 컨테이너 Docker를 SQLite 영구 다중 작업 일괄 가져오기 대기열로 통합, 재시작 후 이어 하기와 관리되는 소스 사본 지원(#916, #971). 죽은 파일 136개 삭제(순감 36,346줄), 공용 `ACSvgKit` 템플릿 엔진 분리(55% 경량화), 여러 세대 `title_art` 통일, 템플릿 팩 패키징 검사 강화(#961, #962, #965, #966).
- **Windows Playwright 템플릿 자막 번인, 다국어 포장, 클립 경계 개선(PR #864/#872, #932, #937, #946, #948, #955, #958)**: Windows Playwright `ProactorEventLoop` 때문에 HTML 템플릿과 자막 번인이 사라지던 문제(#959/#960), VFR 음성·화면·자막 동기화(#946), 20개 언어 스마트 포장(#948), 번체 중국어 출력(#937), `UserVars`/`camera_path` 방어(#955), Shorts 길이 0 구간(#932) 수정. 페르시아어(Farsi) 전사, 포장, 자막, 화면 지원을 전 과정에 추가(#872). 클립 경계 자르기를 개선해 앞뒤 무음 구간을 줄이고, 인과 관계 첫 문장에 맞추고, 끝 잔여물을 제거(#958).
- **서비스 제공자 간 장애 대응, 동시성 잠금, Tauri 종료 정리, 프런트엔드 첫 화면 속도 향상, 배포 오류 대비(PR #884, #886, #940, #953, #954, #956, #957, #973, #976)**: `v1.7.0` 서비스 제공자 간 Failover, 서비스 제공자-모델 불일치 방어, 비전 예산, SenseVoice 진단 수정(#954). 백엔드 프로젝트 세밀한 저장소 잠금, 대기열 취소 교착 방지, 이벤트 루프 막힘 방지, 하위 프로세스 강화 추가(#953). Tauri macOS 프로세스 그룹 고아 없는 종료, 시작 타임아웃, IPC 보안 잠금, CSP, 20개 언어 트레이, Windows 덮어쓰기 업그레이드 정리 강화(#956). `cv2` 생존 확인을 별도 하위 프로세스로 바꾸고(설치 소유 충돌 보호 포함) 실행 중 상태 감시 허용 시간을 `>=60s`로 늘림(#976). 20개 언어와 라우트 지연 로딩으로 첫 화면 bundle 76% 축소. 데스크톱 폴링 누수, 편집기 버벅임, 홈 새로고침 깜빡임, 일괄 명령/브랜드 엔딩 입구, 종료 저장 방어 수정(#884, #886, #940, #957). Docker 볼륨 간 배포 패키지 ZIP 묶기에서 생기던 `EXDEV`와 프런트엔드 배포 커넥터 일부 데이터 null 참조 수정(`AUTOCLIP-FRONTEND-W`, #973).

## [1.7.0] - 2026-12-07

### 要点

#### English
- **End-to-End Failover & Self-Healing Pipeline (`v1.7.0` Reliability Release)**: added bounded same-provider multi-candidate failover, cross-provider auto-escape across verified backup connections (with 401/402/429 pause-and-resume checkpoints), and durable post-analysis checkpoints with local LLM budget rescue so long jobs survive upstream spikes and restarts
- **2-Second Save-Time JSON & Vision Probe + Live Model Discovery**: settings now verify real structured JSON and vision readiness in 2 seconds with automatic self-healing fallback across live `/models` generations (plus fast Gemini probing), highlight proven **Recommended · Proven** presets with clear sponsor disclosures across all 20 locales, and gently warn on tiny/unstable models
- **"Never Come Home Empty-Handed" Fallback Chain & Dual-Track ASR**: automatic platform auto-caption recovery, bidirectional cloud↔local ASR fallback, visual↔subtitle multimodal degradation, and a deterministic local quick-cut fallback slicer (clearly badged so creators can edit and export immediately)
- **Desktop Environment, Download, Editor & Per-Clip Render Resilience**: added macOS/Windows wake locks, non-ASCII/long-path safe staging, `<2 GB` disk prechecks, a 5-tier YouTube client ladder with daily rate-limited `yt-dlp` hot updates & rollback, cached hardware-encoder probing, per-clip plain-safe retry with partial delivery, HTML template preservation in the clip editor, and Japanese Kana / extended-Latin cover font fixes

#### 中文
- **전 구간 자동 장애 허용과 중단 지점 자가 복구(`v1.7.0` 성공률 총력판)**: 같은 서비스 제공자 안 여러 후보 모델 자동 장애 전환, 검증된 예비 제공자로 넘어가는 2단계 자동 탈출(401/402/429 중단 지점 일시 정지 후 이어 하기 포함), 분석 후 중단 지점 영구 저장과 로컬 장편 예산 최후 구제를 추가해 상위 서비스 불안정과 프로세스 재시작으로 인한 중단 실패를 크게 줄였습니다
- **설정 저장 시 2초 실측 확인 + 최신 모델 자동 앞 배치**: 설정을 저장할 때 2초 동안 실제 구조화 JSON과 비전 기능을 실측하고, 실시간 `/models` 시맨틱 버전에 따라 최신 세대 모델을 자동으로 앞에 두며 404/429/503 자가 복구 전환과 Gemini 고속 확인을 지원합니다. 20개 언어 전체에서 추천 · 실측 안정 출력(推荐 · 实测稳出) 인증 프리셋과 명확한 후원 표시를 강조하고, 약한 모델에는 부드러운 경고를 보여 줍니다
- **'절대 빈손으로 돌아가지 않는' 최종 보장 체인과 이중 전사 상호 백업**: 사람이 만든 자막이 없으면 플랫폼 자동 자막을 재사용하고 정리하며, 클라우드↔로컬 ASR 상호 백업과 비전↔자막 멀티모달 강등을 연결했습니다. 대형 모델이 계속 이상한 출력을 내면 로컬 오디오 에너지/의미 기반 보장 클립을 자동으로 사용합니다(빠른 보장 클립 · 편집해서 내보내기 가능(快速保底成片 · 可编辑导出)으로 명시)
- **데스크톱 환경 자가 복구, 다운로드 5단계 사다리, 편집기 템플릿 유지와 클립별 보장 렌더링**: macOS/Windows 절전 방지 잠금, 비 ASCII/초장문 경로 안전 임시 저장, `<2 GB` 디스크 사전 점검, YouTube 5단계 클라이언트 사다리와 하루 횟수 제한 `yt-dlp` 핫 업데이트 롤백, 하드웨어 인코더 지문 캐시, 클립 하나 실패 시 깨끗한 재시도 강등과 부분 전달, 편집기에서 HTML 템플릿 스타일 유지, 일본어 가나 전용/확장 라틴 표지 글꼴 수정을 추가했습니다

### Fixes & Improvements

- **Multi-Layer Provider Failover, Local Context & Gateway Hardening (PR #877, #878, #893, #905, #931, #933, #938)**: Added bounded same-provider preset candidate failover on transient 400/429/5xx/timeout/invalid responses, cross-provider 2-hop escape across already-verified backup connections, 401/402/429 pause-and-resume checkpoints preserving SRT & Step 1–4 progress, multi-layer retry-stack caps, local Ollama/LM Studio `num_ctx` & thinking detection, Gemini 3.x/4.x vision low-thinking with 400 retry, `reasoning_content` JSON recovery, stop-retrying classification for Chinese insufficient-balance / Gemini geo-block / local OOM across 20 locales, Shengsuanyun (`ssy`) router `architecture`/`support_apis` recognition with video-model blocking, and gateway compatibility fixes for PoYo, APIMart (`qwen3.8-flash` default + all-locale sponsor disclosure), CometAPI (`gemini-2.5-flash` vision default), and Infistar.
- **2-Second Save-Time Probe, Live Model Ranking & Certified Setup UI (PR #880, #885, #896, #920, #921, #927, #928)**: Upgraded quick validation to verify real structured JSON (`json_incompatible`) and vision readiness with one-click model autofix; dynamically promoted latest live `/models` generations ahead of static defaults with 404/429/503 auto-heal and fast Gemini `thinkingLevel="LOW"` probing; streamlined provider grid cards, added **Recommended · Proven** highlights and 20-locale group labels, dual-metric Certified Setup SQL, and nightly provider E2E probing.
- **Ultimate Fallback Chain, Auto-Captions, Checkpoints & Dual-Track ASR (PR #881, #882, #901, #902, #905)**: Added same-language platform auto-caption recovery and deduplication; wired visual→subtitle fallback, minimal-prompt retry, and the deterministic `local_fallback_slicer` with explicit UI badge and `fallback_origin` telemetry split; added fingerprint-verified `production_checkpoint.json`, wider local LLM budgets (60m/180m/40m) with `JobDurationExceeded` rescue, cloud↔local ASR mutual fallback, subtitle→visual fallback, jittered `file_lock` backoff, and stdlib socketpair noise filtering.
- **Desktop Environment, Download, Editor, Render & 3-Round Sentry Hardening (PR #871, #874, #875, #879, #888, #889, #890, #892, #894, #895, #897, #907, #910, #917, #927, #928, #929)**: Preserved HTML template styles during clip-editor exports (#869) and added per-frame `framing_track.json` sidecar export; fixed Windows SIWC OAuth vision 401, SQLite transient retries, Windows `framing.py` `FileExistsError`, UTF-8 subprocess decoding on GBK Windows, Japanese Kana & extended-Latin cover font selection, `cancelled` / `DownloadError` telemetry attribution, `cloner.py` `ContextVar` concurrency, and Zernio/Bilibili error handling; added Level-4 `libx264` fallback, cached hardware-encoder probe, per-clip plain-safe retry with partial delivery, desktop wake locks, ASCII staging, 5-tier YouTube `yt-dlp` ladder + atomic hot-update rollback, and the 30-scenario Hell Matrix gate (`scripts/verify_success_rate_matrix.py`).

### 수정 및 개선

- **다층 서비스 제공자 장애 전환, 로컬 컨텍스트, 중계 게이트웨이 호환 강화(PR #877, #878, #893, #905, #931, #933, #938)**: 프리셋 모델에 인증/잔액 부족이 아닌 오류일 때 같은 제공자 안 여러 후보 전환, 검증된 예비 제공자로 2단계 탈출, 401/402/429에서 SRT/Step1–4 중단 지점을 유지한 이어 하기, 다층 재시도 스택 상한을 보완했습니다. 로컬 Ollama/LM Studio 컨텍스트 감지와 사고 제어, Gemini 3.x/4.x 비전 저사고 모드와 400 재시도, `reasoning_content` 구조화 JSON 구제, 중국어 잔액 부족/지역 차단/로컬 OOM 손실 차단 분류(20개 언어 문구), 성산윈(胜算云)(`ssy`) 라우팅의 `architecture`/`support_apis` 인식과 비디오 모델 차단을 추가했습니다. PoYo, APIMart(기본 `qwen3.8-flash`와 전 언어 후원 표시), CometAPI(비전 기본 `gemini-2.5-flash`), Infistar 프로토콜 호환 문제를 수정했습니다.
- **2초 저장 시 확인, 최신 모델 동적 정렬, 인증 설정 UI(PR #880, #885, #896, #920, #921, #927, #928)**: 저장 시 빠른 확인을 실제 JSON(`json_incompatible`)과 비전 실측으로 올리고 추천 모델로 한 번에 전환할 수 있게 했습니다. 실시간 `/models` 시맨틱 버전 번호에 따라 최신 범용 모델을 자동으로 앞에 두고 404/429/503 자동 자가 복구 확인과 Gemini `thinkingLevel="LOW"` 가속을 지원합니다. 서비스 제공자 목록 카드를 간결하게 하고, 20개 언어 전체에 추천 · 실측 안정 출력(推荐 · 实测稳出) 강조, 약한 모델 안내, 모델 그룹 번역을 넣었으며, 인증 설정 계층 SQL과 매일 밤 자동 확인을 함께 적용했습니다.
- **최종 보장 클립, 자동 자막, 영구 중단 지점, 이중 ASR(PR #881, #882, #901, #902, #905)**: 플랫폼 자동 자막 최후 정리, 비전→자막 전용과 최소 Prompt 재시도, 결정적 로컬 보장 클립 생성기, 카드 표시와 `fallback_origin` 별도 추적 분리를 보완했습니다. 원본 파일 지문 검증이 들어간 `production_checkpoint.json` 영구 중단 지점, 로컬 모델 60m/180m/40m 예산과 시간 초과 구제, 클라우드↔로컬 ASR 상호 백업, 자막→비전 최후 수단, `file_lock` 지터 백오프와 socketpair 잡음 필터를 추가했습니다.
- **데스크톱 환경 자가 복구, 편집기 템플릿, 렌더링 강화와 세 차례 Sentry 집중 정리(PR #871, #874, #875, #879, #888, #889, #890, #892, #894, #895, #897, #907, #910, #917, #927, #928, #929)**: 편집기에서 자동 초안을 편집할 때 HTML 템플릿 스타일을 유지하고 적용하며(#869), 프레임별 `framing_track.json` 내보내기를 추가했습니다. Windows SIWC OAuth 비전 401, Windows SQLite 일시 오류 재시도, `framing.py` `FileExistsError`, 중국어 Windows GBK 하위 프로세스 UTF-8 디코딩, 일본어 가나 전용과 확장 라틴 표지 글꼴 대체, `cancelled`/`DownloadError` 성공률 원인 분류 바로잡기, 템플릿 복제 `ContextVar` 동시성 경쟁, Zernio/빌리빌리(B 站) 오류 강등을 근본적으로 고쳤습니다. 4단계 깨끗한 `libx264` 소프트웨어 인코딩 최후 수단, 하드웨어 인코딩 캐시, 클립 하나 깨끗한 재시도와 부분 전달, 절전 방지 잠금, ASCII 안전 임시 저장, YouTube 5단계 클라이언트 사다리 핫 업데이트 롤백, 30개 시나리오 지옥 매트릭스 관문을 추가했습니다.

## [1.6.9] - 2026-12-05

### 要点

#### English
- Major **pipeline stability & crash-resilience upgrade**: isolated local transcription (`faster-whisper`) and 3D framing/matting into protected worker processes with automatic recovery after unexpected restarts, pre-render disk space guards, and tray stop/restart confirmation when jobs are active
- Smarter **local AI, transcription & video link reliability**: auto-scaled local Ollama clip windows to `num_ctx` with automatic parameter fallback, widened Gemini 503/404 fallback, bidirectional Whisper/SenseVoice fallback with queued batch transcription, independent `yt-dlp` hot updates, and stale-proxy / YouTube download fallback
- Added **Unified 13-Platform Publish Connectors**: connect and publish clips across 13 social platforms (via Zernio & Bluesky) with a streamlined platform picker
- Improved **editing, rendering & usability**: preserve source framerates up to 60fps, respect explicit output language overrides, add one-click full subtitle copy, allow cancelling Whisper downloads and active runs, and harden editor saves & trim rebasing

#### 中文
- **주 파이프라인 안정성과 충돌 방지 자가 복구 전면 강화**: 로컬 전사와 3D 누끼/구도 잡기를 보호된 하위 프로세스로 격리하고, 비정상 재시작 후 범위가 정해진 자동 이어 하기를 지원하며, 렌더링 전 디스크 공간 보호와 작업 중 트레이 시작/종료 재확인을 추가했습니다
- **로컬 모델, 전사, 링크 다운로드 장애 허용 강화**: 로컬 Ollama가 `num_ctx`에 맞춰 클립 선택 창을 자동으로 조정하고 호환되지 않는 매개변수를 자동으로 빼며, Gemini 503/404 대체 체인을 넓혔습니다. Whisper와 SenseVoice가 서로 자동 백업하고 일괄 대기열 전사를 지원하며, 별도 `yt-dlp` 핫 업데이트 채널과 실패한 프록시/YouTube 다운로드 대체를 추가했습니다
- **새로운 통합 13개 플랫폼 원클릭 게시 커넥터**: 플랫폼 선택기를 간결하게 하고 통합 게시 게이트웨이를 연결했습니다(Zernio와 Bluesky로 13개 주요 소셜 미디어 플랫폼 지원)
- **편집, 렌더링, 상호작용 경험 개선**: 원본 프레임 속도를 최대 60fps까지 유지하고 비트레이트를 비례 조정하며, 사용자가 지정한 출력 언어를 엄격히 따르고, 전체 자막 원클릭 복사를 추가했습니다. Whisper 설치 취소와 실행 중 작업 중지를 언제든 할 수 있게 하고, 편집기 저장 직렬화와 자르기 반영을 강화했습니다

### Fixes & Improvements

- **Crash Isolation & Bounded Auto-Resume (PR #852, #857, #859, #860, #862)**: Isolated `faster-whisper` transcription, ONNX `subject_matte`, and `cv2` framing into short-lived subprocess workers with live progress and graceful fallback so native crashes no longer take down the backend; added bounded automatic resume for interrupted runs after unexpected restarts; routed desktop tray stop/restart through `QuitGuard` confirmation; added a pre-render disk space guard before FFmpeg encodes.
- **Pipeline Self-Repair, Chunk Splitting & Budget Resilience (PR #819, #821, #847, #848, #849, #850, #853, #861)**: Hardened structured LLM output self-repair and graceful degradation (#803); introduced progress-heartbeat adaptive job budgets and vision timeout frame step-down (#801); split oversized Step 1/Step 2 and clip-finder chunks on timeout or context-length errors; settled short-highlights-only runs as `partial` and auto-scaled local clip-finder windows to Ollama `num_ctx`; stripped unsupported Ollama thinking/response_format params on 400 and widened the Gemini 503/404 fallback chain; added vision transient/Gemini-429 retries, render `loudnorm`/static-crop fallbacks, wider HTML `ffv1` encode tail, and SIWC transient stream retries.
- **ASR & Download Resilience (PR #820, #823, #837, #840, #841, #851, #858, #866, #867)**: Added independent `yt-dlp` hot-update channel, stale-proxy direct bypass, YouTube SABR client fallback, non-YouTube format fallback, and typed `PipelineFailure` preservation for unreadable/incomplete links; enabled bidirectional local Whisper/SenseVoice fallback, queued concurrent SenseVoice batch transcriptions (#856), PyAV-to-FFmpeg decode recovery, inline Whisper install gating and cancellation (#838), unsupported link submit feedback (#831), and `opencv-python-headless<5` runtime self-healing with 3D back-text head anchoring.
- **Unified 13-Platform Publish Connectors (PR #832)**: Introduced unified Platform Connectors UX, streamlined `PlatformPicker`, and `PublishGateway` supporting Zernio and Bluesky across 13 social platforms.
- **Editor, Render & Output Polish (PR #818, #822, #835, #839)**: Respected explicit user output language overrides (#815); preserved source framerate up to 60fps with proportional bitrate scaling; added one-click full subtitle copy and hardened `COMMIT_SAVED` boundaries; serialized in-flight editor saves, rebased cue trims, and logged sanitized render stderr (#824).
- **Scheduled Provider Promotions & Docs Cleanup (PR #833, #836, #842, #843, #844)**: Added scheduled launch (`starts_at`) and auto-expiry (`ends_at`) windows for dynamic sponsor configs; migrated website links across 20 READMEs to `autoclip.tv` and pruned obsolete internal docs.

### 수정 및 개선

- **하위 프로세스 충돌 격리와 비정상 재시작 후 이어 하기(PR #852, #857, #859, #860, #862)**: `faster-whisper`, ONNX 인물 누끼, `cv2` 화면 추적을 수명이 짧은 제어 하위 프로세스로 격리하고 실시간 진행률과 강등 대체를 붙여, 하위 계층 오류가 더는 주 백엔드를 무너뜨리지 않습니다. 예기치 않은 재시작 후 범위가 정해진 자동 이어 하기, 트레이 중지/시작 `QuitGuard` 재확인, 렌더링 전 디스크 공간 보호를 추가했습니다.
- **주 파이프라인 자가 복구, 초장문 분할, 적응형 예산(PR #819, #821, #847, #848, #849, #850, #853, #861)**: 구조화 출력 자가 수리와 강등을 강화했습니다(#803). 진행률 하트비트 기반 적응형 작업 예산과 비전 시간 초과 시 프레임 줄이기를 도입했습니다(#801). 너무 긴 Step 1/Step 2와 클립 선택 창은 시간 초과/컨텍스트 초과 시 자동으로 나눕니다. 짧은 하이라이트만 나오면 `partial`로 정산하고, Ollama `num_ctx`에 맞춰 로컬 클립 선택 창을 자동 조정합니다. Ollama 400 매개변수 제거, Gemini 503/404 확장 체인 대체, 비전 429 재시도, 렌더링 `loudnorm`/정적 자르기 강등, HTML `ffv1` 인코딩 끝부분 허용 범위, SIWC 순간 끊김 재시도를 보완했습니다.
- **로컬 전사와 링크 다운로드 강화(PR #820, #823, #837, #840, #841, #851, #858, #866, #867)**: 별도 `yt-dlp` 핫 업데이트 채널, 실패한 프록시 직접 연결 우회, YouTube SABR 클라이언트 대체, YouTube 외 형식 최후 수단을 추가했습니다. 로컬 Whisper/SenseVoice 상호 자동 백업, SenseVoice 일괄 동시 대기열 전사(#856), PyAV→FFmpeg 디코딩 복구, Whisper 설치/작업 실행 언제든 취소(#838), 지원하지 않는 링크 명확한 오류(#831), `opencv-python-headless<5` 런타임 자가 복구를 구현했습니다.
- **통합 13개 플랫폼 게시 커넥터(PR #832)**: 통합 Platform Connectors 상호작용, 간결해진 `PlatformPicker`, `PublishGateway`(Zernio + Bluesky)를 출시했습니다.
- **편집기, 고프레임 렌더링, 출력 언어 개선(PR #818, #822, #835, #839)**: 사용자가 명시한 출력 언어를 엄격히 따릅니다(#815). 원본 프레임 속도를 최대 60fps까지 유지하고 비트레이트를 비례 조정합니다. 전체 자막 원클릭 복사를 추가하고 `COMMIT_SAVED` 경계를 강화했습니다. 편집기 동시 저장을 직렬화하고, 자른 자막 오프셋을 바로잡으며, 민감 정보를 가린 렌더링 오류를 기록합니다(#824).
- **예약 설정 기간과 문서 정리(PR #833, #836, #842, #843, #844)**: 동적 서비스 제공자 설정의 예약 공개(`starts_at`)와 만료 자동 내림(`ends_at`) 기간을 지원합니다. 20개 언어 README의 공식 사이트 링크를 `autoclip.tv`로 옮기고 오래된 문서를 정리했습니다.

## [1.6.8] - 2026-12-03

### 要点

#### English
- Streamlined **Clip Editor & Unified `VideoCard`**: unified clip, draft, and output cards with dark cinema backdrop, non-overlapping duration badge, inline title edit, compact feedback modal, visual frame cover generator with dedicated **Cover** tab, and a focused 3-tab editor (`Frame | Captions | Cover`) alongside one-click **NLE Project Export** (Jianying / CapCut / Premiere / DaVinci / FCP)
- Fixed **#798 infinite autosave loop** after one-click portrait framing (draft revision incrementing every 1.5s) and **#796 portrait blur bars** on already-vertical videos in `classic` / `tiktok` exports
- Fixed **v1.6.7 P1 pipeline stability cluster** (PR #800, Refs #799): forwarded `source_window` to visual analysis for >2h videos, cached rejected Ollama thinking params (`think` / `reasoning_effort`) and tolerated bracketed frame refs in `decode_json`, added zero-balance precheck (`GET /user/balance`) for DeepSeek before billable calls, and ran `preflight.check` on subtitle-less retry to stop `whisper_not_installed` loops
- Resolved **4 confirmed Major issues** from PR #794 (SIWC cancellation propagation, model-specific validation failure precedence, classic bare fallback layout safety, live updater deferral check) and **portrait HTML template aspect guard & editorial right-rail caption bounds** (PR #782, Refs #765, thanks `@YxYL6125`)

#### 中文
- **`VideoCard` 통합과 간결한 3탭 편집기 정리**: 하이라이트 클립, 초안, 완성 클립 카드의 모양과 동작을 통일했습니다(극장식 어두운 배경, 가리지 않는 길이 배지, 줄 안 제목 수정, 가벼운 피드백 팝업, 항상 보이는 템플릿, 시각적 프레임 추출 표지 생성기). 편집기는 깔끔한 세 칸(`画面 | 字幕 | 封面`, 화면 | 자막 | 표지)으로 정리했고, **NLE 프로젝트 무손실 내보내기**(젠잉(剪映) / CapCut / Premiere / DaVinci / FCP)를 정식 제공합니다
- **#798 원클릭 세로 화면 후 자동 저장 무한 반복**(초안 버전 번호가 1.5초마다 올라 항상 저장 안 됨으로 판단) 문제와 **#796 세로 원본이 `classic` / `tiktok`에서 흐린 배경 띠가 잘못 나오는** 문제를 수정했습니다
- **v1.6.7 주 파이프라인 P1 안정성 묶음** 수정(PR #800, 관련 #799): 초장편 영상 창(`source_window`)을 비전 분석까지 전달해 즉시 충돌을 막고, Ollama 혼합 사고 모델이 거부한 매개변수를 캐시하며 본문 프레임 번호 대괄호를 호환합니다. DeepSeek 잔액 0 호출 전 무료 사전 점검(과금 없이 HTTP 402 차단), Windows 자막 없는 링크 재시도 전에 `preflight.check`를 두어 `whisper_not_installed` 무한 반복을 막습니다
- **PR #794 고위험 수정 4건**(SIWC 취소 신호 전달, 단일 모델 검증 실패 우선순위, 클래식 순수 영상 최후 수단 `window` 레이아웃 허용, 자동 업데이트 지연 판단 시 실시간 작업 수 읽기)과 **PR #782 세로 HTML 템플릿의 가로 전환 보호와 `editorial` 자막 오른쪽 안전 영역 조정**(관련 #765, `@YxYL6125` 감사)을 합쳤습니다

### Fixes & Improvements

- **Unified `VideoCard`, Lean 3-Tab Clip Editor & Visual Cover Generator**: Consolidated `ClipCard`, `DraftResultCard`, and `OutputVariantCard` into a single `VideoCard` with synchronized aspect/duration/cover display, inline title editing, compact feedback modal, always-visible templates on the home page, QuickTime-style trim/split with smooth handle dragging, inline scene-filtered caption editing, and a dedicated **Cover** tab with visual frame capture and lightbox preview; retired the standalone Hook tab in Edit to keep the editor focused as a lean 3-tab escape hatch (`Frame | Captions | Cover`).
- **Autosave Stability (#798)**: Passed `sentSnapshot` on `COMMIT_SAVED` so backend-normalized default fields (such as `CropPoint.ease = 0` after one-click portrait auto-framing) cleanly reconcile to `saved` instead of looping 1.5s autosaves.
- **P1 Pipeline Stability & Portrait Blur Fix (PR #800, Refs #799, #796)**: Forwarded `source_window` into `intelligence.analyze()` and `analyze_game_chapters()` so trimmed windows of >2h videos validate and sample strictly within `[start, end]`; added a thread-safe 10-minute `(base_url, model)` cache for rejected Ollama `think`/`reasoning_effort` params and allowed scalar bracket citations alongside a unique JSON object in `decode_json()`; added fail-open DeepSeek `GET /user/balance` precheck (`billable_calls_before_failure = 0`); enforced `preflight.check` on `retry_command` for local subtitle-less media; kept already-portrait sources in `crop` mode on non-interview vertical platforms instead of adding blur bars and wired `ImportOptions.portrait_layout` into `_apply_framing()`.
- **SIWC, Settings, Render & Updater Hardening (PR #794)**: Propagated `JobStopped`/`ProjectDeleted`/`ServiceRestarted` out of `call_responses_stream()`, enforced explicit model-specific validation failures even when account probe failed with `unknown`, normalized non-bare `window` layout to `fit` in classic bare-video fallback, and read live `runningCount` before presenting desktop update prompts.
- **Portrait HTML Template Aspect Guard & Editorial Caption Bounds (PR #782, Refs #765, thanks `@YxYL6125`)**: Skipped portrait-only HTML overlays (`downgrade_reason="aspect_mismatch"`) when exporting non-portrait drafts, scaled fallback ASS `PlayRes` and nameplate geometry to the actual output dimensions, bounded `#zh .p.acc` wrapping with centered pop origin, and tightened `editorial` right safe inset (`140px`) on right-rail platforms (`douyin`, `tiktok`, `instagram_reels`, `youtube_shorts`).
- **Docs & Sponsor Housekeeping (PR #784, #791, #795)**: Added SSY Cloud sponsor credits across all 20 READMEs and fixed broken links in `SECURITY.md` (thanks `@es-77`).

### 수정 및 개선

- **`VideoCard` 통합, 간결한 3탭 편집기, 시각적 표지 생성기**: 기존 세 종류 카드를 `VideoCard`로 통일하고 화면 비율/길이/표지와 줄 안 제목 편집을 맞췄으며, 피드백 팝업과 첫 화면 상시 템플릿을 개선했습니다. 2단 편집기를 재구성하면서 `画面 | 字幕 | 封面`(화면 | 자막 | 표지) 세 가지 핵심 탭을 유지하고, 프레임 추출 시각적 표지와 큰 그림 미리 보기를 추가했습니다.
- **원클릭 세로 화면 자동 저장 반복 수정(#798)**: `COMMIT_SAVED`에 `sentSnapshot`을 넘겨 보낸 스냅숏과 비교해, 백엔드가 `CropPoint.ease = 0` 같은 기본값을 채운 뒤 계속 저장 안 됨으로 잘못 판단해 1.5s 자동 저장이 끝없이 실행되는 문제를 막았습니다.
- **v1.6.7 주 파이프라인 P1 안정성과 #796 세로 화면 흐림 수정(PR #800, 관련 #799, #796)**: `intelligence.analyze()`와 `analyze_game_chapters()`에 `source_window` 창 검증과 샘플링을 연결했습니다. Ollama 혼합 사고 모델용 10분 매개변수 거부 캐시를 추가하고 `decode_json()`에서 본문 대괄호 인용을 호환합니다. DeepSeek에 `GET /user/balance` 무료 사전 점검을 연결했습니다(잔액 0이면 과금 없이 402 차단). `retry_command`에 자막 없는 로컬 소재용 `preflight.check`를 보완했습니다. 세로 원본에 인물 궤적이 없으면 `crop`을 유지해 흐린 배경 띠를 억지로 넣지 않고, `portrait_layout`을 전달합니다.
- **SIWC, 모델 검증, 렌더링 최후 수단, 업데이트 팝업 강화(PR #794)**: SIWC 스트리밍 파싱이 취소/삭제/재시작 예외를 그대로 전달합니다. 계정 알 수 없음 감지 경고가 이미 명확히 실패한 단일 모델 검증을 더는 가리지 않습니다. 클래식 렌더링 순수 영상 최후 수단에서 `window` 레이아웃을 `fit`으로 통일합니다. 데스크톱 업데이트 안내는 실시간 활성 작업 수를 읽어 팝업 지연 여부를 정합니다.
- **세로 HTML 템플릿 화면 비율 보호와 `editorial` 자막 안전 영역(PR #782, 관련 #765, `@YxYL6125` 감사)**: 초안을 세로가 아닌 형식으로 내보낼 때 세로 전용 HTML 오버레이를 건너뛰고(원격 측정에 `aspect_mismatch` 기록) 실제 화면 비율에 맞춰 클래식 ASS와 이름표를 조정합니다. `editorial` 강조어 줄바꿈과 가운데 확대/축소를 제한하고, 더우인(抖音)/TikTok/Reels/Shorts에서 오른쪽 안전 여백을 `140px`로 좁혔습니다.
- **문서와 후원사 정리(PR #784, #791, #795)**: 20개 언어 README에 성산윈(胜算云) 후원사 설명을 맞추고, `SECURITY.md`의 깨진 상대 링크를 수정했습니다(`@es-77` 감사).

## [1.6.7] - 2026-12-02

### 要点

#### English
- Fixed **Sign in with ChatGPT (Beta)** connection tests, settings save readiness, and Studio generation failures (#771, #773, #772, #759): repaired SSE UTF-8 decoding, `JOSEError` token verification, accurate upstream error classification (`network_error` / `stream_interrupted` / 403 / 404), OAuth save persistence, and live account model discovery in Settings
- Hardened **Google Gemini 404 & 503 resilience**: official Gemini text, vision, and connection tests now automatically fall back across `gemini-2.5-*`, `gemini-3.*`, and `gemini-3-flash-preview` on retired-model 404s and active clip-job 503 overload spikes (including chained 404 → 503 fallback to `gemini-3.5-flash-lite`)
- Fixed **Ollama local 404/400 failures & `cover_frame` vision storms**: classified Ollama's `model '...' not found` 404 as `MODEL_NOT_FOUND` (unlocking automatic fallback to pulled local models), stripped top-level `reasoning_effort` and retried local HTTP 400 non-stream, capped local `cover_frame` thumbnails, added a `cover_frame` circuit breaker, and auto-substituted vision-unsupported 400 preset models (e.g. APIMart `deepseek-v4-flash`)
- Integrated community fixes for **Final Cut Pro FCPXML 1.10 schema order** (`#770`, thanks `@Deeeeex`), **macOS `Heiti SC` Chinese subtitle rendering hang** (`#778`, fixes `#777`, thanks `@pedroberaldo87`), **Korean Hangul full-width caption wrapping** (`#776`, thanks `@jasonkim9068`), and **DashScope ASR `/v1` URL normalization**

#### 中文
- **ChatGPT 구독 로그인(Beta) 연결 테스트, 설정 저장, 영상 생성 실패** 수정(#771, #773, #772, #759): SSE 스트림 UTF-8 디코딩과 이벤트 파싱, `JOSEError` 토큰 검증, `network_error`/`stream_interrupted`/403/404 오류의 정확한 분류, OAuth 연결 저장 준비 판정을 고치고, 설정 페이지에서 계정이 쓸 수 있는 모델 목록을 바로 새로 고쳐 보여 줍니다
- **Google Gemini 404·503 자동 대체** 전면 강화: 공식 Gemini 텍스트·비전·연결 테스트가 이제 `gemini-2.5-*`, `gemini-3.*`, `gemini-3-flash-preview` 지원 종료 404와 클립 작업 중 503 과부하 시 대체 모델로 넘어갑니다(404 → 503 연쇄 시 `gemini-3.5-flash-lite`까지 계속 대체)
- **Ollama 로컬 404/400 실패와 `cover_frame` 비전 오류 반복** 수정: Ollama `model '...' not found` 404가 `bad_base_url`로 잘못 보고되던 문제를 고쳐 연결 테스트가 이미 받아 둔 로컬 모델로 자동 전환되게 했습니다. 최상위 `reasoning_effort`를 제거하고 로컬 400에 비스트리밍 재시도를 추가했습니다. `cover_frame`에 `(base_url, model)` 서킷 브레이커와 로컬 후보 이미지 상한을 두고, 프리셋 모델이 비전 400으로 지원하지 않으면 같은 서비스의 비전 모델로 자동 전환합니다(APIMart `deepseek-v4-flash` 잦은 400 해결)
- 커뮤니티 수정 반영: **Final Cut Pro FCPXML 1.10 하위 요소 순서**(PR #770, `@Deeeeex` 감사), **macOS 중국어 자막 `STHeiti` → `Heiti SC` 멈춤 수정**(PR #778, #777 수정, `@pedroberaldo87` 감사), **한글 음절 전각 자막 줄바꿈 너비**(PR #776, `@jasonkim9068` 감사), **DashScope 클라우드 전사 `/v1` 주소 정규화**

### Fixes & Improvements

- **Sign in with ChatGPT (SIWC) Transport, Save Readiness & Live Models (#771, #773, #772, #759)**: Switched `openai_responses_transport.py` SSE parsing to explicit UTF-8 byte decoding (`iter_lines(decode_unicode=False)`) with `budget_watch` and cancellation checkpoints, handled `response.done`, object `delta`, `output_text.done`, and `failed`/`incomplete` terminal events, caught `JOSEError` in `verify_id_token`, kept freshly refreshed access tokens usable during transient JWKS outages, mapped all SIWC transport error codes away from `unknown`, recognized connected `oauth_status` in `connectionReady`/`persistableConnection`, and enabled live `chatgpt_subscription` model discovery with a Refresh action in `ProviderDetail`.
- **Clip-Finder Window Splitting, Retries, 5xx/Transport Classification, Proxy Parity & Atomic Reload**: Automatically bisected oversized (`HTTP 413` / context-length `400`) or output-truncated (`finish_reason=length/max_tokens`) clip-finder windows and skipped safety-blocked windows in multi-window runs; separated transport retries (up to 3 exponential-backoff retries) from format repairs (2 attempts) and let multi-window transient exhaustion drop only the failed window while preserving surviving clips; classified all HTTP 5xx (including Cloudflare 520–524 HTML and 529 JSON), HTML `200` proxy pages (`bad_endpoint`), Gemini safety/empty-candidate responses (`ModelResponseInvalid`), and real transport/socket exceptions (`httpx.TransportError`, `requests.RequestException`, `OSError`, `[WinError 10054]`, malformed SSE) accurately; added production direct-without-proxy retry matching validation; made `LLMManager` hot-reload atomic, exposed `init_error_type` to distinguish provider initialization errors from missing API keys, allowed unclassified `unknown` probe warnings without hard-blocking generation, and unified local concurrency (`workers() == 1`) via `is_local_model` for LAN/IPv6 Ollama.
- **Gemini 404 & 503 Resilience**: Added shared bounded `gemini_fallback_candidates()` across `GeminiProvider.call()`, Studio `vision_call()`, and `provider_validation._validate_resolved()` covering `gemini-2.5-*`, `gemini-3.*`, and `gemini-3-*` (`gemini-3-flash-preview`) 404s, active clip-job 503 overloads, chained 404 → 503 recovery, and in-session remembering of 404 fallback models so subsequent chunks skip repeated 404 probes.
- **Ollama 404/400 & Vision Cover-Frame Hardening**: Matched `model ... not found` HTTP 404 as `UpstreamErrorType.MODEL_NOT_FOUND` in `upstream_errors.py`; stripped top-level `reasoning_effort` and added single non-stream 400 fallback for local URLs in `OpenAIProvider.call()` and `intelligence.vision_call()`; classified vision HTTP 400 rejections as `vision_unsupported` with preset auto-substitution; capped local `cover_frame` candidates to 3×256px thumbnails and added a 10-minute `(base_url, model)` circuit breaker in `cover_design.py`.
- **Job Orchestration, Visual/Timeline Resilience, Render & Updater Hardening**: Relaxed the legacy 4-step timeline `min_clip_sec` floor when strict filtering drops all candidates; dropped individual out-of-bounds visual highlights instead of discarding the whole batch and kept `scan` highlights when dense `refine` times out; capped LLM boundary refinement to `AUTO_RENDER_LIMIT`, obeyed local concurrency, and degraded to sentence bounds on step timeout; prevented transient progress-write lock errors from aborting healthy renders; moved `confirm_project` preflight checks outside `store.lock`; auto-retried transient render failures (e.g. Windows `WinError 32` file locks) once before settling as `partial`; recognized transcribed `metadata/*.srt` on resume (and cleared it on fresh redo); degraded subtitle translation 300s step timeouts to original captions; reported `timeline_empty` instead of `completed` when manual content slicing yields zero drafts; added bundled `NotoSansSC-Medium.ttf` font fallback, `ffprobe` video-stream tail clamping, full HTML overlay exception downgrade to `classic`, overlong hook ellipsis truncation, `preflight` duration fallback, unified retryable atomic renames, safe temp-dir cleanup, working Whisper `HF_HUB_DOWNLOAD_TIMEOUT` / `HF_HUB_ETAG_TIMEOUT`, and desktop updater deferral while generation/render jobs are active.
- **DashScope Cloud ASR URL Normalization**: Normalized custom DashScope URLs ending in `/v1` before appending `/api/v1` in `cloud_transcription.py` to prevent `/v1/api/v1` HTTP 404s.
- **FCPXML 1.10 DTD Compliance (PR #770, thanks `@Deeeeex`)**: Reordered `<asset-clip>` children in `backend/services/studio/nle_export.py` to match the FCPXML 1.10 schema (`<adjust-transform>` before `<marker>` and `<title>`).
- **macOS `Heiti SC` Subtitle Fallback, Redesigned Drag-to-Applications DMG & Smoke Verification (PR #778, fixes #777, thanks `@pedroberaldo87`)**: Replaced the nonexistent `STHeiti` font family with `Heiti SC` in macOS subtitle fallback configuration, enabled real CJK subtitle rendering (`subtitles=True`) in `scripts/verify_macos_bundle.py`, and redesigned the macOS DMG installer with a Calm Premium Retina (`@2x`) drag-to-`Applications` layout, custom volume icon, and deterministic `.DS_Store` icon alignment.
- **Korean Hangul Caption Layout Width (PR #776, thanks `@jasonkim9068`)**: Counted precomposed Hangul syllables as full-width cells in `caption_layout.py` so Korean and mixed Korean/Latin lines wrap within the line limit.
- **Release Tooling Guardrail**: Extended `scripts/bump_version.py` to keep `server.json`, `mcpb/manifest.json`, and `mcpb/pyproject.toml` synchronized and verified in `--check`.

### 수정 및 개선

- **ChatGPT 구독 로그인(SIWC) 스트리밍 전송, 저장 준비, 실시간 모델 목록(#771, #773, #772, #759)**: `openai_responses_transport.py`를 명시적 UTF-8 바이트 스트림 디코딩으로 바꾸고 `budget_watch`와 취소 체크포인트를 연결했으며, `response.done`, 객체 `delta`, `output_text.done`, `failed`/`incomplete` 종료 상태 처리를 보완했습니다. `verify_id_token`에서 `JOSEError`를 잡고 JWKS가 잠시 닿지 않을 때도 새로 고친 토큰을 막지 않습니다. SIWC 전송 오류 코드를 모두 매핑해 `unknown`으로 빠지지 않게 했고, 프런트엔드 `connectionReady`/`persistableConnection`에서 연결된 OAuth 상태를 인식하며, 설정 페이지에 실시간 모델 검색과 새로 고침 버튼을 붙였습니다.
- **클립 찾기 창 이분할, 재시도, 5xx/전송 예외 분류, 프록시·직접 연결 일치, 핫 리로드 원자성**: 클립 찾기가 컨텍스트 초과(`413`/초과 길이 `400`)나 출력 잘림(`finish_reason=length/max_tokens`)을 만나면 창을 자동으로 둘로 나눠 이어서 실행하고, 여러 창 실행 중 콘텐츠 차단을 만나면 그 창만 건너뛰고 나머지 구간은 유지합니다. 클립 찾기 전송 재시도(최대 3회 지수 백오프)와 형식 복구(2회)를 따로 세고, 여러 창에서 일시 실패가 나면 그 창만 버리고 나머지 성공 구간은 유지합니다. 모든 5xx(Cloudflare 520–524 HTML과 529 JSON 포함), HTML `200` 오류 페이지(`bad_endpoint`), Gemini 콘텐츠 차단/빈 후보(`ModelResponseInvalid`), 실제 전송/끊김 예외를 정확히 분류합니다. 운영 OpenAI/Gemini 요청에 잘못된 프록시일 때 직접 연결로 대체하는 처리를 보완했습니다. `LLMManager` 핫 리로드를 먼저 만들고 바꾸는 방식으로 고쳤고, `init_error_type`을 노출해 초기화 오류와 키 누락을 구분하며, 분류되지 않은 `unknown` 점검 경고가 더 이상 생성을 영구히 막지 않습니다. 또 `is_local_model`로 로컬 동시 실행을 통일해 판정합니다(내부망/IPv6 Ollama 동시 실행=1).
- **Gemini 404·503 자동 대체**: `GeminiProvider.call()`, Studio `vision_call()`, `provider_validation._validate_resolved()`에 공통 `gemini_fallback_candidates()` 대체 전략을 연결해 `gemini-2.5-*`, `gemini-3.*`, `gemini-3-flash-preview` 404, 클립 작업 503 과부하, 404 → 503 연쇄 대체를 처리하고, 404 대체에 성공한 모델을 기억해 이후 조각에서 같은 404를 반복하지 않게 했습니다.
- **Ollama 404/400과 `cover_frame` 비전 보호**: `upstream_errors.py`에서 `model ... not found` 404를 `MODEL_NOT_FOUND`로 인식합니다. 최상위 `reasoning_effort`를 제거하고 로컬 주소 400에 비스트리밍 재시도를 한 번 추가했습니다. 모델의 비전 400 거부를 `vision_unsupported`로 분류하고 프리셋 모델은 같은 서비스의 비전 모델로 자동 교체합니다. `cover_design.py`에서 로컬 모델은 256px 썸네일 3장으로 줄이고 10분짜리 `(base_url, model)` 서킷 브레이커를 넣었습니다.
- **작업 조율, 비전/타임라인 안전망, 렌더링과 자동 업데이트 중단 방지 강화**: 구버전 4단계 타임라인이 모두 걸러지면 최소 길이 하한을 자동으로 완화합니다. 비전 하이라이트는 범위를 벗어난 후보만 하나씩 빼고, 정밀 스캔이 시간 초과되면 대략 스캔 결과를 유지합니다. 경계 정밀 조정은 `AUTO_RENDER_LIMIT`에 맞추고 로컬 동시 실행 수를 지키며, 단계 시간 초과 후에는 문장 경계 맞춤으로 낮춥니다. 렌더링 진행 기록이 잠금 시간 초과를 만나도 정상 영상 생성을 중단하지 않습니다. `confirm_project`는 전역 잠금을 푼 뒤 외부 점검을 합니다. 렌더링이 일시적 파일 잠금(`WinError 32` 등)을 만나면 `partial`로 확정하기 전에 한 번 자동 재시도합니다. 이어서 실행할 때 전사가 `metadata/*.srt`에 쓴 자막도 인식하고 "처음부터 다시"를 고르면 지웁니다. 렌더링 중 번역이 300s 단계 시간 초과되면 원래 자막을 유지하도록 낮춥니다. 수동 콘텐츠 자르기에서 초안이 0개면 `timeline_empty`를 정확히 보고합니다. 내장 `NotoSansSC-Medium.ttf` 글꼴 대체, `ffprobe` 비디오 스트림 끝 자르기, HTML 오버레이 전체 예외 시 기본 렌더링으로 낮추기, 너무 긴 시작 문구 자동 말줄임, `preflight` 길이 점검 대체, 결과물 이름 바꾸기 재시도, 임시 폴더 안전 정리, Whisper `HF_HUB_DOWNLOAD_TIMEOUT` / `HF_HUB_ETAG_TIMEOUT` 적용 수정을 보완했고, 제작 중인 프로젝트가 있으면 데스크톱 자동 업데이트 알림을 미루고 원클릭 재시작을 막습니다.
- **DashScope 클라우드 전사 URL 정규화**: `cloud_transcription.py`에서 끝의 `/v1`을 지운 뒤 `/api/v1`을 붙여 `/v1/api/v1` 404가 생기지 않게 했습니다.
- **FCPXML 1.10 노드 순서 수정(PR #770, `@Deeeeex` 감사)**: FCPXML 1.10 DTD 규격에 맞게 `nle_export.py`의 `<asset-clip>` 하위 요소 순서를 고쳤습니다(`<adjust-transform>`가 `<marker>`와 `<title>`보다 앞).
- **macOS `Heiti SC` 자막 글꼴 대체, 새 Retina 끌어다 놓기 설치 DMG와 스모크 검증(PR #778, #777 수정, `@pedroberaldo87` 감사)**: macOS 자막 기본 대체 글꼴을 존재하지 않는 `STHeiti`에서 시스템 내장 `Heiti SC`로 바꾸고, `scripts/verify_macos_bundle.py`에서 실제 중국어 자막 렌더링 검증을 켰으며, macOS DMG 설치 화면을 새로 디자인했습니다(`@2x` Retina 안내 배경, 정돈된 좌우 카드와 화살표 동선, `Applications` 바로 가기와 사용자 지정 볼륨 아이콘).
- **한글 전각 자막 줄바꿈 너비 수정(PR #776, `@jasonkim9068` 감사)**: `caption_layout.py`에서 완성형 한글 음절을 전각 너비로 계산해 한국어와 한영 혼합 자막이 너비를 넘치던 문제를 고쳤습니다.
- **배포 버전 번호 동기화 실수 방지**: `scripts/bump_version.py`를 확장해 `server.json`, `mcpb/manifest.json`, `mcpb/pyproject.toml`을 함께 갱신하고 검증합니다.

## [1.6.6] - 2026-12-01

### 要点

#### English
- Redesigned the **Studio Editor Workbench**: 3-pane desktop layout with a collapsible draft rail, continuous multi-scene virtual timeline (trim, split, undo/redo, autosave), direct stage framing drag, and contextual inspector
- Added **Hook Studio (First 3 Seconds)**: generate 3 opening hook headlines with multi-select batch version creation, plus an independent grounded **Highlight Lead-in** switch to preview and prepend a high-energy soundbite at `0:00`
- Added **Native NLE Project Export**: export non-destructive timelines with synchronized SRT subtitles and `[HOOK]` markers to **Premiere Pro / DaVinci Resolve (XML)**, **Final Cut Pro (FCPXML)**, **EDL**, and **JianyingPro / CapCut** (including 1-click local desktop draft writing)
- Added **Source Timeline** on the project results page (#761), expanded the **Turnkey MCP Agent Ecosystem** (#758), fixed the **Windows Sign in with ChatGPT 2560-byte Credential Manager loop** via DPAPI (#760), and updated the default blank OpenAI cover model to `gpt-image-2.5-flare` (#764)

#### 中文
- **Studio 3단 정밀 편집 작업대** 전면 업그레이드: 왼쪽 접이식 초안 목록, 아래쪽 연속 멀티 장면 가상 타임라인(다듬기, 나누기, 실행 취소/다시 실행, 자동 저장 지원), 화면 직접 끌어 구도 잡기, 오른쪽 탭 나뉜 검사기
- **"시작 · 황금 첫 3초"(开场 · 黄金前 3 秒, Hook Studio)** 추가: 각도가 다른 시작 큰 글씨 안 3가지를 한 번에 만들고 여러 개를 골라 새 버전으로 한꺼번에 저장할 수 있습니다. 별도의 "하이라이트 원음 앞에 붙이기"(高光原声前置) 스위치로 미리 듣고 멋진 구간을 `0:00` 콜드 오픈으로 앞에 붙일 수 있습니다
- **편집 프로젝트 무손실 내보내기(NLE Export)** 추가: **Premiere Pro / DaVinci Resolve(XML)**, **Final Cut Pro(FCPXML)**, **EDL**, **젠잉(剪映) / CapCut 초안** 내보내기를 지원하며(데스크톱에서는 이 PC의 젠잉/CapCut 초안 폴더에 바로 씀), 구간, 화면 구도, 자막, `[HOOK]` 표시를 모두 유지합니다
- 프로젝트 결과 페이지에 **원본 영상 타임라인** 추가와 전체 클립 페이지 넘김 수정(#761), **MCP Agent 도구 생태계** 업그레이드(#758), **Windows ChatGPT 구독 로그인 2560바이트 자격 증명 초과 무한 반복** 수정(#760), OpenAI 표지 모델을 비워 둘 때의 기본 모델을 `gpt-image-2.5-flare`로 변경(#764)

### Fixes & Improvements

- **Studio 3-Pane Workbench (`studio_workbench_v2`)**: Rebuilt `StudioEditor` into a 3-pane desktop workspace with a collapsible `ClipRail`, continuous `TimelineStrip` (drag-trim handles, playhead split `S`, one-click Tight Cut, keyboard shortcuts, undo/redo, and 1.5s autosave), direct horizontal crop drag on the video stage, contextual `EditorInspector`, and quick workbench entrypoints on `ProjectCard` and `ProjectDetailPage`.
- **Hook Studio — First 3 Seconds (`studio_hook_studio_v1`)**: Added `Scene.role` (`main` / `hook`), reserved `Draft.audio_tracks` for upcoming multi-track audio workflows, added `POST /api/v1/studio/{project_id}/hook-variants` (3 orthogonal hook headline angles + strictly grounded highlight cue candidates), and built `HookPanel` with multi-select batch draft creation, decoupled **Highlight Lead-in** audition & `0:00` prepend toggle, `[HOOK]` NLE markers, and `studio_hook_applied` analytics.
- **Native NLE Project Export (`studio_nle_export_v1`)**: Added `backend/services/studio/nle_export.py` and Studio NLE routes (`/nle/destinations`, `/drafts/{draft_id}/export-nle`, `/nle/{artifact_id}`) supporting Premiere/Resolve FCP7 XML, Final Cut Pro FCPXML 1.10, CMX 3600 EDL, and JianyingPro / CapCut `draft_content.json` (ZIP archive download or direct local draft folder write in desktop mode), integrated into the Export dialog via a `Render MP4 | Export NLE Project` switcher with `studio_nle_exported` analytics.
- **Feature Flags & Kill-Switches**: Gated `studio_workbench_v2`, `studio_nle_export_v1`, and `studio_hook_studio_v1` across frontend (`flags.defaults.json`, `flags.ts`, `FlagOverrides.tsx`) and backend (`features.py`, 503 kill-switches in `studio.py`), supporting remote/local overrides, `autoclip_safe_mode`, and `AUTOCLIP_FLAGS`.
- **Source Timeline & Clip Pagination Fixes (#761, thanks `@Deeeeex`)**: Added `SourceTimeline` on the project results page to inspect draft scenes and existing clips along the source video timeline; fixed `projectApi.getClips` pagination beyond 20 clips with explicit incomplete-list retry handling and millisecond timestamps; hardened `PublishClipPage` / `PublishWeekPage` against stale cover responses and cross-project mismatches.
- **Turnkey MCP Agent Ecosystem (#758)**: Expanded `backend/mcp_server.py`, `skills/autoclip`, `.cursor/rules/autoclip.mdc`, and `mcpb/manifest.json` with `list_recordings`, OBS gaming highlight workflows, MCP prompts, and agent recipes.
- **Windows Sign in with ChatGPT Credential Storage (#760)**: Switched Windows SIWC token storage to per-user DPAPI encrypted files (`_WindowsDpapiStore`) with atomic unique temporary file replacement to bypass Windows Credential Manager's 2560-byte `CRED_MAX_CREDENTIAL_BLOB_SIZE` limit, transparently migrating and cleaning up legacy `WinVaultKeyring` entries on read/write/delete.
- **OpenAI Default Cover Model (#764, thanks `@pcbeingused33`)**: Updated the blank-model fallback for OpenAI-compatible cover generation and editing from deprecated `gpt-image-1` to `gpt-image-2.5-flare`.

### 수정 및 개선

- **Studio 3단 정밀 편집 작업대(`studio_workbench_v2`)**: `StudioEditor`를 왼쪽 접이식 초안 줄, 가운데 화면 미리 보기와 연속 멀티 장면 가상 타임라인(다듬기 손잡이, `S` 키 나누기, 원클릭 쉼 제거, 실행 취소/다시 실행, 1.5s 자동 저장 지원), 오른쪽 탭 나뉜 속성 검사기로 된 3단 데스크톱 작업대로 업그레이드했습니다. 화면을 직접 끌어 구도를 잡을 수 있고, 첫 화면 프로젝트 카드와 프로젝트 상세 페이지에 빠른 전환 입구를 추가했습니다.
- **"시작 · 황금 첫 3초"(开场 · 黄金前 3 秒, `studio_hook_studio_v1`)**: `Scene.role`(`main` / `hook`)을 추가하고 멀티 트랙 오디오 구조 `Draft.audio_tracks`를 미리 마련했습니다. `POST /api/v1/studio/{project_id}/hook-variants` 엔드포인트를 추가해 각도 3가지의 시작 큰 글씨 문구와, 원본 자막에만 근거한 하이라이트 앞붙이기 후보를 만듭니다. 오른쪽에 서로 독립된 "시작 큰 글씨 안"(开场大字方案, 여러 개 골라 한꺼번에 "새 버전으로 저장"(存为新版本) 지원)과 "하이라이트 원음 앞에 붙이기"(高光原声前置) 미리 듣기/원클릭 앞붙이기 스위치를 추가했고, NLE `[HOOK]` 표시와 `studio_hook_applied` 분석 이벤트도 함께 내보냅니다.
- **편집 프로젝트 무손실 내보내기(`studio_nle_export_v1`)**: `nle_export.py`와 `/nle/destinations`, `/export-nle`, `/nle/{artifact_id}` 엔드포인트를 추가해 Premiere / DaVinci Resolve(FCP7 XML), Final Cut Pro(FCPXML 1.10), CMX 3600 EDL, 젠잉(剪映) / CapCut 초안 프로젝트 내보내기를 지원하고(ZIP 다운로드와 데스크톱에서 이 PC 초안 폴더에 원클릭 바로 쓰기 지원), 내보내기 창 모드 전환기와 `studio_nle_exported` 분석 이벤트를 연결했습니다.
- **새 기능 Feature Flag 스위치와 백엔드 차단**: `studio_workbench_v2`, `studio_nle_export_v1`, `studio_hook_studio_v1`에 프런트엔드·백엔드 전 구간 기능 스위치(기본 켜짐)를 연결했고, 원격/설정 페이지 로컬 스위치, `autoclip_safe_mode` 안전 모드 전체 끄기, 백엔드 `AUTOCLIP_FLAGS` 503 긴급 차단을 지원합니다.
- **프로젝트 결과 페이지 원본 타임라인과 클립 페이지 넘김 수정(#761, `@Deeeeex` 감사)**: `SourceTimeline` 컴포넌트를 추가해 원본 영상 타임코드 기준으로 초안 장면이나 기존 클립을 둘러보고 눌러서 해당 위치로 이동할 수 있습니다. `projectApi.getClips`가 예전에는 첫 페이지(20개)만 가져오던 문제를 고쳐 전체 페이지를 넘기며 중복을 없애고, 다 불러오지 못했을 때 안내와 재시도 버튼을 추가했습니다. 게시 페이지에서 비동기 표지 응답이 사용자 편집을 덮어쓰던 경쟁 상태도 고쳤습니다.
- **MCP Agent 생태계 확장(#758)**: `mcp_server.py`, `skills/autoclip`, `.cursor/rules/autoclip.mdc`, `mcpb/manifest.json`에 `list_recordings`, OBS 게임 하이라이트 흐름, MCP 프롬프트 템플릿, Agent 사용 레시피를 보완했습니다.
- **Windows ChatGPT 구독 로그인 자격 증명 초과 수정(#760)**: Windows에서 SIWC OAuth 자격 증명을 기본으로 사용자 영역 DPAPI 암호화 파일에 저장하고(고유 임시 파일 원자적 교체 방식), Windows Credential Manager 2560바이트 상한 때문에 로그인에 성공해도 다시 로그아웃 상태로 튕기던 문제를 완전히 피했습니다. 읽기/쓰기/로그아웃 때 예전 자격 증명 저장소 잔여물을 자동으로 옮기고 정리합니다.
- **OpenAI 표지 기본 모델 갱신(#764, `@pcbeingused33` 감사)**: OpenAI 호환 표지 생성·편집에서 모델을 비워 두면 지원이 끝난 `gpt-image-1`로 돌아가던 문제를 고쳐 `gpt-image-2.5-flare`로 통일했습니다.

## [1.6.5] - 2026-11-30

### 要点

#### English
- Added **One-Click Tight Cut (Remove Pauses)** in the Studio editor: automatically trims dead air and long pauses while protecting spoken captions and speaker-tracking framing, with 1-click undo
- Upgraded **Zero-Key Onboarding**: surfaced **Sign in with ChatGPT (no API key)** and **Local Ollama auto-detect (1-click connect)** directly on the home setup card
- Hardened local Whisper model downloads in mainland China with a direct **ModelScope** fallback source and socket stall timeouts so downloads no longer hang at 0% on `xethub.hf.co` redirects
- Fixed Sign in with ChatGPT (Beta) timeout crashes, Gemini 2.5 Flash probes, "Street" lower third (#751), 4 Windows preview MP4s (`yuv420p`), title toggle (#742), subtitle numbers/sizing (#749/#750), Japanese landscape/SDK, Ollama `qwen3.5`/`gemma4` 400 retries (#752), and Docker self-hosting (#728–#731)

#### 中文
- Studio 편집 페이지에 "**원클릭 쉼 제거**"(一键去停顿, Tight Cut) 추가: 말하는 영상의 긴 쉼과 숨 쉬는 틈을 자동으로 잘라 내고, 말하는 자막 구간은 똑똑하게 피하며 인물 따라가기 구도도 맞춰 줍니다. 원클릭 되돌리기를 지원합니다
- 첫 화면 안내를 "**API Key 없이 빠른 시작**"(免 API Key 极速开局)으로 업그레이드: "ChatGPT 구독으로 로그인(키 필요 없음)"과 "이 PC Ollama 자동 발견 원클릭 연결"을 바로 보여 주어 새 사용자의 첫 영상 문턱을 크게 낮췄습니다
- 중국 내 네트워크에서 로컬 Whisper 모델 다운로드 강화: **모다(魔搭) ModelScope 직접 연결 대체 소스**와 멈춤 시간 초과 보호를 추가해 `hf-mirror`가 `xethub.hf.co`로 넘어가며 0바이트에서 멈추던 문제를 완전히 해결했습니다
- ChatGPT 구독 분석 시간 초과 충돌, Gemini 2.5 Flash 점검 실패, "거리 빠른 편집"(街头快剪) 검은 하단(#751), Windows 템플릿 미리 보기 4종 `yuv420p`, 화면 제목 스위치(#742), 숫자/시간 줄바꿈과 회전 글자 크기(#749/#750), 일본어 가로 화면과 SDK, Ollama `qwen3.5`/`gemma4` 400 재시도(#752), Docker 자체 호스팅(#728–#731) 수정

### Fixes & Improvements

- **One-Click Tight Cut (Remove Pauses)**: Added `POST /api/v1/studio/{project_id}/trim-silences` and a **Trim pauses** control in the Studio editor settings panel; uses bundled FFmpeg `silencedetect`, protects spoken caption cues, preserves natural breathing padding (`0.14s`), rebases per-scene `crop_track` keyframes across split scenes, and supports 1-click restore.
- **Zero-Key Quick Start & First-Clip Activation**: Added local-only `GET /api/v1/settings/ollama/detect` (800ms localhost probe filtering out embedding models and guarding `<=8GB` laptops against heavy `>=7B` local models) and surfaced 1-click local Ollama connection plus **Sign in with ChatGPT (no API key)** in both the first-run modal (`FirstRunSetup`) and `ImportSetupCard`; added `AQ.` Gemini and `gsk_` Groq key prefix auto-detection with a 1-click **Switch to provider** button in `ProviderFields`; switched official Gemini default concurrency to sequential (`1`) with automatic `429` clip-job fallback to `gemini-2.5-flash-lite`; added coarse anonymous hardware tier telemetry (`ram_tier`, `gpu_tier`), automatic Top-3 first-pass rendering on `<=8GB` low-spec machines, background Whisper warmup after AI setup, VAD-off retry when local Whisper returns an empty transcript, a gentle rate-limited post-save GitHub Star prompt, and native `openai.Timeout` / `openai.DefaultHttpxClient` compatibility for `httpx2 >= 2.17`.
- **Whisper China Download Resilience (ModelScope Fallback)**: Added direct ModelScope (`Systran/faster-whisper-*`) download fallback into the standard local snapshot cache when `huggingface.co` is unreachable, plus bounded `HF_HUB_DOWNLOAD_TIMEOUT` / `HF_HUB_ETAG_TIMEOUT` to avoid indefinite `xethub.hf.co` 0-byte stalls.
- **Sign in with ChatGPT & Gemini 2.5 Flash Reliability**: Fixed `ChatGPTSubscriptionProvider` passing a `(connect, read)` timeout tuple into `_post_stream`'s nested tuple (which threw `ValueError: Invalid timeout` and caused `analyze / timeout` failures across Windows and macOS), plus mapped mid-stream read timeouts cleanly; set `thinking_budget: 0` on official `gemini-2.5-flash` connection and trial probes so `maxOutputTokens=16` is no longer exhausted by thinking tokens.
- **Full-Bleed Street Template & Windows Template Previews (#751)**: Updated the built-in **Street** (`street`) template from a top-1290px window with a solid black lower third to full-bleed `1080×1920` 9:16 framing with a translucent bottom gradient scrim (automatically hidden when no caption or speaker label is shown), while preserving its `1.00 ↔ 1.22` punch-in rhythm; re-encoded `streamer_split`, `gta_wasted`, `streamer_pip`, and `meme_setup` preview MP4s from `yuvj420p` to standard TV-range `yuv420p` for reliable Windows WebView2 playback.
- **Subtitle Typography, Title Toggle & Export Sizing (#742 / #749 / #750, thanks `@HEOJUNFO`)**: Added an on/off toggle (`Packaging.title_enabled`) to hide burned opening/cover title cards and top headlines on card templates like `podcast_dark` while preserving cover artwork titles (#742); preserved commas and colons inside numbers and clock times (`1,000,000`, `10:30`, `16:9`) so they are never respaced or split mid-number (#749); aligned subtitle line budget and font size with the actual output frame including phone `90°/270°` display rotation metadata, and bumped the caption cache key to `_captions-v3` (#750).
- **Japanese & Local Ollama Reliability (#752)**: Extended Japanese language preservation (`effective_audience_language`) to `youtube_long` landscape exports and titles, added native Japanese labels (`ja`) and international fallback to `ac-template-sdk.js`; hardened Ollama `qwen3`/`qwen3.5`/`gemma4` requests with OpenAI-compatible `reasoning_effort: "none"` alongside `think: false` (automatically stripping injected thinking fields on local HTTP 400 in both chat and vision calls) and stripped unclosed `<think>` tags in studio JSON decoding (#752); blocked `pytest` runs from uploading synthetic diagnostics cases to the production Cloudflare Worker.
- **Docker, Logging & Contributor Docs (#728 / #729 / #730 / #731 / #747, thanks `@wqlC`, `@thanhhfishyu`, `@Zotixxx`)**: Fixed Linux `child_guard.py` killing Whisper install subprocesses under Docker PID 1 (#728); preserved Uvicorn `AccessFormatter` tuple arguments during secret redaction (#729); served built web assets from FastAPI in `mode="web"` with corrected Docker Compose ports/healthchecks (#730); untracked runtime artifacts (`backend/dump.rdb`, `backend/system_health_report.json`, #731); added English contributing guide (`CONTRIBUTING.en.md`, #747).
- **Release Infrastructure**: Integrated two-phase SignPath Foundation Windows Authenticode signing pipeline with post-signing Tauri updater `.exe.sig` re-signing in `Desktop Build` (enabled for test signing now, ready for production release signing once the SignPath production certificate is issued).

### 수정 및 개선

- **원클릭 쉼 제거(Tight Cut)**: `POST /api/v1/studio/{project_id}/trim-silences` 엔드포인트와 Studio 편집 페이지 "원클릭 쉼 제거"(一键去停顿) 버튼을 추가했습니다. 내장 FFmpeg `silencedetect`로 긴 쉼을 찾고, 자막 말하는 구간은 자동으로 피하며 `0.14s`의 자연스러운 숨 간격을 남깁니다. 장면을 나눌 때 `crop_track` 인물 따라가기 키프레임도 함께 다시 매핑하고, 원클릭으로 쉼을 되돌릴 수 있습니다.
- **API Key 없이 빠른 시작 안내**: 로컬 전용 800ms 점검 엔드포인트 `GET /api/v1/settings/ollama/detect`를 추가했습니다(embedding 모델은 자동으로 빼고 대화 모델을 추천). 첫 화면 `ImportSetupCard`에 "이 PC Ollama 원클릭 연결"(一键连接本机 Ollama)과 "ChatGPT 구독으로 로그인(키 필요 없음)"(用 ChatGPT 订阅登录（免密钥）) 입구를 바로 둡니다.
- **Whisper 중국 내 다운로드 멈춤 방지(모다(魔搭) ModelScope 대체)**: `huggingface.co`에 닿지 않으면 ModelScope 공식 `Systran/faster-whisper-*` 직접 연결 소스를 먼저 써서 표준 오프라인 캐시 폴더에 저장하고, `HF_HUB_DOWNLOAD_TIMEOUT` / `HF_HUB_ETAG_TIMEOUT`을 보완해 `hf-mirror`가 `xethub.hf.co`로 넘어가며 0바이트에서 오래 멈추지 않게 했습니다.
- **ChatGPT 구독 경로와 Gemini 2.5 Flash 점검 수정**: `ChatGPTSubscriptionProvider`가 `(connect, read)` 시간 제한 튜플을 `requests.post`에 이중으로 감싸 넘겨 양쪽 OS 분석에서 항상 `Invalid timeout`(`analyze / timeout`)이 나던 문제를 고치고, 스트리밍 읽기 시간 초과 처리도 보완했습니다. 공식 `gemini-2.5-flash` 연결 테스트와 시험 실행 점검에 `thinking_budget: 0`을 넣어 `maxOutputTokens=16`이 기본 생각 토큰으로 다 소진돼 연결 테스트가 실패하던 문제를 막았습니다.
- **거리 빠른 편집 전체 화면 최적화와 Windows 템플릿 미리 보기 수정(#751)**: 내장 "거리 빠른 편집"(街头快剪, `street`) 템플릿을 위쪽 1290px 창 + 아래쪽 검은 바탕에서 전체 화면 `1080×1920` 배경과 아래쪽 반투명 어두운 그라데이션 덮개로 바꿨습니다(자막이나 화자 라벨이 없으면 덮개 자동 숨김). `1.00 ↔ 1.22` 리듬 확대는 그대로 유지합니다. `streamer_split`, `gta_wasted`, `streamer_pip`, `meme_setup` 템플릿 미리 보기 영상 4개를 `yuvj420p`에서 표준 `yuv420p`로 다시 인코딩해 Windows WebView2 미리 보기 디코딩 실패를 해결했습니다.
- **자막 배치, 화면 제목 스위치, 내보내기 글자 크기 수정(#742 / #749 / #750, `@HEOJUNFO` 감사)**: 템플릿 영상에 "화면 제목/오프닝"(画面标题/片头) 스위치(`Packaging.title_enabled`)를 추가해, 끄면 `podcast_dark` 등 템플릿 화면에 입혀진 오프닝 제목 카드와 위쪽 큰 제목을 숨기고 표지 이미지 제목은 유지합니다(#742). 숫자와 시간 안의 `,` / `:` / `：`(예: `1,000,000`, `10:30`, `16:9`)를 문장 구분 기호로 잘못 판단해 공백을 넣거나 숫자 중간에서 줄을 바꾸던 문제를 고쳤습니다(#749). 원본 세로 화면, `layout=none`, 휴대폰 `90°/270°` 회전 영상을 내보낼 때 자막 줄 너비와 글자 크기를 실제 출력 화면 기준으로 계산하지 않던 문제를 고치고, 자막 캐시 키를 `_captions-v3`로 올렸습니다(#750).
- **일본어 지원 보완과 로컬 Ollama 안정성(#752)**: 일본어 유지 로직을 `youtube_long` 가로 화면 내보내기와 제목 생성까지 넓히고, 공유 템플릿 SDK(`ac-template-sdk.js`)에 일본어 라벨(`ja`)과 중국어가 아닌 국제 기본값을 추가했습니다. 로컬 Ollama `qwen3`/`qwen3.5`/`gemma4` 요청에 OpenAI 호환 `reasoning_effort: "none"`과 `think: false`를 함께 넘기고(대화와 비전 경로가 로컬 HTTP 400을 만나면 생각 매개변수를 빼고 한 번 재시도), Studio JSON 파싱에서 닫히지 않은 `<think>` 태그도 걷어 냅니다(#752). `pytest` 환경에서는 진단 모듈이 운영 Cloudflare Worker에 테스트 데이터를 보내지 못하게 막았습니다.
- **Docker 자체 호스팅, 로그, 기여 문서(#728 / #729 / #730 / #731 / #747, `@wqlC`, `@thanhhfishyu`, `@Zotixxx` 감사)**: Docker 컨테이너 PID 1 환경에서 `child_guard.py`가 Whisper 설치 하위 프로세스를 잘못 죽이던 문제를 고쳤습니다(#728). 로그 비밀 가리기가 Uvicorn 접속 로그 5요소 튜플 형식을 깨뜨려 오류가 나던 문제를 고쳤습니다(#729). `mode="web"`에서 프런트엔드 빌드 결과물을 바로 제공하고 Compose 포트와 상태 점검을 바로잡았습니다(#730). 잘못 추적되던 실행 시 파일을 뺐습니다(#731). 영어 기여 안내 `CONTRIBUTING.en.md`를 추가했습니다(#747).
- **배포와 서명 기반 시설**: `Desktop Build`에 SignPath Foundation Windows 2단계 Authenticode 코드 서명 절차와 서명 후 Tauri 업데이터 `.exe.sig` 재서명 로직을 연결했습니다(지금은 테스트 서명 검증에 쓸 수 있고, SignPath 정식 인증서가 발급되면 원클릭으로 정식 버전 서명을 켭니다).

## [1.6.4] - 2026-11-29

### 要点

#### English
- Added "✦ Clone Style": drop a reference video or link to clone its editing style with live preview
- Added 2 new motion templates, plus custom brand colors, font sizes, and 3D depth controls
- Added Sign in with ChatGPT (Beta) to clip with your existing subscription—no API key needed
- Improved Japanese & Spanish subtitle layout and fixed Ollama and MiniMax provider connections

#### 中文
- "✦ 스타일 복제"(✦ 克隆风格) 추가: 참고 영상이나 링크를 올리면 같은 편집 템플릿을 원클릭으로 재현하고 실제 영상으로 미리 봅니다
- 모션 템플릿 2종 추가, 자주 쓰는 템플릿에서 브랜드 대표 색, 글자 크기, 3D 깊이를 직접 정할 수 있습니다
- ChatGPT 구독으로 API Key 없이 로그인(Beta) 추가, 구독만 있으면 바로 영상을 만들 수 있습니다
- 일본어·스페인어 등 외국어 자막 배치를 다듬고, 로컬 Ollama와 MiniMax 연결 문제를 고쳤습니다

### What's New

- **In-App "✦ Clone Style" & Template Manager**: Click **✦ Clone Style** in the template picker (including the empty state) and upload a reference video or paste a link to extract its palette, typography, motion, and 3D depth into a reusable template. Render a 3-second live preview on your imported video, iterate with natural-language tweaks, undo changes, and import/export/uninstall `.zip` template packs under **My Templates**.
- **Brand Kit & 2 Flagship Motion Templates**: Added **Kinetic Slam Pro** (`kinetic_slam_pro`) and **Cinema Card Motion** (`cinema_card_motion`) timeline motion templates. Together with 12 flagship templates (14 total, including all 5 3D depth templates), you can tune accent color, font size (`S/M/L`), and 3D depth inline and save/apply your Brand Kit in one click.
- **Zero-Key AI Subscription Sign-In (Beta)**: Added **Sign in with ChatGPT** at the top of **Settings → AI Models → Official Providers** (tokens stay in macOS Keychain / Windows DPAPI, with automatic vision fallback and a remote safety switch). Also added zero-API-key split clipping for MCP and CLI (`prepare_media` + `render_from_plan` / `autoclip ingest` + `render`) so Claude Code, Codex, and Cursor users can clip directly with their existing subscription.
- **Official Codex & Claude Code Plugin Marketplace (#725, thanks `@GamerDubz`)**: Added plugin marketplace manifests and `.mcp.json` at the repo root so you can install the `autoclip` and `template-cloner` skills plus `autoclip-mcp` with `codex plugin marketplace add zhouxiaoka/autoclip` or `/plugin marketplace add zhouxiaoka/autoclip`.

### Fixes & Improvements

- **Multilingual Subtitles & Editorial Layout (#721 / #726 / #722)**: Fixed accented Latin words (such as Spanish) being split mid-word during word-level ASR alignment, removed overly aggressive subtitle truncation in the `editorial` template, and restored spacing between multi-phrase captions (#726); properly detected Japanese as `ja` and preserved Japanese subtitles/copy on international platforms (#721); added a toggle in editorial templates to hide the source channel attribution badge (#722).
- **Provider & MCP Reliability (#695 / #716)**: Fixed local Ollama `qwen3.5:9b` "Test & Enable" health check failures (#695); migrated `minimax-cn` / `minimax` presets to the OpenAI-compatible `/v1` endpoint and `MiniMax-M3.1-Flash` with backward compatibility for legacy URLs (#716); ignored unexpanded `${AUTOCLIP_API_KEY}` placeholders on MCP startup so saved desktop keys are never overwritten; synced all new UI strings and docs across all 20 locales.

### 추가

- **앱 안 "✦ 스타일 복제"(✦ 克隆风格)와 템플릿 관리**: 템플릿 선택기(빈 상태 포함)에서 "✦ 스타일 복제"를 누르고 참고 영상을 올리거나 링크를 붙여 넣으면 색 구성, 글자 배치, 모션, 3D 깊이를 자동으로 분석해 다시 쓸 수 있는 템플릿을 만듭니다. 지금 가져온 영상으로 3초 실제 미리 보기를 바로 렌더링하고, 자연어로 여러 번 미세 조정하며, 원클릭 실행 취소를 할 수 있고, "내 템플릿"(我的模板)에서 `.zip` 템플릿 묶음을 가져오기·내보내기·제거할 수 있습니다.
- **브랜드 색 기억(Brand Kit)과 새 모션 대표 템플릿 2종**: **해머 모션(重锤动效, `kinetic_slam_pro`)**과 **빛 흐름 카드(流光卡片, `cinema_card_motion`)** 타임라인 모션 템플릿 2종을 추가했습니다. 자주 쓰는 공식 대표 템플릿 12종(모두 14종, 3D 깊이 템플릿 5종 전부 포함)과 함께 한 줄에서 대표 색, 글자 크기(`S/M/L`), 3D 깊이를 실시간으로 조절하고 원클릭으로 "브랜드 색으로 저장 / 브랜드 색 적용"(存为品牌色 / 套用品牌色)할 수 있습니다.
- **외부 AI 구독으로 API Key 없이 연결(Beta)**: "설정 → AI 모델 → 공식 공급자"(设置 → AI 模型 → 官方供应商) 맨 위에 "Sign in with ChatGPT" 데스크톱 원클릭 로그인을 추가했습니다(자격 증명은 시스템 키체인 / Windows DPAPI에만 저장, 비전 기능 자동 점검 후 낮추기 지원, 클라우드 차단 스위치 포함). MCP와 CLI에도 API Key 없이 단계를 나눠 영상을 만드는 방식(`prepare_media` + `render_from_plan` / `autoclip ingest` + `render`)을 추가해 Claude Code, Codex, Cursor 등의 사용자가 자기 구독 사용량으로 바로 영상을 만들 수 있습니다.
- **Codex & Claude Code 공식 플러그인 마켓플레이스(#725, `@GamerDubz` 감사)**: 저장소 루트에 플러그인 마켓플레이스 목록과 `.mcp.json`을 추가해 `codex plugin marketplace add zhouxiaoka/autoclip` 또는 Claude Code `/plugin marketplace add zhouxiaoka/autoclip`로 `autoclip`, `template-cloner` 스킬과 공식 `autoclip-mcp` 서비스를 한 번에 설치할 수 있습니다.

### 수정 및 개선

- **다국어 자막과 매거진 스타일 배치(#721 / #726 / #722)**: 스페인어 등 강세 기호가 있는 라틴 문자 단어가 중간에서 잘려 ASR 단어 단위 타임스탬프 맞춤이 실패하던 문제를 고치고, `editorial` 템플릿이 자막을 너비 초과로 강제로 자르던 처리를 없애고 여러 구절 사이 공백을 보완했습니다(#726). 일본어를 `ja`로 바르게 인식하고 해외 플랫폼에서 일본어 자막과 문구를 유지합니다(#721). 편집 스타일 템플릿에 원본 채널/출처 배지를 숨길 수 있는 스위치를 추가했습니다(#722).
- **모델 공급자와 MCP 호환성(#695 / #716)**: 로컬 Ollama `qwen3.5:9b` "테스트 후 사용"(测试并启用) 점검 실패를 고쳤습니다(#695). `minimax-cn` / `minimax` 프리셋을 OpenAI 호환 `/v1`과 `MiniMax-M3.1-Flash`로 바꾸고 예전 경로도 자동으로 호환합니다(#716). MCP 시작 시 펼쳐지지 않은 `${AUTOCLIP_API_KEY}` 자리 표시자를 자동으로 무시해 데스크톱에 저장된 키를 덮어쓰지 않습니다. 새 화면 문구와 문서를 20개 언어 전체에 맞췄습니다.

## [1.6.3] - 2026-11-27

### 要点

#### 中文
- 템플릿 라이브러리를 34종(내장 5종 + 핫업데이트 플래그십 템플릿 29종)으로 늘리고, 로컬 ONNX 3레이어 3D 심도 엔진과 `template-cloner` Skill을 추가했습니다
- 인터페이스 언어와 문서를 13개 언어에서 20개 언어로 확장했습니다(이탈리아어, 폴란드어, 태국어, 네덜란드어, 우크라이나어, 힌디어, 아랍어 및 RTL 지원 추가)
- 여러 영상 일괄 가져오기 독립 대기열(#701), 기본 내보내기 폴더 기억(#700), 홈 화면에서 브랜드 엔딩 원클릭 켜기/끄기, 완성본 카드의 `👎` 간단 피드백 태그를 지원합니다
- 알리바바 클라우드 바이롄(百炼) 기본 후보 모델의 403/한도 부족 시 자동 대체(#602), 0클립 보호, 잘못된 시스템 프록시의 직접 연결 대체, 여러 Windows 안정성 문제를 수정했습니다
- 중국어·영어 2분짜리 데스크톱판 이미지·GIF 빠른 시작 가이드를 추가하고, `Pillow` / `tar` 보안 의존성을 올렸습니다

#### English
- Expanded to 34 templates (5 built-in + 29 hot-updatable flagship templates) with a local ONNX 3-layer 3D depth engine and `template-cloner` skill
- Expanded UI and documentation from 13 to 20 languages (+ Italian, Polish, Thai, Dutch, Ukrainian, Hindi, Arabic with RTL support)
- Added multi-video batch import queue (#701), persistent default export directory (#700), one-click branded outro toggle on import, and light `👎` feedback tags on clip cards
- Fixed Bailian preset-model 403/quota fallback (#602), 0-clip protection, broken system-proxy direct fallback, and Windows file-lock / timezone / audio-probe resilience
- Added bilingual 2-minute Quickstart guides with real UI walkthrough GIFs, and patched `Pillow` / `tar` CVEs

### 추가

- **34종 시각 템플릿 & 로컬 ONNX 3D 심도 엔진**: 핫업데이트 플래그십 템플릿 29종(매거진 세리프, 시네마 와이드, 빨강·검정 훅, KPI 데이터 카드, 노래방 캡슐 등)을 추가했습니다. 이 중 5종은 로컬 CPU에서 도는 `PP-HumanSeg` ONNX 3레이어 심도 합성을 지원해 글자가 인물 뒤로 자연스럽게 지나갑니다. `skills/template-cloner` 복제 스킬과 템플릿 모집 양식도 함께 공개했습니다.
- **20개 언어 인터페이스와 문서**: 기존 13개 언어에 이탈리아어(`it`), 폴란드어(`pl`), 태국어(`th`), 네덜란드어(`nl`), 우크라이나어(`uk`), 힌디어(`hi`), 아랍어(`ar`, RTL 레이아웃과 좁은 카드 넘침 방지 지원)를 추가했습니다.
- **일괄 처리와 크리에이터 효율**: 영상 여러 개를 한 번에 가져와 독립 프로젝트 대기열에 넣을 수 있습니다(멱등 장부 포함, #701). 데스크톱판은 기본 내보내기 폴더를 기억합니다(#700). 홈 가져오기 화면에 「브랜드 엔딩 자동 추가(自动添加品牌片尾)」 스위치를 추가했습니다. 완성본 카드에 `👎` 간단 문제 피드백 태그(자막 가림, 표지 문구, 구도 잘림, 구간 선택 미흡, 음성·화면 싱크)를 추가했습니다.
- **클라우드 동적 서비스 제공자와 초보자 안내**: 서비스 종료된 내장 제공자를 목록에서 숨길 수 있습니다(#715). 클라우드 설정 제공자의 배지·다국어·첫 실행 팝업을 분리했습니다. 중국어·영어 2분짜리 이미지·GIF 빠른 시작 튜토리얼(`docs/QUICKSTART.md` / `docs/QUICKSTART.en.md`)과 `Show and tell` 잘못된 다운로드 문의 방지 안내를 추가했습니다.

### 수정 및 개선

- **모델 검증과 연결 안정성**: 알리바바 클라우드 바이롄(百炼) 기본 후보 모델이 403/한도 부족을 반환할 때 `qwen-plus`로 넘어가 시도하지 않던 문제를 수정했습니다(#602). 시스템 프록시가 잘못된 경우 빠른 테스트와 시험 실행 탐지가 모두 직접 연결로 자동 대체됩니다(#704). 디스크 가득 참, 네트워크 끊김, `httpx` 시간 초과 오류 분류를 세분화했습니다(#694 / #709). PyPI에 접속할 수 없을 때 중국 국내 미러로 더 빨리 전환합니다(#711).
- **0클립 보호와 완성본 품질**: `clip_finder`가 고립된 짧은 하이라이트의 최소 길이 하한을 완화하고, `youtube_long`은 컨테이너 길이 탐지가 없을 때 초안 구간으로 추정합니다. `autoclip doctor`에 FFmpeg `libass` 검사를 추가했습니다. 세로 화면 `TagPill`과 두 줄 자막을 분리해 가림을 막았습니다. 자동 표지 제목에서 ASR 말더듬과 군말을 정리합니다.
- **Windows와 Sentry 안정성**: `file_lock` 동시 실행 시간 초과를 늘리고 Windows 일시적 `PermissionError` 재시도를 추가했습니다. `sample()` 프레임 추출에 정밀 seek 대체를 추가했습니다. `game_highlights`의 비정형 모델 응답을 허용합니다. `_convert_utc_to_local`이 표준 라이브러리 고정 `UTC+8`을 써서 `pytz`의 `UnknownTimeZoneError`를 피합니다. 선택적 오디오 무음 탐지가 `OSError`를 만나면 안전하게 기능을 낮추고 계속 영상을 만듭니다. 템플릿 미리보기 재생 `AbortError`와 동적 미리보기 누락 오류를 수정했습니다.
- **보안과 규정 준수**: `Pillow 13.0.0`(CVE-2026-112393)과 `tar 7.5.19`(CVE-2026-59873)로 올리고, SignPath Foundation `CODE_SIGNING_POLICY.md`를 추가했습니다.

## [1.6.2] - 2026-11-26

### 要点

#### 中文
- 숏폼 포장 템플릿 3종을 추가하고, 템플릿 카드에 마우스를 올리면 동적 미리보기를 보여 줍니다
- 렌더링이 중단되거나 일부 실패하면 남은 버전을 원클릭으로 이어서 렌더링합니다. 완료된 완성본은 남기고 분석을 다시 돌리지 않습니다
- 30분 이상 긴 영상의 로컬 받아쓰기 안내와 「앞 30분만 처리」 빠른 옵션을 추가했습니다
- Gemini, DeepSeek, 바이롄(百炼), 로컬 Ollama의 모델 호환성과 파싱 안정성을 개선해 영상 생성 성공률을 크게 높였습니다
- 업데이트 안내를 기본으로 접어 두고 전체 업데이트 항목을 보여 주며, 여러 다운로드 재시도, Windows 파일 점유, 화면 오류를 수정했습니다

#### English
- Added 3 new short-video templates with animated hover previews on template cards
- Added one-click resume for interrupted or partially failed renders while keeping completed clips
- Added local transcription tips and a quick "First 30 minutes only" option for videos over 30 minutes
- Improved Gemini, DeepSeek, Bailian, and local Ollama reliability and parsing to raise clip success rates
- Collapsed update notes by default with full bullet lists, and fixed download retries, Windows file locks, and UI errors

### 추가

- 템플릿 라이브러리에 `highlight_note`, `meme_setup`, `clean_pill` 숏폼 포장 템플릿 3종을 추가했습니다. 템플릿 카드는 마우스를 올리면 동적 영상 미리보기를 보여 주고, 내장 템플릿과 클라우드 템플릿을 한 목록에 섞어 보여 줍니다.
- 렌더링 중단 지점부터 이어 하기와 부분 재렌더링을 지원합니다. 앱 재시작으로 중단되거나 일부 버전이 실패하면 홈 상단에 「지난번 재시작으로 중단된 제작(上次重启中断的制作)」 원클릭 이어 하기 입구가 나타나고, 상세 화면에 「완료되지 않은 버전 계속 렌더링(继续渲染未完成版本)」을 추가했습니다. 남은 클립만 이어서 렌더링하고 완료된 완성본은 남깁니다.
- 링크와 로컬 파일 가져오기에 30분 이상 긴 영상의 로컬 받아쓰기 시간 초과 방지 안내를 추가하고, 원클릭 「앞 30분만 처리(只处理前 30 分钟)」를 지원합니다.
- 앱 안 업데이트 팝업은 업데이트 설명을 기본으로 접어 둡니다. 펼치면 항목별로 모두 보여 주고 현재 화면 언어에 자동으로 맞춥니다. 제작 중에 업데이트를 설치하면 중단 경고를 보여 줍니다.
- 서비스 제공자 한도가 부족하면 상세 화면과 설정 화면에 잔액 확인/충전 바로 가기를 제공합니다.

### 수정 및 개선

- Gemini, DeepSeek, 바이롄(百炼), 로컬 Ollama의 모델 호출과 파싱 안정성을 개선했습니다. Gemini 기본 모델을 갱신하고 종료된 프리셋을 만나면 자동으로 대체합니다. 네이티브 엔드포인트 경로 문제를 수정했습니다. 구조화 단계의 불필요한 사고(thinking)를 기본으로 껐습니다. 영어 소재는 원래 언어 제목을 허용합니다. 로컬 모델 작업 예산을 늘리고 소형 모델의 JSON/사고 블록 오류를 더 너그럽게 처리합니다.
- 받아쓰기와 다운로드 복구를 개선했습니다. 링크 미리보기 전에 로컬 받아쓰기 준비 상태를 먼저 확인합니다. 받아쓰기가 비어 있으면(게임 해설 소재 포함) 시각 하이라이트로 자동 대체해 영상을 만듭니다. 바이롄(百炼) 클라우드 받아쓰기 주소 끝에 슬래시가 있을 때의 오류를 수정했습니다. 영상 다운로드 재시도와 YouTube HLS 조각 실패 대체를 강화했습니다. Whisper 모델 다운로드의 네트워크 흔들림 재시도를 강화하고 흔한 영상 형식 가져오기를 넓혔습니다.
- Windows 환경에서 완성본 저장, HTML 템플릿 오버레이, 임시 오디오 정리, 예제 프로젝트 복사 시의 파일 점유와 디스크 공간 안내 문제를 수정했습니다. 템플릿 미리보기, 설정 화면 이탈 차단, OBS 설정, 데이터베이스 동시 잠금 등 여러 오류도 수정했습니다.

## [1.6.1] - 2026-11-25

### 추가

- 서명된 `v2` 클라우드 동적 서비스 제공자 설정을 지원합니다. 새 버전 배포 없이 OpenAI 호환 제공자와 그 다국어 정보, 추천 순서, 상태 알림을 핫업데이트로 추가·삭제·수정·조회할 수 있습니다. 저장해 둔 호환 연결은 제공자가 내려간 뒤에도 계속 쓸 수 있습니다.
- 클라우드 동적 템플릿 라이브러리와 커뮤니티 템플릿 가져오기를 지원합니다. 순환 갱신되는 `templates-catalog` 목록을 내장하고, `.zip` 사용자 정의 템플릿 묶음 가져오기/제거(13개 언어)를 지원합니다. GTA VI 크리에이터 묶음과 게임 화면 분할 / PIP 템플릿 3종을 추가하고, 한 줄 템플릿 회전과 YuNet 스트리머 카메라 ROI 자동 인식을 개선했습니다.
- 사용자 정의 OpenAI 호환 연결에 HTTP Header 키-값, `reasoning_effort`, 제공자 추가 JSON 매개변수를 넣을 수 있습니다. 모델 목록, 연결 테스트, 텍스트/시각 호출이 같은 설정을 쓰며, Header 값은 공개 설정 응답에 포함되지 않습니다. 설정하지 않으면 기존 동작을 유지합니다. (#640 / #643)
- 서비스 제공자 목록에 저장하지 않은 변경 표시 배지를 추가했고(#668), DeepSeek Flash 공식 시각 모델 인식을 지원합니다(#692).

### 수정 및 개선

- 일본어 가나 전각 자막 배치 계산(#669)과 커뮤니티가 보낸 경계·안정성 문제 10건(#678–#687)을 수정했습니다.
- 운영 중 Sentry 오류 9건을 수정했습니다. 비동기 다운로드와 하위 프로세스 시간 초과 허용, Windows 종료 시 소켓 예외 정리, SSE 응답 끊김 처리, 자막과 미디어 경계의 빈 값 방어, 프런트엔드 설정과 플레이어 경계 오류를 포함합니다.
- 저장소 기본 설명을 영어 메인 README로 통일하고, 12개 언어 설명과 보조 스크립트를 `docs/`, `docker/`, `scripts/`로 정리했습니다.

## [1.6.0] - 2026-11-23

### 라이브 다시보기와 게임 하이라이트

- 홈에 「라이브 다시보기(直播回放)」 독립 입구를 추가했습니다. OBS Studio, Twitch, YouTube, Kick, Discord 등 6개 채널을 지원합니다. 데스크톱판은 Twitch / YouTube 채널에 연결해 끝난 방송을 둘러볼 수 있고, 모든 채널에서 로컬 녹화를 바로 가져오며 출처 기록을 남깁니다. OBS 수동 방송 선택은 홈으로 돌아와 게시 플랫폼과 완성본 규격을 확인하며, 백그라운드에서 비동기로 준비하고 무손실 자르기를 우선합니다.
- Twitch 채널에 연결하면 방송 전체 공개 보관본을 원클릭으로 비동기 가져오기 할 수 있습니다(실시간 다운로드 진행률과 취소 체크포인트 포함). 동시 제출 잠금, 오프라인 연결 끊김, 페이지 넘김 시 방송 선택 유지, 채널 미연결 시 시스템 키체인 팝업이 뜨지 않게, YouTube 미녹화 방송 걸러 내기를 수정했습니다.
- OBS 방송 종료 후 자동 영상 생성이 공식 OpenAI와 Gemini 엔드포인트를 지원하고, 저장된 비밀번호 지우기, 자동화 설정 변경 시 연결 유지, 핸드셰이크 이벤트 버퍼를 추가했습니다. 범용 게임 하이라이트 파이프라인을 개선해 특정 게임 쏠림을 줄이고, 시각 재검토와 개수 호출 예산을 줄였으며, 8–15초 독립 짧은 하이라이트에 앞뒤 맥락 보충/이어 붙이기와 독립 완성본의 2단계 전략을 지원합니다.

### 다국어와 편집 경험

- 인터페이스 언어, 데스크톱 트레이 메뉴, 프로젝트 설명을 8개 언어에서 13개 언어로 확장했습니다. 번체 중국어(`zh-TW`, `zh-TW / zh-HK / zh-Hant` 자동 인식 지원), 독일어, 인도네시아어, 튀르키예어, 베트남어를 추가했습니다.
- 완성본과 초안 카드 레이아웃을 통일하고, 결과 화면에서 바로 플랫폼을 바꿔 다시 만들면서 기존 완성본을 남길 수 있게 했습니다. 세로 기본 구도와 배치 규칙을 다듬었습니다.
- 아랍어 자막 배치와 문장 부호/음표 처리 문제를 수정했습니다.

### 서비스 제공자와 안정성 수정

- 공식 Gemini 텍스트 완성은 네이티브 REST 인터페이스로 직접 연결하고 네트워크 오류 원인을 유지합니다. 호환 인터페이스 오류로 분석이 중단되던 문제를 수정했습니다.
- 설정 화면에 CometAPI, Novita AI, PoYo AI 프리셋 제공자와 공식 아이콘을 추가하고, 화면 언어에 맞는 제공자 추천과 안내 링크를 보여 줍니다.
- 설정 화면의 샘플 시험 실행이 실패하면 명확한 원인을 바로 보여 줍니다. 한 번의 클립 선택 모델 호출 실패는 이해하기 쉬운 단계 안내로 묶어, 분류되지 않은 예외로 잘못 보고하지 않습니다.
- Windows에서 설치 경로나 임시 폴더에 중국어 또는 비 ASCII 문자가 있을 때 자동 프레이밍(얼굴 구도)과 화면 품질 검사가 오류를 내던 문제를 수정했습니다.

## [1.5.9] - 2026-11-18

- 처음 열면 예제를 바로 보거나 모델을 연결해 자기 영상을 자를 수 있습니다. 가져올 때 자막을 바로 붙일 수 있고, 받아쓰기를 보충한 뒤 원래 소재를 이어서 쓸 수 있습니다. 완성본은 바로 재생·다운로드할 수 있고, 게시 도구는 필요할 때 펼칩니다.
- 파일을 가져올 때 영상 선택 버튼과 형식 안내를 가운데 정렬합니다. 선택한 뒤 파일 이름을 보고 소재를 바꿀 수 있습니다.
- 편집 스타일을 고를 때 「뉴스(新闻)」와 「영화(电影)」는 같은 예제 인터뷰로 구도와 자막을 보여 주고, 표지와 재생 미리보기 모두 실제 화면을 씁니다.
- 가져오기 화면은 설정 문제를 처리해야 할 때만 안내를 보여 주고, 정상 생성 중에는 모델, 받아쓰기, 화면, 영상 도구 상태 목록을 숨깁니다.

### 기본 모델

- 바이롄(百炼)은 분석과 화면 이해에 qwen4-max, 표지에 qwen-image-2.1-pro를 고를 수 있습니다. 계정을 먼저 저장하고 용도는 나중에 채울 수 있습니다. 원클릭 설정은 직접 고른 모델을 유지합니다. 제작 중 고정 모델이 무효가 되면 교체를 안내하고, 스마트 선택은 같은 제공자의 다른 모델을 시도할 수 있습니다.
- 모델 하나의 테스트가 실패하거나 예전 받아쓰기 모델이 무효가 되어도 같은 계정의 다른 모델을 계속 쓸 수 있습니다. 설정을 떠나기 전에 변경을 저장하거나 버릴 수 있고, 여러 창에서 같은 항목을 동시에 고치면 다시 불러오라고 안내합니다.

- 서비스 제공자 상세를 다시 열면 저장된 키로 테스트하고 저장할 수 있습니다. 빠른 테스트와 시험 실행은 선택한 분석 모델을 먼저 쓰고, 설정 저장은 바로 기록하며, 빠른 테스트와 샘플 시험 실행은 사용자가 직접 실행합니다. 속도 제한과 한도 소진을 따로 안내합니다.
- OpenRouter 상세에 키를 바로 붙여 넣을 수 있습니다. 첫 사용 키 마법사는 계정 모델 목록에서 분석 모델을 고르며, 모델 ID를 직접 입력할 수도 있습니다.

- 용도 드롭다운에서 제공자나 모델을 검색해 고른 뒤 저장합니다. 설정된 클라우드 제공자는 계정 모델 목록을 처음 받아 오기 전에도 프리셋 분석 모델을 고를 수 있고, 제공자를 먼저 저장한 뒤 모델을 고를 수도 있습니다. 예전 설정을 처음 옮길 때 바이롄(百炼), DeepSeek 등 저장된 독립 제공자 계정도 전환에 쓸 수 있습니다.

### 편집 결과와 게시

- 자동 제작과 수동 내보내기 완성본이 같은 재생 가능 카드를 쓰고, 수동 초안은 버전과 내보내기 진행률을 유지합니다. 게시 문구를 따로 편집·저장·취소할 수 있습니다. 표지는 완성본과 함께 자동으로 만들어지고 바로 다시 만들 수도 있습니다. 이미지 모델이 있으면 모델을 먼저 쓰고, 없으면 영상 화면으로 이 컴퓨터에서 배치합니다.

- 수동 세로 하이라이트 초안은 가져올 때 고른 디자인 템플릿을 유지하며, 편집 화면에서 템플릿을 바꿔 다시 내보낼 수도 있습니다.
- 다른 언어 포장은 기존 시간 제한 안에서 자막 번역 시간을 따로 남겨 둡니다. 스타일 생성이 불완전하면 결과 화면에서 번역문을 남겼는지 원문을 남겼는지 설명합니다.
- 결과 화면에서 「한 버전 더 만들기(再做一版)」를 누르면 같은 소재의 제작 매개변수를 조정하고, 새 방안을 본 뒤 제작을 확정할 수 있습니다. 기존 초안과 내보낸 결과는 남습니다.

- 초안이 있는 프로젝트는 내보내기 상태에 따라 미리보기, 편집, 다운로드를 보여 줍니다. 원본 클립과 모음은 펼쳐 볼 수 있습니다. 게시 화면에서 고른 버전을 미리 보고 다운로드할 수 있고, 게시 계정이 설정되지 않았으면 바로 설정으로 갈 수 있습니다.

### 실패 복구와 진단

- 예전 프로젝트를 이어서 돌릴 때 새 자막 하이라이트 하한을 씁니다. 링크 소재가 이 컴퓨터에 없으면 카드 재시도가 다시 다운로드하고 이미 확정한 제작 방안을 그대로 씁니다.
- 한도가 소진되면 충전이나 토큰 교체 안내를 보여 주고, 키를 바꾼 뒤 잔액을 따로 확인합니다.
- 진단을 이 컴퓨터에 저장한 뒤 내보낸 위치를 보거나 따로 제출할 수 있습니다. 짧은 클립을 변환하는 동안에도 다른 프로젝트를 다룰 수 있고, 재시작하면 업로드 대기나 삭제 대기 중인 진단을 계속 처리합니다.

### 要点

1.5.8 대비 이 변경들은 후보 브랜치 `integration/1.5.9-rc`에 합쳐졌습니다(#607, `70c3a97a`까지. 이 설명 이후 커밋은 브랜치 최신 상태를 기준으로 합니다). 아직 tag를 달지 않았고 정식판으로 바꾸지도 않았습니다. 아래는 세 가지로 나눠 봅니다: 합쳐진 코드, 운영 환경, 설치 패키지 검수.

- 합쳐진 코드: 실패를 이해하기 쉬워졌고, 제작 중단과 시간 초과는 명확한 단계에서 멈추며, 세로 꽉 채우기는 9:16을 유지하고, 후원 추천은 APIMart로 바뀌었습니다. 새로 설치하면 실패 진단과 로컬 영상의 압축 짧은 클립을 자동으로 올려 영상 생성 성공률을 높이는 데 씁니다. 원본 영상 전체는 기본으로 올리지 않습니다. 첫 작업이 현재 화면에서 실패로 바뀌면 몇 초 뒤 사라지는 안내가 한 줄 나오며, 이번 오류 정보를 모은다는 것만 알리고 확인을 누를 필요는 없습니다. 링크로 가져올 때는 정리된 출처 링크와 로그만 보내고, 내려받은 영상은 올리지 않습니다.
- 운영 환경: 진단 수신 서비스는 「링크는 주소만 보내고 영상은 보내지 않음」 수정보다 먼저 만들어졌습니다. 운영 서비스가 갱신되었는지 아직 확인하지 않았으므로 끝에서 끝까지 출시되었다고 쓸 수 없습니다. 공식 사이트 다운로드는 여전히 현재 정식판을 가리켜야 하며, 이 후보를 최신 정식판으로 쓰지 않습니다.
- 설치 패키지 검수: 더 이전에 만든 양쪽 플랫폼 패키지는 이 커밋이 아닙니다. 문서가 합쳐진 뒤 최종 후보로 Windows x64와 macOS arm64 통합 패키지를 다시 만들어야 설치 검수를 할 수 있습니다.

### 실패와 제작

- 자막 하이라이트의 최소 클립 길이를 20초에서 10초로 바꿨습니다. 컨테이너 길이와 자막 끝에 같은 10초 하한을 씁니다. 20초가 안 되지만 10초는 되는 말하기 영상도 만들 수 있고, 유료 클립 선택 뒤에 영점 몇 초 차이로 버려지지 않습니다. 8분 이상 길이 구간은 바뀌지 않습니다.
- 데스크톱 서비스가 예기치 않게 종료되면 실패 기록에 종료 방식과 당시 단계를 남겨, 진짜 충돌과 잘못된 강제 종료를 구분하기 쉽게 했습니다. 정상 종료는 충돌로 보지 않습니다.
- 다운로드, 링크, 모델 응답에서 막연했던 「예기치 않은 실패(意外失败)」를 이해할 수 있는 원인으로 분류합니다. 영상을 찾을 수 없음, 로그인 필요, 링크가 영상 페이지가 아님은 모두 다음 할 일을 알려 줍니다.
- 후원 서비스 제공자 종류의 한도는 시작 전에 확인합니다. 잔액이 부족하면 더 이상 헛돌지 않고, 재시도는 「잔액 확인 및 연결 테스트(核对余额并测试连接)」로 바뀌며, 이번에 과금 요청을 보내지 않았는지 또는 과금될 수 있는 요청을 몇 번 보냈는지 적어 줍니다. 탐지가 실패해도 제작은 계속할 수 있습니다.
- 분석용 모델 슬롯은 더 이상 이미지 모델을 받지 않습니다.
- 실패 카드는 프로젝트 목록과 상세에서 같은 설명과 복구 입구를 씁니다. 다운로드 실패는 원인을 적고, 다운로드 시간 초과 뒤에 모델 설정이 열리지 않는 상태로 남지 않습니다.
- 제작 중 절전 방지는 시스템이 잠금을 확인한 뒤에 표시합니다. 해제에 실패하면 다시 시도해, 제작이 끝난 뒤에도 컴퓨터가 잠들지 않는 일을 막습니다.
- 자막 포장과 게시 문구에는 따로 시간 상한이 있습니다. 시간이 넘으면 이미 만든 부분을 남기고 내보내기를 계속합니다. 취소, 삭제, 제작 전체 시간 초과가 이 단계들의 재시도에 붙잡히지 않습니다.
- 클립을 고를 때 한도, 로그인, 인터페이스 오류를 형식 오류로 보고 반복 재시도하지 않습니다. 빈 자막은 실제 내용에 따라 다시 받아씁니다. 인물 프레이밍의 로컬 스캔이 모델 요청 시간을 잡아먹지 않아, 스캔이 끝난 뒤 시간이 남은 작업을 시간 초과로 잘못 판단하지 않습니다.
- 꽉 채우기 템플릿을 고르면 세로 완성본은 9:16 자르기를 유지합니다. 이 점은 합성 화면으로 검증했고, 실제 사용자 완성본의 보기 느낌은 아직 따로 검수하지 않았습니다.

### 추천과 통계

- 후원 추천을 APIMart로 바꾸고 Infistar 홍보는 내렸습니다. 늦게 도착한 홍보 스냅숏, 재시작 뒤의 순번, 디코딩 실패 때문에 홍보가 사라지지 않습니다.
- 익명 사용 통계의 중복 보고를 줄였습니다. 충돌 보고는 계속 예전 버전과 화면 이해의 알려진 잡음을 피하며, 영상 생성 성공률의 통계 기준은 바꾸지 않습니다.

### 개선 돕기

- 선택을 저장한 적이 없으면 실패 진단과 압축 짧은 클립을 자동으로 올리며, 먼저 확인을 누를 필요가 없습니다. 프로젝트가 현재 화면에서 진행 중에서 실패로 바뀌면 아래쪽에 약 7초 뒤 사라지는 안내가 한 줄 나옵니다. 이번 오류 정보를 모은다는 것만 알리고, 기존 설정을 열 수 있습니다. 이미 끈 선택은 이번에 보내지 않는다고 표시하며 다시 켜지지 않습니다. 한 번 본 뒤에는 다시 나오지 않습니다. 소재 범위는 여전히 설정에 적혀 있습니다.
- 로컬 영상은 기본으로 실패 지점 근처의 압축 짧은 클립(약 60초, 화질 상한 있음)을 올립니다. 실패 시점이 없으면 앞부분 약 60초를 씁니다. 클라이언트는 40MB(41943040바이트)를 넘는 짧은 클립을 올리지 않습니다. 원본 전체는 기본으로 꺼져 있고, 직접 켰을 때만 원본 파일 그대로 올립니다.
- 링크로 가져올 때는 정리된 출처 링크와 민감 정보를 지운 로그만 보내고, 내려받은 영상은 올리지 않으며 진단용으로 변환하지도 않습니다. 링크 안의 계정, 서명, 키, 로컬 경로는 보내지 않습니다. 일반 영상 번호는 남길 수 있습니다. 정리할 수 없으면 진단만 보내고 링크는 보내지 않습니다.
- 올린 진단은 서버가 14일 뒤 삭제합니다. 내용은 문제 해결과 개선에만 쓰고 학습에는 쓰지 않으며, 키, 자막 본문, 프로젝트 이름, 개인 경로는 들어 있지 않습니다.
- 실패 카드에서 여전히 먼저 미리 본 뒤 따로 제출할 수 있습니다. 이번 소재는 항목마다 체크해야 합니다. 미리보기의 출처 링크는 실제 제출 내용과 같습니다.
- 운영 진단 서비스는 이번 「링크는 주소만 보냄」에 맞춰 갱신되었는지 아직 확인하지 않았습니다. 후보 브랜치의 데스크톱 동작을 운영에서 끝에서 끝까지 쓸 수 있다고 쓰면 안 됩니다.

## [1.5.8] - 2026-11-02

### 要点

이번 버전은 주로 영상 생성을 더 안정적으로 만들었습니다. 유일한 새 기능은 키 안내입니다. 클립보드에서 키를 인식하거나, 중계 서비스가 선택적으로 제공하는 링크를 쓰며, 확인한 뒤에만 저장합니다.

- 한 번의 제작에 시간 상한이 있습니다. 시간을 넘기면 멈추고 다시 시도할 수 있으며, 더 이상 「제작 중(正在制作)」에 계속 멈춰 있지 않습니다. 긴 사고(thinking)는 생성하면서 읽도록 바꿔 중간에 끊기기 어렵습니다.
- 제작 과정에 단계 진행 막대가 있습니다. 실패하면 어느 단계에서 멈췄는지 알려 주고, 이번 요청이 이미 과금됐을 수 있으면 먼저 잔액을 확인하고 연결을 테스트하라고 안내합니다.
- 영상이 없거나 제한됐거나 모델 서비스를 잠시 쓸 수 없을 때, 원인과 다음 단계를 한 문장으로 설명합니다. 데스크톱 서비스가 예기치 않게 종료되면 자동으로 다시 시작합니다.
- API 키를 복사한 뒤 클립보드를 인식할 수 있습니다. New API를 지원하는 중계 서비스는 `autoclip://` 링크도 선택적으로 설정할 수 있습니다. 확인한 뒤에만 저장하며, 특정 업체에 기본으로 저장하지 않습니다.
- 자막이 더 이상 허사에서 끊기지 않고, 문장부호가 줄 앞이나 줄 끝에 떨어지지도 않습니다. 완성 영상은 표준 음량으로 내보냅니다. 짧은 화면 오버레이가 더 이상 완성 영상을 잘라 먹지 않습니다.

### 추가

- M1: `studio_generation_finished`에 `source_duration_sec` / `platform_count` / `is_first_success_device` / `attempt_index_on_device`를 보충했습니다. 성공률 SQL에 첫 시도 성공, 한 번도 성공하지 못함, provider별 그래프 3개를 추가했습니다.

- 서비스 제공자 카드에 실측 성공률(높음 / 중간 / 낮음)과 일반 소요 시간을 표시합니다. 추천에서는 후원 서비스 제공자가 여전히 맨 앞이고, 그 뒤는 성공률이 높은 순입니다. 성공률이 낮은 곳은 인기 목록에 남고 추천에는 들어가지 않습니다. 첫 설정에서 「기타(其他)」를 고르면 먼저 DeepSeek 연결을 권합니다(중국어 화면에서는 DeepSeek와 퉁이(通义) 중 등급이 높은 쪽).
- 아무 웹사이트에서 API 키를 복사한 뒤 창으로 돌아오거나, 설정에서 「클립보드의 키 인식(识别剪贴板中的密钥)」을 누르면 클립보드 내용이 키처럼 보이는지 판단합니다. 키처럼 보이면 하단에 안내가 뜨고, 확인한 뒤에만 저장합니다. 접두어나 엔드포인트 주소가 미리 설정된 서비스 제공자 한 곳과만 맞으면 그곳을 미리 선택합니다. 맞는 곳이 없거나 서로 모순되거나 평범한 `sk-`뿐이면 직접 고르게 하며, 후원 서비스 제공자로 넘어가지 않습니다. 이미 키가 있으면 교체하고, 취소하면 기존 키를 유지합니다. 잘못된 키, 권한 없음, 한도 부족이면 검증을 통과하지 못했다고 알려 주고, 생성은 계속 막힙니다. (#493)
- New API 계열 중계 서비스가 `autoclip://` 링크 한 줄(`key`와 주소 자리표시자)을 선택적으로 설정할 수 있습니다. 링크를 열면 확인 창만 뜨고, 확인해야 키를 저장합니다. 이 링크를 설정하지 않아도 평소처럼 입력할 수 있습니다. (#493)

### 수정




- Windows / 데스크톱에서 주 창을 닫거나 트레이에서 종료할 때의 「제작 중(正在制作)」 판정을 상태 표시줄 keep-awake와 맞췄습니다. `status=processing` 외에 `pending`과 `studio_generation_status∈{screening,production,rendering}`도 제작 중으로 봅니다. 제작 중(「제작 중, 절전 차단됨(制作中，已阻止休眠)」/「제작 중 · 진행 상황 보기(制作中 · 查看进度)」 포함)에 창을 닫으면 반드시 「제작 중 / 백그라운드에서 계속 / 그래도 종료(正在制作 / 后台继续 / 仍然退出)」 창을 띄우며, 상태가 늦게 반영되는 동안 바로 `confirm_quit`하지 않습니다. (Win e2e tip 25970f2c M3)

- macOS 앱 메뉴 「AutoClip 종료(退出 AutoClip)」와 Cmd+Q: muda의 미리 정의된 Quit(`terminate:`, 이벤트 루프가 해제된 뒤라 `prevent_exit` 불가)를 사용자 정의 `MenuItem`(id `quit` + `CmdOrCtrl+Q`)으로 바꾸고, `on_menu_event`를 거쳐 트레이 종료와 같은 `close-requested`를 씁니다. 제작 중이면 「제작 중 / 백그라운드에서 계속 / 그래도 종료(正在制作 / 后台继续 / 仍然退出)」 창을 띄우고, 백그라운드에서 계속을 고르면 프로세스가 계속 돕니다. 문구는 `set_tray_language`에 따라 바뀝니다. `ExitRequested` 가로채기는 창 해제 등의 안전장치로 남겨 둡니다. 실제 Mac에서 스모크 테스트한 뒤에 적용됐다고 판단해야 합니다. (#556의 가짜 수정 후속)

- 데스크톱 백엔드가 다시 실행되면 홈 화면 프로젝트 목록도 바로 새로 고칩니다(최대 30초 폴링을 기다리지 않음). 제작 중 끊긴 프로젝트는 「앱이 방금 다시 시작되어 이번 제작이 중단되었습니다. 다시 시도해 주세요.(应用刚重启，这次制作已中断，请重试。)」와 다시 시도 버튼을 빨리 보여 줍니다. 작업실 쪽은 이전에 #502로 처리됐습니다. (#487)
- 홈 화면 실패 프로젝트 카드를 작업실과 맞췄습니다. 문구가 비었거나 그냥 「오류(错误)」만 있어도 단계(다운로드/전사/분석/제작)와 알아듣기 쉬운 원인을 적습니다. 과금된 호출이 있으면 잔액 확인 안내를 붙입니다. Win tip 검수 때 실패 카드가 찍히지 않은 것은 대개 프로젝트가 아직 제작 중이었기 때문입니다. 이 보강으로 홈 화면에 「처리 실패(处理失败)」만 남는 일을 막습니다. (#491)
- 로컬 소형 모델(예: Ollama의 qwen2.5:7b)이 쓸 수 있는 타임라인을 내지 못하면, 홈 화면 프로젝트 카드에는 「실패(失败)」와 원인 한 문장만 적고 주제 수나 자막 블록 수는 보여 주지 않습니다. 클라우드나 이 컴퓨터의 더 큰 모델이 연결돼 있으면 「바꿔서 다시 시도(切换并重试)」할 수 있고, 대체 모델이 없으면 설정으로 갑니다. 설정에서 이런 모델을 고르면 여전히 안내 한 줄이 나오지만 저장은 막지 않습니다. (#428)
- 완성 영상 내보내기(클래식 스타일과 HTML 템플릿)는 −14 LUFS 기준 2패스 음량 정규화를 합니다. 음량을 측정하지 못하면 기존 리샘플링을 그대로 씁니다.
- 자막 굽기에서 줄 앞뒤 금칙을 지키고, 영어는 a/the/of/to/and에서 끊지 않습니다. 문장 앞의 `>>`와 단독 uh/um은 자막에 넣지 않습니다. 화자 구간은 여전히 원문을 기준으로 합니다.
- HTML 오버레이는 마지막 프레임을 반복하도록 바꿔, 짧은 오버레이가 더 이상 완성 영상을 잘라 먹지 않습니다. 매거진 스타일의 반복 마스크는 여전히 화면이 끝날 때 멈춥니다. 새로 만든 오버레이의 길이가 맞지 않으면 버립니다.
- 흔들림 검사는 0.12 샘플 픽셀 미만의 위상 노이즈를 0으로 봅니다. 고정 샷에서 약 6픽셀 이상 흔들리면 여전히 실패합니다.
- 클라우드 전사는 150초 단위로 나눕니다. 요청 제한, 게이트웨이, 오디오가 너무 긴 경우를 한 문장으로 적으며, 더 이상 막연한 provider_error만 내지 않습니다.
- 88API의 504 게이트웨이 페이지와 「사용 가능한 채널 없음(没有可用渠道)」은 상위 서비스 일시 불가로 보고 다시 시도합니다. 더 이상 모델이 없다고 보고 분석 모델을 바꾸지 않습니다.
- 표지 교정에서 성공적으로 받아 온 모델 목록은 60초 동안 캐시합니다. 목록 요청이 시간 초과되면 교정을 건너뛰고, 내려간 모델 id를 보내지 않습니다.
- 같은 초안에 완성 영상이 여러 개 있으면, 내보낼 때 열려 있는 영상의 템플릿을 씁니다. 맞는 것이 없으면 화면 비율로 맞추며, 더 이상 기본으로 첫 번째를 쓰지 않습니다.
- 분석 모델이 자동으로 바뀌면 설정 페이지에 이번에 대신 쓴 모델을 알리고, 한 번에 저장할 수 있습니다. 설정 파일을 몰래 고치지 않습니다.
- 한 번의 제작에 전체 시간 상한이 있으며 기본 20분입니다. 시간이 되면 멈추고 시간 상한을 넘었으니 다시 시도할 수 있다고 알립니다. 서비스 제공자가 계속 느리면 더 빠른 모델로 바꿀 수 있습니다. 더 이상 「게시용 완성 영상 제작 중(正在制作可发布成片)」에 멈추지 않습니다. 로컬 음성 전사는 이 20분에 포함하지 않습니다. (#492)
- 연결 테스트는 비어 있지 않은 답을 받아야 통과합니다. 빈 응답, 선택지가 없는 성공 응답, 오류가 섞인 응답은 모두 실패로 봅니다. 바이롄(百炼)의 목록에 있는 Qwen 혼합 사고 모델은 연결 테스트에서도 깊은 사고를 끕니다. (#492)
- 콘텐츠 분석과 화면 이해는 생성하면서 읽도록 바꿨습니다. 긴 사고가 응답 전체를 기다리다 게이트웨이나 읽기 시간 초과로 중간에 끊기지 않습니다. 서비스 제공자가 스트리밍을 지원하지 않으면 한 번에 통째로 읽는 방식으로 돌아갑니다. 연결 테스트는 여전히 비스트리밍 요청 한 번이며, 답이 비어 있지 않은지 확인합니다. 한 번의 제작 시간 상한은 그대로 유효합니다. (#494)
- 영상이 없거나 삭제됐으면 다른 영상으로 바꾸라고 안내하며, 예기치 않은 오류로 기록하지 않습니다. 사람 확인, 비공개, 지역 제한은 한 문장으로 설명하고 상태 코드를 붙이지 않습니다. 모델 서비스가 503을 돌려주면 잠시 쓸 수 없으니 나중에 다시 시도하라고 알립니다. (#495)
- 오류 때 가리키는 설정 위치를 「설정 → 서비스 제공자와 모델(设置 → 服务商与模型)」로 통일했습니다. 전사는 「설정 → 기본 모델 → 음성을 자막으로(设置 → 默认模型 → 语音转字幕)」입니다. (#495)
- 데스크톱 백엔드가 예기치 않게 종료되면 자동으로 다시 시작합니다(약 1초, 2초, 4초 간격, 최대 3번). 스스로 종료했거나, 트레이에서 멈췄거나, 업데이트 때문에 닫은 경우에는 다시 띄우지 않습니다. (#495)
- 잘못된 키, 한도 부족, 요청 제한, 서비스 일시 불가처럼 서비스 제공자가 이미 분명하게 답한 실패는 익명 사용 통계에 기록하고, 프로그램 충돌로 보고하지 않습니다. 같은 기기의 하루 충돌 보고에 상한을 두고, 그 뒤로는 표본만 보냅니다. 모델 요청이 끝날 때 실패 유형을 함께 보냅니다. 통계를 이미 껐다면 시작할 때 다시 켜지 않습니다. 익명 식별자를 바꾸면 이후 이벤트는 새 식별자를 씁니다. 피드백을 보낼 때 통계 서비스가 잠시 바쁘면 몇 번 더 시도합니다. (#496)
- 작업실은 제작 중 단계 진행(소재 준비, 자막, 분석, 클립, 내보내기)을 유지하며, 전사가 끝난 뒤 「게시용 완성 영상 제작 중(正在制作可发布成片)」만 남지 않습니다. 진행 막대에 단계 이름과 퍼센트를 표시합니다. 긴 사고는 현재 단계 안에서 천천히 나아가며, 끝나기 전에는 100%를 표시하지 않습니다. 추정 진행률은 단계 기준임을 밝히고, 모델 단계는 최대 약 20분이라고 알립니다. 실패하면 단계와 원인을 적고 다음 단계(연결 테스트, 다시 시도, 설정 열기)를 제시합니다. 과금된 호출이 이미 있었으면 이번 요청이 서비스 제공자에게 과금됐을 수 있으니 잔액을 확인하고 연결을 테스트한 뒤 다시 시도하라고 안내하며, 금액은 표시하지 않습니다. (#491)
- 링크 다운로드는 오디오·비디오 병합과 패키징 중에 더 이상 「다운로드 중 99%(下载中 99%)」에 멈추지 않습니다. 병합이 시작되면 「오디오·비디오 병합 중(正在合并音视频)」으로 바뀌고, 진행 막대는 진행 중 표시로 바뀌며 경과 시간은 계속 흐릅니다. 다운로드 퍼센트는 여전히 최대 99이며, 병합을 다운로드 막대가 계속 나아가는 것처럼 그리지 않습니다. (#487)
- 데스크톱 백엔드가 자동으로 다시 실행되면 작업실이 바로 프로젝트를 다시 읽습니다. 「제작 중(正在制作)」에 멈춰 있던 화면은 이번 중단에 대한 실패 설명으로 바뀌며, 먼저 창을 전환할 필요가 없습니다. 네트워크 실패 시 빠른 재시도 횟수는 그대로입니다. 백엔드가 아직 돌아오지 않았을 때도 계속 헛돌며 요청하지 않습니다. (#487)
- YouTube가 로그인 확인을 요구하거나 출처가 거부되면, 실패 페이지의 주 버튼이 가져오기로 돌아가 「브라우저 로그인 상태 사용(使用浏览器登录状态)」을 펼칩니다. 고급 설정에서 접힌 항목을 찾을 필요가 없습니다. 브라우저가 열려 있어 로그인 정보를 읽지 못하면 먼저 완전히 종료하거나 로그인된 다른 브라우저로 바꾸라고 안내합니다. 이것으로 사이트가 다운로드를 허용한다고 보장하지는 않습니다. (#481)

## [1.5.7] - 2026-10-21

### 要点

이번 버전은 주로 영상 생성을 더 안정적으로, 자막을 더 보기 좋게, 처음 쓰기를 더 쉽게 만들었습니다.

- 긴 문장이 더 이상 잘리지 않고 자동으로 여러 화면에 나눠 차례로 표시합니다. 자막이 화면에 맞춰 한 문장씩 바뀌며, 첫 문장에 멈춰 있지 않습니다.
- 제작 페이지에서 자막을 바로 켜거나 끌 수 있습니다. 매거진 스타일과 스트리트 퀵컷 두 가지 편집 스타일을 추가했습니다. 완성 영상에 표지식 큰 제목을 더 이상 굽지 않고, 제목은 표지 이미지에만 남깁니다. (#483 #485)
- 스트리트 퀵컷의 왼쪽 아래 이름표에 공개 제목 속 게스트 이름을 넣습니다(근거가 있을 때만 표시). (#486)
- 설정 페이지에서 빈 검색일 때 추천 서비스 제공자 중 APIMart를 첫 번째에 둡니다. 언어 / 화면 이해 서비스 제공자로 고를 수 있습니다. (#479 #488)
- AI 서비스를 입력하면 페이지를 새로 고치지 않아도 바로 생성할 수 있습니다. OpenAI 호환 AI 서비스라면 무엇이든 추가할 수 있습니다.
- 로컬 전사를 내려받아야 할 때 얼마나 크고 대략 얼마나 걸리는지 미리 알려 주며, 클라우드 전사로 바꿀 수도 있습니다.
- 소재가 플랫폼 요구를 만족하지 않으면(예: YouTube 가로 영상은 3분 이상 필요) 생성 전에 알려 줍니다.
- 네트워크가 불안정하거나 서비스가 바쁘면 자동으로 다시 시도합니다. 오류가 나면 원인과 해결 방법을 한 문장으로 알려 줍니다. 실패한 프로젝트는 한 번에 다시 시도할 수 있습니다.
- Windows에서 로컬 전사 설치가 더 빠르고 안정적입니다. 프록시를 켜 둬도 완성 영상을 정상적으로 내려받을 수 있습니다.

### 상세 변경

- 스트리트 퀵컷 이름표: 완성 영상의 `speakers`가 비어 있어도 공개 제목 속 게스트 이름으로 왼쪽 아래 이름표를 만들 수 있습니다. 근거가 없으면 표시하지 않습니다. 표지 제목은 계속 표지 이미지에만 나오고 완성 영상에 굽지 않습니다. (#486)

- 설정 → 서비스 제공자와 모델: 빈 검색, 전체 필터일 때 추천 목록에서 APIMart를 첫 번째에 둡니다. 88API와 Infistar의 상대 순서는 그대로입니다. (#488)

- 설정에서 APIMart를 언어 / 화면 이해 서비스 제공자로 고를 수 있습니다(기본 주소와 한 번에 받기 링크를 목록에 넣었습니다). (#479)

- APIMart 목록 카드에 공식 M 로고를 쓰고, 기능을 언어, 이미지, 영상으로 표시합니다. (#484)

- 매거진 스타일과 스트리트 퀵컷 완성 영상에 중국어 문장 전체를 표지식 큰 제목으로 굽지 않습니다. 매거진 스타일은 문장 전체에 세리프 명문구를 더 이상 쓰지 않고, 스트리트 퀵컷 중국어 자막은 자막 글자 크기로 바꾸고 문장 전체를 노랗게 하지 않습니다. 표지 제목은 그대로이고, 중국어·영어 자막도 그대로 있습니다. (#483 #485)
- 데스크톱 가져오기에서 `news`(뉴스)와 `cinema`(영화) 두 가지 `html_template`을 받습니다. 템플릿 리소스는 데스크톱 백엔드와 함께 패키징되며, 고르면 렌더링을 시작할 수 있습니다. (#485)

- 매거진 스타일과 스트리트 퀵컷의 오버레이를 1080 미리보기 규격에 맞췄습니다(글자 크기, 모션, 명문구 강조 등이 클립 선택 미리보기와 같음). 클래식 ASS와 다른 플랫폼 프리셋은 그대로입니다. (#478)

- HTML 세로 영상(매거진 스타일 / 스트리트 퀵컷)은 9:16 창으로 구도를 잡아 화자가 화면 밖으로 잘리지 않게 합니다. 단체 화면은 흐린 배경 깔기로 바꿨습니다. (#477 #480)

- 세로 프레이밍은 자막에 화자 표시가 없어도 실제로 말하는 사람(옆얼굴 포함)을 따라가며, 카메라를 정면으로 보는 청중으로 잘리지 않습니다. 이름표와 화면 속 인물이 일치합니다. (#482)

- 자막을 끄면 짧은 완성 영상의 HTML 오버레이 캐시를 긴 완성 영상에 쓰지 않아, 긴 영상 렌더링 실패를 막습니다. (#475)

- 화면 이해용 모델을 서비스 제공자가 더 이상 제공하지 않으면(예: 내려간 뒤 모델을 찾을 수 없다고 응답), 그 계정의 현재 모델 목록에서 아직 이미지를 볼 수 있는 모델로 자동으로 바꿔 한 번 더 시도하며, 설정을 고칠 필요가 없습니다. (#471)
- 바이롄(百炼)이 표지 제목을 확인할 때 원래 이미지 모델이 내려갔으면, 현재 계정의 모델 목록에서 다른 모델로 바꿔 다시 시도하며, 설정을 고칠 필요가 없습니다. (#474)
- 화면 분석에 텍스트만 처리하는 모델(예: deepseek-flash)을 고르면 가져오기 전에 이 모델은 이미지를 볼 수 없다고 알립니다. 더 이상 설정된 것으로 취급하지 않고, 이번 실패를 출력이 잘렸다고 말하지도 않습니다. (#471)

- 모델이 이미지를 볼 수 없을 때 「설정 → 모델(设置 → 模型)」에서 이미지를 볼 수 있는 모델로 바꾸라고만 안내하며, 「화면 인식(画面识别)」을 켜거나 끄라고 권하지 않습니다. (#470)

- 주 제작 페이지에 「자막(字幕)」 스위치를 추가했습니다. 설정 페이지의 「자동 완성 영상에 자막 넣기(自动成片压字幕)」와 같은 항목을 읽고 쓰며 기본은 켜짐입니다. 끄면 완성 영상에 자막이 없고 제목은 남습니다.

- 자막을 꺼도 매거진 스타일과 스트리트 퀵컷은 자막을 켰을 때와 같은 큰 제목(크기, 위치, 표시 시간 동일)을 쓰고, 자막만 뺍니다. (#472)

- 편집 페이지에서 매거진 스타일이나 스트리트 퀵컷 완성 영상을 다시 내보내면 원래 고른 스타일을 유지하며, 클래식 인터뷰 스타일로 되돌아가지 않습니다. 자막을 켜도 꺼도 같습니다. (#473)

- 상위 모델이 401/403을 돌려주면 별도 실패 코드 `llm_auth_invalid`를 쓰고, 8개 언어로 키 무효/만료 안내를 보여 줍니다. 키를 설정하지 않은 경우는 여전히 `llm_not_configured`를 씁니다. 이벤트 허용 목록과 성공률 쿼리도 함께 맞췄습니다.

- 사용자 정의 서비스 제공자의 모델 목록 가져오기를 전용 `/models` 클라이언트로 연결했습니다. 실패하면 캐시나 목록을 성공인 척 쓰지 않으며, 주소나 키를 고친 뒤에는 옛 응답을 무시합니다. 콘솔 호스트와 주소 잠금은 프리셋 목록에서 함께 읽고, Infistar API 호스트를 허용합니다. ASR 타임스탬프 지원 여부는 백엔드 어댑터가 정합니다. 쓸모없는 시나리오 체크박스를 없앴고, 목록 가져오기 오류에 주소나 키를 다시 보여 주지 않습니다.

- 설정 페이지에서 사용자 정의 OpenAI 호환 서비스 제공자를 추가할 수 있습니다. 이름, 엔드포인트 주소, 키를 입력하고, 모델 목록을 가져오거나 모델 ID를 직접 추가하며, 유형 / 시각 기능을 고릅니다. 첫 실행에서는 88API, Infistar 또는 기타 서비스 제공자를 고르도록 바꿨습니다. 후원사 한 번에 받기는 가입 페이지만 엽니다(deeplink 저장은 따로 작업). SenseVoice를 처음 켤 때 Whisper의 모델 준비 진행 줄을 그대로 씁니다. 「클립보드에서 붙여넣기(从剪贴板粘贴)」는 하지 않습니다. 이벤트 수집에는 키, 전체 URL, 사용자 경로, 사용자 텍스트가 들어가지 않습니다.

- 설정 페이지에 「기본 모델(默认模型)」 4칸(하이라이트 분석 / 화면 이해 / 음성을 자막으로 / 표지 생성)을 추가했습니다. 칸마다 「스마트 선택(智能选择)」(`model_source=preset`, 같은 서비스 제공자의 추천 목록 안에서만 낮춤)이나 「고정(固定)」(`model_source=user`)을 고를 수 있습니다. 표지는 기존 `cover` + `cover_enabled`를 계속 씁니다(끄면 영상 프레임 사용). 화면 이해는 분석 모델을 따라갈 수 있습니다. 따라가거나 고른 모델에 시각 기능이 없으면 저장 시 빨갛게 표시하되 저장은 막지 않습니다. 더빙 / 배경음악은 「곧 지원(即将支持)」 자리표시만 있고, 기본 모델 영역에 영상 용도는 없습니다. 옛 파일에서 `model_source`가 없는데 모델이 입력돼 있으면 `user`로 읽습니다. 이벤트 수집은 출처 열거값만 보내고 모델 id나 사용자 내용은 넣지 않습니다. U1 서비스 제공자 목록과 P3 주소 출처 API 위에서 4칸 선택을 제공합니다.
- 설정 페이지 「서비스 제공자와 모델(服务商与模型)」을 프리셋 JSON 기반의 목록과 상세 화면으로 바꿨습니다. 추천 / 인기 / 로컬·무료 / 더 보기로 나누고, 이름 검색과 기능 필터를 지원합니다. 연결하지 않은 서비스 제공자도 보여 주며, 「설정(配置)」이나 「한 번에 받기(一键获取)」를 누르면 상세 화면에서 키 입력을 안내합니다. 더 보기는 기본으로 접혀 있습니다. 연결하지 않은 서비스 제공자를 열면 양식만 보여 주고 빈 연결을 저장하지 않습니다. 저장할 때 참조되지 않고 키도 없는 초안은 버리고, 주소가 있는 호환 연결은 남깁니다. 저장된 사용자 정의 호환 게이트웨이는 목록에서 고칠 수 있습니다. 공통 주소가 없는 서비스 제공자(Azure / Bedrock / Vertex / Cloudflare)는 드롭다운에 넣지 않고 기본 연결로 쓰지 않습니다. 로컬 ASR은 실제로 준비됐을 때만 사용 가능으로 표시합니다. 이번 버전에서 서드파티 UI는 옮겨 오지 않았습니다. 이벤트 수집에는 키, 전체 URL, 경로, 사용자 텍스트가 들어가지 않습니다. 8개 언어 문구를 모두 채웠습니다. 기본 모델 4칸은 아래 U2 기능을, 사용자 정의 서비스 제공자 추가는 위 기능을 보세요.
- 설정 페이지의 잠긴 주소는 `backend/presets/provider_presets.json`에서 읽도록 바꿨고, 더 이상 `provider_endpoint`에 업체별 URL을 하드코딩하지 않습니다. 주소 정규화는 `#364`의 `provider_url`만 거칩니다(중복 `/v1` 제거 규칙). 잘못 붙여 넣은 `/chat/completions`는 여전히 잘라 냅니다. 정규화는 고쳐 쓰기만 하고 저장은 막지 않습니다. 콘솔 도메인은 여전히 빨갛게 표시합니다.
- 서비스 제공자와 모델 프리셋을 단일 데이터 소스 `backend/presets/provider_presets.json`(약 38곳)으로 바꿨습니다. 백엔드 `cloud_presets` / `local_presets` / `DEFAULT_MODELS`와 프런트엔드 `providers` / `modelDefaults`가 모두 이 JSON에서 읽습니다. 기존 주소와 기본 모델은 그대로입니다. wheel / CLI·MCP ZIP은 이 파일을 `backend` 패키지에 넣고 `importlib.resources`로 찾습니다. 원격 가져오기는 없고, 설정 페이지 배치도 바꾸지 않습니다. 주소가 빈 프리셋은 계속 연결 안내를 보여 줍니다. 사용자가 직접 OpenAI 호환 엔드포인트를 입력하고 검증을 통과해야 각 용도나 스마트 기본값에 쓸 수 있으며, 주소나 키를 고치면 다시 검증해야 합니다.
- 서비스 제공자 관문 매트릭스는 `backend/presets/provider_presets.json`의 표시 이름과 채팅 주소 입력을 읽습니다. 기본 모델은 항상 `matrix.py`의 live 기본값(Gemini는 `gemini-3.5-flash-lite`)을 유지하며, 제품 목록에 덮어쓰이지 않습니다. `*_MODEL`로는 여전히 덮어쓸 수 있습니다. 제품 JSON은 고치지 않고, 로그와 보고서는 계속 민감 정보를 가리며 키를 출력하지 않습니다.
- 관문 live 기본값은 제품 JSON에 쓰지 않습니다. Gemini 채팅 주소에 `/v1beta/openai`를 보충하고(제품 목록의 `gemini-3.8-flash`는 `/v1beta`만 있음), DashScope 기본값은 `qwen-plus`입니다.

- 이벤트 생산자 정리: `os`는 `macos`/`windows`/`linux`만 보내고, 영상 생성/설정 최종 상태 `outcome`은 `success`/`error`/`partial`만 보내며, 버전은 `app_version`만 보고합니다. QA/MCP/피드백에 공통 봉투를 채웠고, 옛 이벤트에는 `legacy=true`를 붙입니다. key, 전체 URL, 사용자 경로, 제목, 전사 내용은 보내지 않습니다. `feedback_submitted`는 여전히 사용자 본문과 연락처를 담을 수 있습니다.
- 릴리스에 서비스 제공자 end-to-end 관문을 추가했습니다. Linux 무화면 백엔드가 고정 소재 매트릭스로 영상을 만들고, 로컬 mock이 429 / 503 / 연결 끊김과 도중의 백엔드 강제 종료를 다룹니다. PR / push에서는 mock만 돌립니다. 야간에는 DeepSeek + Gemini 무료/저가 등급 2–3건만 돌리고, 사전 릴리스에서는 10건을 5곳에 나눕니다(곳마다 2건, ISO 주 단위로 순환). 실제 88API / DeepSeek / Gemini / DashScope / Infistar는 GitHub Environment `provider-e2e`에 key를 설정해야 돌고, 설정이 없으면 건너뛰고 보고서에 적습니다. `*_MODEL`이 없으면 가장 싼 기본 모델을 씁니다(88API `deepseek-v4-flash`, Infistar `gpt-4o-mini`, DeepSeek `deepseek-flash`, Gemini `gemini-3.5-flash-lite`, DashScope `qwen-flash`). 88API 관문 주소는 `https://api.88api.ai/v1`입니다. 장애 주입의 기대 유형은 `UpstreamErrorType`(`rate_limited` / `upstream_unavailable` / `connection`)을 쓰고, 막아야 하는 조합은 `billable_calls_before_failure = 0`을 요구합니다. Mock은 해당 회차 성공률 ≥95%여야 합니다. Live는 먼저 fail-closed(서비스 제공자 하나라도 실패, 보고서 없음/빈 보고서/해석 불가, 또는 건수가 계획보다 적으면 반드시 빨강)로 판정하고, 그 위에 사례 목록의 최근 5회, 20건이 찬 뒤의 이동 성공률 ≥95%를 더합니다. 월 예상 비용 상한은 ¥300입니다. **fail-closed는 확인했습니다. 88API 단일 탐침(`api.88api.ai` + `deepseek-v4-flash`)은 통과했고, 전체 릴리스는 여전히 단계별 live를 거칩니다.**
- 모델 설정에 `source=preset|user`(연결 주소 `base_url_source`, 용도 모델 `model_source`)를 추가했습니다. 옛 파일에 이미 입력된 모델은 `user`로 기록합니다(자동으로 낮추지 않음). 옮길 수 없는 용도는 API Key를 남기고 그 서비스 제공자의 추천 기본값으로 되돌리며, 한 번 알립니다. 프리셋 표가 바뀌어도 새 연결에만 영향을 주고, 저장된 연결은 고정되며 업데이트가 있으면 알립니다. 키, 전체 URL, 사용자 본문은 들어가지 않습니다. (1.5.7 P3)
- 설정 페이지와 사용자 정의 서비스 제공자의 「모델 목록 가져오기(获取模型列表)」를 직접 만든 `/models` 요청으로 바꿨습니다. OpenAI 호환 / Anthropic / Gemini 페이지 나누기, 15초 시간 초과, 최대 20페이지 / 2000개입니다. 오류는 기존 `upstream_errors` 분류(주소, 키, 시간 초과, 연결 끊김)를 거치며, 키, 전체 URL, 상위 원문을 돌려주지 않습니다. 계정 목록과 프리셋 `candidates`의 교집합으로 드롭다운을 채웁니다(추천이 앞, 계정 목록만 믿음; 사용자 정의에 후보가 없으면 계정 목록 사용). 검증과 `POST /settings/ai-models/fetch-list`는 같은 구현을 씁니다.

- 88API 서비스 제공자 프리셋의 엔드포인트 주소를 `https://api.88api.ai/v1`로 바꿨습니다(provider-e2e 회귀와 동일). 저장된 `https://88api.ai/v1`는 고치지 않으며 계속 쓸 수 있습니다. (1.5.7)

- 콘텐츠 분석은 `invalid_response` / `timeline_empty`에서 자동으로 다시 시도하며, 종류마다 최대 2번 더 시도합니다(첫 시도 제외). (1.5.7 #8) HTTP 일시 오류의 백오프와 유료 호출 전 ASR 사전 점검은 라인 C를 보세요.
- 설정 페이지의 엔드포인트 주소는 저장하고 입력할 때 정규화합니다. 공백과 끝의 `/`를 없애고, scheme이 없으면 로컬/공용에 따라 `http`/`https`를 붙이며, OpenAI 호환 주소는 `/v1`을 자동으로 붙이거나 중복을 없앱니다(바이롄(百炼) 전용 호스트, Gemini 공식 경로, fal.run은 각자 규칙대로). 고쳐 쓰기만 하고 저장은 막지 않습니다.

- 시작할 때 업데이트 확인: 기존 GitHub Release / Tauri updater(`latest.json`)를 그대로 씁니다. 새 버전을 찾으면 알림을 띄우고, 확인한 뒤에 내려받습니다. 같은 버전은 하루에 최대 한 번 알립니다. 설정 페이지와 알림 창에서 알림을 끌 수 있고, 끈 뒤에도 직접 확인할 수 있습니다. 확인 요청에는 사용자 식별자를 넣지 않습니다. 네트워크 실패, 요청 제한, 오프라인일 때는 조용히 넘어가며 시작을 막지 않습니다.
- 상위 오류 분류와 성공률 이벤트 필드 계약을 추가했습니다(`upstream_errors` / `llm_telemetry`, 프런트엔드 `successRateContract`). OpenAI, new-api, Gemini, DeepSeek 등의 응답에 따라 키, 잔액, 권한/그룹, 모델 없음, 주소 오류, 요청 제한, 5xx, 시간 초과/연결 끊김, 잘림을 구분합니다. 분류와 민감 정보 가리기만 제공하고, 기존 호출 흐름이나 보고는 바꾸지 않습니다. 8개 언어에 해당 안내 key를 채웠습니다.
- 영상 생성 성공률 이벤트(보고만 하고 화면은 바꾸지 않음): 모델 `call` / `vision_call`마다 `llm_request_finished`를 보냅니다. 생성/영상 생성 최종 상태에 run 단위 필드를 붙이고, 실패하면 `error_code`와 `failure_stage`가 있습니다. 가져오기 탐침과 제출 때 `asr_readiness_checked`를 보냅니다. 설정 페이지 검증용으로 `provider_validation_finished`를 마련해 두었습니다. Sentry `user.id`와 PostHog 익명 `distinct_id`를 맞췄습니다. 등록되지 않은 이벤트나 필수 필드가 빠진 경우는 `event_catalog.json` 검증 테스트가 막습니다. key, 프롬프트, 자막, 전체 URL은 보내지 않습니다. 옛 이벤트는 지우지 않습니다. `feedback_submitted`는 여전히 사용자가 직접 입력한 `text` / `contact`를 담습니다. 피드백 창에 내용과 연락처가 개발자에게 전송되어 답장과 GitHub Issue 생성에 쓰인다는 안내를 덧붙였습니다.

- 설정 페이지의 API Key는 저장하고 입력할 때 앞뒤 공백(줄바꿈 포함)을 없애, 붙여 넣을 때 공백이 섞여 401이 나는 일을 막습니다.

- 재시도와 유료 호출 전 사전 점검은 `classify_upstream_error`를 씁니다. `rate_limited` / `upstream_unavailable` / `timeout` / `connection`만 다시 시도하며, 종류마다 최대 2번 더 시도합니다(첫 요청 제외). 401/402/403/404와 잔액, 권한, 모델 없음은 더 이상 다시 시도하지 않고 분류에 맞게 안내합니다. 429는 Retry-After를 따르고, 없으면 2/4/8/16/32초에 지터를 더한 백오프를 쓰며 동시 실행 수를 절반으로 줄입니다. 블록 하나가 실패해도 나머지 블록이 끝날 때까지 기다리며, 전체 작업을 무너뜨리지 않습니다. 백엔드는 유료 호출(화면 1차 선별 포함) 전에 전사가 준비됐는지 확인하고, 준비되지 않았으면 바로 막습니다. API / MCP / CLI가 같은 관문을 씁니다. (1.5.7 라인 C)
- `model_source=preset`일 때 같은 서비스 제공자의 후보를 정해진 순서(후원사 → 인기 → 기타)로, 빈도 제한(`limit_requests` / `rate_limit_exceeded`) 뒤에 다음 모델로 바꿉니다. 한도 부족이면 바꾸지 않습니다. 직접 고른 경우와 `source`가 없는 경우는 자동으로 낮추지 않습니다. 후보 모델은 해당 호출에만 쓰고, 공유 `settings` / `current_provider`는 바꾸지 않습니다. #358의 재시도 가능 오류별 최대 2번 추가 시도 예산은 후보 사이에서 함께 쓰며, 후보마다 초기화하지 않습니다. 분할 블록마다 HTTP는 최대 6번입니다(`LLM_SDK_MAX_RETRIES` 포함). 사용자 설정을 바꾸지 않고, 서비스 제공자도 바꾸지 않습니다. (1.5.7 R1)

- autoclip-mcp를 배포할 때 `mcp-v<version>` 태그를 푸시합니다. 이 태그는 pypi environment를 거치며, `mcp-v*`에서만 배포할 수 있습니다.
- 설정 페이지에서 저장 전에 연결 검증을 합니다. 콘솔 도메인을 알아보고, 잘못 붙여 넣은 `/chat/completions`를 잘라 냅니다. 88API / Infistar / DeepSeek / Gemini / 바이롄(百炼) / OpenAI는 프리셋 주소를 잠그고, 「사용자 정의 호환(自定义兼容)」과 로컬만 고칠 수 있습니다. 주소 정규화는 이미 합쳐진 `provider_url`을 다시 씁니다(고쳐 쓰기만 하고 저장은 막지 않음). Key strip은 이미 #360으로 들어갔으므로 이 브랜치에서 다시 구현하지 않습니다. 저장 전에 `GET /models` 후 고른 모델에 약 16 token짜리 실제 작은 요청을 보내고, 0단계 `upstream_errors` 분류에 따라 안내합니다(주소 오류, 키 무효, 권한/그룹 없음, 잔액 부족, 모델 없음). 검증에 실패해도 저장은 되지만 빨갛게 표시하고 생성 전에 막습니다. 통과하면 `/models`로 모델 드롭다운을 채웁니다. 이벤트 `provider_validation_finished`(`provider`, `base_url_host`, `result`는 success/failed/skipped, `upstream_error_type`; 키나 전체 URL은 보내지 않음).

- Whisper 모델 다운로드가 끝나면 가져오기 전 점검에 전사 준비 완료가 바로 표시됩니다. 다운로드 스레드가 완전한 스냅숏을 이미 검증했으면 그 결과를 바로 쓰고, 디스크를 다시 훑을 때까지 기다리지 않습니다. Windows 검수에서 본 「다운로드가 끝났는데도 모델이 없다고 안내(下载完仍提示缺模型)」는 주로 검수 스크립트가 다운로드 전에 점검 결과를 읽었기 때문입니다(저장소 스크립트는 다운로드 뒤에 읽도록 고쳤습니다). 점검과 다운로드는 같은 캐시 폴더를 씁니다(hf-mirror 대체 포함). (1.5.7 Windows 검수)

- Windows 검수 스크립트는 업데이트 매니페스트를 판단할 때 매니페스트 자체만 봅니다. 버전 번호 형식, 대상 플랫폼, 다운로드 주소, 서명이 모두 있는지 확인하며, 온라인 latest.json이 아직 옛 버전이어도 읽을 수 있으면 통과입니다. 가상 머신이 github.com에 연결되지 않으면 환경 문제로 기록하고, 더 이상 `updater_manifest_readable=false`를 보고하지 않습니다. 온라인 latest.json은 바꾸지 않았습니다. (1.5.7 Windows 검수)

- 분석 설정에 화면 인식(`analysis_mode=visual`)을 저장한 뒤 다시 읽을 수 있습니다. `PUT /studio/analysis-preferences`가 `ai-model-settings.json`의 같은 이름 필드도 함께 고칩니다. 이전에는 이 API가 `analysis-preferences.json`에만 쓰는데 읽기는 모델 설정 파일을 우선했기 때문에, 200을 받은 직후 다시 읽어도 `auto`였습니다. 그래서 무음 소재에서 하이라이트를 지정하면 화면 인식이 꺼진 것으로 보고 가져오기 단계에서 거부했습니다(1.5.7 Mac 검수, 화면 인식 차단).

- 화면 인식 클립 선택 프롬프트를 더 이상 게임 실황으로 한정하지 않습니다. 공연, 스포츠, 뮤직비디오의 시각적 장면, 조작 시연처럼 볼거리가 보이는 소재도 후보로 올릴 수 있습니다. `other`는 게임은 아니지만 볼 가치가 있는 구간입니다. 메뉴/시상/로딩 화면은 여전히 걸러 냅니다. (1.5.7 Mac 검수: 순수 뮤직비디오가 화면 인식에서 「쓸 수 있는 장면을 찾지 못함(没有找到可用镜头)」을 반환)

- 데스크톱 설치 파일(macOS, Windows)은 playwright Python 패키지를 함께 담고 브라우저는 담지 않습니다. 매거진 스타일과 스트리트 퀵컷은 시스템 브라우저로 렌더링하며, Windows는 Edge(`channel=msedge`), macOS는 Chrome(`channel=chrome`, 찾아낸 경로를 넘겨 `~/Applications`에 설치돼 있어도 찾음)을 씁니다. 이전에는 설치 파일에 playwright가 없고 설치할 방법도 없어서, 두 플랫폼 모두 이 두 스타일을 고르면 클래식으로 돌아갔습니다(`missing_runtime`). Chrome이나 Edge를 찾지 못하면 여전히 클래식으로 돌아가며, 내보내기 결과에 Google Chrome 설치를 안내합니다(8개 언어). 빌드할 때 playwright가 설치 파일에 들어갔고 브라우저는 섞여 들어가지 않았는지 확인합니다. (1.5.7 검수, W157-F7)

- 업그레이드 후 첫 실행에서 옛 버전의 기능 스위치를 더 이상 그대로 쓰지 않습니다. 로컬 스위치 캐시에 저장 시점의 버전 번호를 기록하고, 버전이 다르면 무효로 합니다. PostHog SDK가 지난 세션에서 복원한 스위치 값도 이번 세션의 스위치 응답이 오기 전에는 쓰지 않으며, 그동안은 빌드 기본값을 따릅니다. 이전에는 1.5.6에서 업그레이드한 뒤 첫 실행에 `pkg_templates_v1=false`를 읽고 `pkg_template_picker_visual`이 빠져서, 편집 스타일 선택이 나오지 않았습니다. (W157-N3)

- 출처 보호가 쓰기 요청을 거부할 때 요청 본문을 다 읽은 뒤 403을 돌려줍니다. 이전에는 클라이언트가 `Connection: close`를 보내면 백엔드가 응답 직후 연결을 닫아 요청 본문을 읽지 않았고, Windows가 연결을 바로 재설정해서 클라이언트는 403을 받지 못하고 ConnectionAbortedError 10053만 보았습니다. 그 때문에 Windows 스모크 스크립트가 오류를 내고 데스크톱 앱을 끝내, 데스크톱 종료 코드 1로 나타났습니다(1.5.7 Windows 검수, W157-F5).

- 데스크톱이 PostHog에 기능 스위치를 요청할 때 `app_version`(예: `1.5.7`, 순수 `주.부.패치` 형식)을 넣어, 원격 스위치를 버전별로 지정할 수 있습니다(예: `app_version`이 1.5.7 이상, semver). 원격 값과 로컬 캐시는 여전히 빌드 기본값보다 우선하며 `false`도 마찬가지입니다. 1.5.7에서 기본으로 켜는 스위치는 PostHog에서 1.5.7 이상 버전을 켜짐으로 지정해야 합니다. (W157-F6, #348의 "원격으로 끌 수 없음" 규칙 철회)

- 소재 길이를 읽지 못한 경우와 소재가 1초 미만인 경우를 두 가지 안내, 두 가지 오류 코드(`source_unreadable` / `source_too_short`)로 나눴습니다. ffprobe가 길이를 읽지 못하면 먼저 ffmpeg로 디코딩해 다시 읽습니다. 그래도 읽지 못하면 경로를 뺀 ffprobe 오류를 로그와 실패 기록에 쓰고 보고합니다. (#345)

- 가져오기 페이지가 가져오기 전 점검 결과를 읽을 때 단계마다 빈 값을 확인해, 반환값에 `checks`나 개별 점검 항목이 없어도 TypeError를 내지 않습니다. (AUTOCLIP-FRONTEND-C)

- 매거진 스타일과 스트리트 퀵컷 두 가지 HTML 편집 스타일을 추가했습니다. 점수가 높은 세로 완성 영상은 고른 스타일을 쓰고, 나머지는 여전히 클래식 포장을 거칩니다. 스타일 구성 요소가 제대로 설치되지 않았거나 오버레이에 실패하면 클래식으로 돌아가며 영상 생성을 막지 않습니다. 하드웨어 인코딩을 쓸 수 없으면 기존 소프트웨어 인코딩을 씁니다. 스위치 `pkg_templates_v1`은 기본으로 켜져 있고(#335), 끄면 영상 생성 방식이 이전 버전과 같습니다. (#314 #315 #316 #317)

- 가져오기 페이지에서 편집 스타일 카드로 매거진 스타일, 스트리트 퀵컷, 클래식을 고르며, 마우스를 올리면 소리 없는 미리보기를 재생합니다. 스위치 `pkg_template_picker_visual`은 기본으로 켜져 있습니다. 미리보기 영상과 표지 이미지는 모두 설치 파일에 들어 있어 오프라인에서도 쓸 수 있고, 미리보기를 불러오지 못하면 정지 표지를 보여 줍니다. 스위치를 끄면 텍스트 선택지로 편집 스타일을 고릅니다. (#319)

- 완성 영상 품질 검사는 기본으로 기록만 하고 막지 않습니다. 스위치 `qa_gate_blocking`은 기본 shadow입니다. (#318)

- 완성 영상을 이어 붙일 때 경로의 공백과 특수 문자를 이스케이프해, 클립을 잘못 잇는 일을 막습니다. `pkg_templates_v1`을 끄면 클래식 렌더링의 ffmpeg 명령은 이전 버전과 같습니다. (#320)

- 로컬 전사와 인물 인식 구성 요소를 함께 설치해도 자동 프레이밍이 numpy 버전 충돌로 오류를 내지 않습니다. 인물 인식 구성 요소를 불러오지 못하면 기본 프레이밍을 유지하고 다시 설치하라고 안내하며, 더 이상 502를 돌려주지 않습니다. (#330, PYTHON-FASTAPI-40)

- 인물 인식 구성 요소를 불러오지 못한 뒤, 이미 불러온 numpy까지 함께 내리지 않습니다. 이전에는 같은 실행 안에서 이어서 로컬 Whisper로 전사하면 RecursionError가 나서 「로컬 Whisper 자막 생성 실패(本地 Whisper 生成字幕失败)」로 표시됐습니다(1.5.7 Mac 검수에서 발견, #331).

- 데스크톱 설치 파일을 빌드할 때 패키징 점검이 필요할 때 설치하는 playwright를 선택 런타임으로 보고, 더 이상 그 때문에 빌드를 멈추지 않습니다. (#329; 1.5.7부터 playwright는 설치 파일에 함께 들어감, W157-F7 참고)

- OpenAI의 o 시리즈, gpt-5 이후 모델(예: gpt-6-luna)은 연결 테스트와 분석에서 더 이상 400 「max_tokens를 지원하지 않음(max_tokens 不受支持)」을 내지 않습니다. 이 모델들에는 max_completion_tokens를 보내고, 다른 엔드포인트가 같은 400을 받으면 새 매개변수로 한 번 자동 재시도합니다. DeepSeek, 바이롄(百炼), Ollama 등 호환 엔드포인트는 영향이 없습니다. Fixes #333 (#334)

- 분석 모드가 자동이면 gpt-6.x를 이미지를 볼 수 있는 모델로 알아보고, 텍스트 전용으로 처리하지 않습니다. gpt-5.x는 그대로입니다. o 시리즈는 OpenAI 문서대로 나눕니다. o1, o1-pro, o3, o3-pro, o4-mini는 이미지를 볼 수 있고, o1-mini, o1-preview, o3-mini는 텍스트만 받습니다. 음성, 실시간, 전사, 검색 모델도 더 이상 시각 모델로 취급하지 않습니다(1.5.7 Windows 검수, #340).

- 가져오기 전 점검의 「화면 분석(画面分析)」 항목은 제작 흐름과 같은 기능 판정을 씁니다. 모델 기능을 「자동 인식(自动识别)」으로 고르면 gpt-6.x, gpt-4o-mini처럼 이미지를 볼 수 있는 모델에 더 이상 「화면 이해 모델이 설정되지 않음(未配置画面理解模型)」을 표시하지 않습니다. o3-mini처럼 텍스트만 받는 모델은 여전히 설정으로 가라고 안내합니다. 설정 페이지의 모델 목록과 `autoclip doctor` / MCP `check_environment`도 같은 규칙으로 표시합니다. 일반 OpenAI 호환 게이트웨이는 여전히 설정에서 기능을 명확히 골라야 합니다(1.5.7 Windows 검수, #341).

- 인물 인식 구성 요소를 자동 설치할 때 한 번에 하나만 설치합니다. 이전에는 세로 작업마다 설치를 시작해, 두 스레드가 서로 쓰고 있는 폴더를 지웠습니다. 설치 시간 초과나 옛 파일이 사용 중일 때는 원인이 담긴 경고 한 줄만 남기고, 예외 스택을 출력하지 않습니다(1.5.7 Windows 검수, #340).

- 인물 인식 구성 요소 설치는 Whisper와 같은 pip 설치 로직을 씁니다. 먼저 공식 PyPI에 연결하고, 15분 안에 설치되지 않거나 180초 동안 출력이 없으면 칭화대 미러(清华镜像)로 바꿉니다. PIP_INDEX_URL을 설정하면 그것만 씁니다. 이전에는 중국 내 네트워크에서 5%에 계속 멈췄다가 15분 시간 초과 뒤 계속 다시 시작했습니다. 편집기에 실제 진행률과 지금 내려받는 패키지를 보여 줍니다. 자동 설치가 실패하면 30분 동안 세로 작업은 자동으로 다시 설치하지 않고 전체 화면을 그대로 씁니다. 편집기에서 「다시 설치(重新安装)」를 누르는 것은 제한하지 않습니다(1.5.7 Windows 검수 W157-F1, #342).

- 구성 요소를 필요할 때 설치할 때 pip 하위 프로세스가 더 이상 백엔드의 stdin과 콘솔을 물려받지 않습니다. stdin은 null 장치에 연결하고, Windows에서는 창 없이 독립 프로세스 그룹에, 다른 시스템에서는 독립 세션에 넣습니다. 콘솔 이벤트가 pip와 백엔드 사이에서 서로 번지는 일을 막습니다(1.5.7 Windows 데스크톱 스모크 조사, #344).

- pip 설치 하위 프로세스가 더 이상 백엔드보다 오래 살지 않습니다. Windows에서는 백엔드 자신의 Job Object에 넣고(닫으면 종료), Linux에서는 PDEATHSIG를 설정하며, POSIX에서는 종료하거나 SIGTERM을 받으면 프로세스 그룹 전체를 끝냅니다. 또 실행 중인 하위 프로세스 등록표를 두어, 설치 취소와 백엔드 종료(shutdown, atexit) 때 모두 pip를 끝냅니다. 설치 취소는 자동 재시도 대기 시간에 들어가지 않습니다. 백엔드를 데스크톱 셸이 띄우지 않았을 때 pip가 약 5분 동안 고아 프로세스가 되던 문제를 고쳤습니다(1.5.7 Windows S3, #344).

- 구성 요소 설치 실패 원인 분류가 더 정확해졌습니다. pip 소스에 연결하지 못한 경우(연결 거부, 연결 재설정, 시간 초과, 프록시나 인증서 오류, DNS 조회 실패 등)를 더 이상 "쓸 수 있는 사전 컴파일 패키지가 없으니 AutoClip을 업데이트하세요"라고 말하지 않고, 네트워크나 프록시를 확인하거나 PIP_INDEX_URL을 설정하라고 안내합니다. 네트워크 오류가 없고 실제로 쓸 수 있는 wheel이 없을 때만 사전 컴파일 패키지가 없다고 안내합니다. Whisper와 인물 인식 구성 요소 모두 해당하며, 화면에는 8개 언어로 표시합니다(`error_code`). 칭화대 미러로 바꾼 뒤에는 단계마다 진행 문구에 현재 소스 이름을 붙입니다(1.5.7 W157-F2 / W157-F3, #344).

- Windows를 새로 설치한 뒤 앱에서 로컬 Whisper를 설치할 때, pip가 소스 패키지만 있는 옛 버전으로 거슬러 올라가 한 시간 넘게 현장 컴파일하다 실패하는 일이 없어졌습니다(1.5.7 Windows 검수). 이제 사전 컴파일 패키지만 설치하며, Windows에서는 faster-whisper, av, ctranslate2, onnxruntime, tokenizers를 cp313 win_amd64 wheel이 있는 버전으로 고정합니다. 먼저 공식 PyPI에 연결하고, 실패하거나 시간 초과면 칭화대 미러로 바꿉니다. 컴파일이 필요하거나, 쓸 수 있는 사전 컴파일 패키지가 없거나, 시간 초과가 나면 바로 멈추고 원인을 분명히 적습니다. (#339)

- MCP는 작업 상태를 데이터 폴더에 씁니다. 기록이 없으면 상태는 unknown, 작업 프로세스가 이미 없으면 interrupted이며, 남아 있는 프로젝트 폴더를 완료로 보지 않습니다. 진행 중인 작업을 취소할 수 있습니다. 이 렌더링을 멈추고 임시 파일을 지우며, 이미 완성된 영상은 남깁니다. 편집 스타일 목록을 볼 수 있습니다. CLI의 `--template`와 MCP의 `template`는 매거진 스타일, 스트리트 퀵컷, 클래식을 받습니다. 취소, 스타일 목록, `--template`는 `mcp_v2_tools`가 제어하며, 이 스위치는 기본으로 켜져 있습니다(#335). (#323)

- 익명 사용 통계를 켜면 CLI와 MCP가 어떤 도구를 호출했는지, 성공했는지, 걸린 시간을 기록하며, 경로, 파일 이름, 키는 넣지 않습니다. 통계를 끄면 보내지 않습니다. (#325)

- 어시스턴트용 설명을 완성 영상, 표지, 문구, 게시 패키지 기준으로 쓰도록 바꿨습니다. 옛 클립만 필요할 때는 참고 설명을 읽습니다. 문서의 버전 번호는 설치된 패키지에서 읽도록 바꿔, 더 이상 하드코딩하지 않습니다. (#321 #322)

- autoclip-mcp는 1.5.7과 함께 PyPI에 배포되며, 배포 후 uvx로 쓸 수 있습니다. (#324)

- autoclip-mcp를 PyPI에 배포했습니다. `uvx autoclip-mcp`로 바로 설치하고 MCP server를 시작할 수 있습니다. 문서에 Claude Code, Cursor, Codex의 uvx 설정을 보충했으며, 모델 키는 모두 환경 변수 `AUTOCLIP_API_KEY`에서 읽고 설정에 평문으로 쓰지 않습니다. (#328)

- 편집 스타일 기본 켜짐: `pkg_templates_v1`, `pkg_template_picker_visual`, `mcp_v2_tools`가 기본으로 켜져 있고, 익명 통계를 끄거나 원격 스위치를 받지 못해도 켜져 있습니다. PostHog 원격 값(`false` 포함), 로컬 덮어쓰기, `AUTOCLIP_FLAGS=...=off`로 끌 수 있으며, 안전 모드 `autoclip_safe_mode`는 이들을 끕니다. 가져오기 페이지는 기본으로 스타일 카드로 스타일을 고릅니다. `qa_gate_blocking`은 기본 shadow로, 기록만 하고 막지 않습니다. 가져오기 페이지는 기본으로 매거진 스타일을 고릅니다. CLI에 `--template`가 없거나 MCP에 `template`를 넘기지 않으면 기본은 클래식이며, 양쪽 기본값이 다른 것은 의도한 것입니다. docs/CLI_AND_MCP.md를 보세요. (#335)

- 매거진 스타일과 스트리트 퀵컷의 제목과 자막이 어떤 화면에서도 잘 보입니다. 글자를 밝은색으로 바꾸고 얇은 외곽선과 짧은 그림자를 더했습니다(빛 번짐 없음). 제목이나 자막이 있으면 뒤에 어두운 그라데이션을 한 겹 깝니다. 아직 읽지 않은 자막 단어는 불투명도 0.82를 유지하며, 더 이상 어둡게 하지 않습니다. 템플릿 골든 샘플과 대비 테스트도 함께 고쳤습니다. 매거진 스타일 제목은 줄 단위로 줄바꿈하며, 두 줄 제목을 한 문장으로 붙이지 않습니다. (#335)

## [1.5.6] - 2026-10-09

- 기본 자동 사전 점검이 실패하면 작업 전체를 실패시키지 않고 자막 경로로 바꿔 계속 영상을 만듭니다. 시각 분석을 명시적으로 요청한 경우에만 멈춥니다.

- 가져오기 전에 분석 모델, 전사, 시각, FFmpeg를 점검합니다. 빠진 것이 있으면 연결·설치·설정 열기 버튼을 바로 보여 줍니다. 자막이 없고 전사가 준비되지 않았으면 시작할 수 없습니다.

- 자동 영상 생성 실패 이벤트에 실패 단계, HTTP 상태, 자막/시각 경로를 채워 넣어, 모든 실패를 뭉뚱그려 모델 오류로 기록하지 않습니다.

- 설치 스모크 테스트를 Studio 원클릭 영상 생성으로 진행하고, ffprobe로 완성 영상을 검사합니다.

- 데스크톱판은 더 이상 Celery를 시작하지 않습니다. 프로젝트 목록은 studio.json의 영상 생성 최종 상태를 기준으로 삼아, 첫 화면이 계속 「제작 중(制作中)」에 머무는 일을 막습니다.

- 더 이상 쓰지 않는 옛 가져오기 페이지와 참조되지 않는 Celery 실험 파일을 삭제했습니다.

- 실패 기록에 모델 서비스가 돌려준 HTTP 상태를 남깁니다. 헬스 체크 API가 실제 버전 번호를 알려 줍니다. 동영상 사이트가 다운로드를 거부하면(HTTP 403/412/429) 다운로드 도구의 영어 원문 대신 중국어로 된 원인과 함께 네트워크를 바꾸거나 브라우저 로그인 정보로 다시 시도하라는 안내를 보여 줍니다. (#297)

- 전사 모델을 백그라운드에서 내려받고 실제 상태를 보여 주며, 미리 "다운로드 완료"라고 알리지 않습니다. 가져오기 전에 선택한 모델이 로컬에 있는지 확인하고, 없으면 바로 내려받을 수 있습니다. 모델 다운로드는 기본적으로 공식 소스에 먼저 연결하고, 실패하면 미러로 바꿉니다. 완성 영상 초안 두 개가 같은 구간을 고르지 않습니다. 완성 영상 렌더링이 끝나기 전에는 첫 화면에 "완료"를 표시하지 않습니다. (#298)

- Windows 덮어쓰기 설치는 앱이 종료되었는지 먼저 확인한 뒤 남은 백그라운드 프로세스를 끝내, 쓸 수 없는 앱이 남지 않게 합니다. 덮어쓰기 설치 때 옛 버전이 남긴 백엔드 파일을 지우며, 사용자 데이터에는 영향이 없습니다. (#299)

- 영상이 너무 짧거나, 오디오 트랙이 없고 화면 분석으로 바꿀 수도 없으면 모델을 호출하기 전에 바로 원인을 알려 주어, 모델 요청을 먼저 쓰고 실패하는 일이 없습니다. 제작 중에 프로젝트를 삭제하면 백그라운드 렌더링을 멈추고 프로젝트 파일을 정리합니다. (#300)

- 제작 중에 앱이 닫히거나 재시작되면, 끝나지 않은 프로젝트에 「서비스가 재시작되었습니다. 다시 생성해 주세요(服务已重启，请重新生成)」를 표시하고 다시 생성 버튼을 제공합니다. 완료나 계속 제작 중으로 표시하지 않습니다. 시작할 때 삭제된 프로젝트가 남긴 폴더를 정리합니다. 로컬 Whisper 전사 중에 진행률(%)을 보여 줍니다. 모델 서비스 연결 실패, 시간 초과, 요청 제한 때는 짧은 설명 한 줄만 보여 줍니다. Windows 제거 시 기본적으로 %APPDATA%\AutoClip을 남기고, 데이터 삭제를 체크한 경우에만 함께 지우며, 업그레이드 때는 지우지 않습니다. (#301)

- Ollama, LM Studio 같은 로컬 모델로 긴 영상을 분석할 때 자막을 더 작은 조각으로 나눠 보내, 컨텍스트 부족으로 잘리는 일을 줄입니다. 설정 페이지에서 로컬 모델의 컨텍스트를 16384 이상으로 올리라고 안내합니다. 클라우드 모델에는 영향이 없습니다. (#302)

- 콘텐츠 구간 자르기가 모델 서비스 오류로 실패해도 실패 기록에 HTTP 상태를 남깁니다. 소리가 없는 영상에서 화면으로도 쓸 만한 구간을 찾지 못하면, 영상에 소리가 없다고 바로 알려 주고 SRT 자막을 붙여 다시 가져오라고 안내합니다. (#305)

- 알리바바 클라우드 바이롄(阿里云百炼)의 Qwen3.5–3.8 하이브리드 사고 모델(예: qwen3.8-flash)을 쓸 때, 구간 자르기·포장·화면 판단 요청에서 기본 심층 사고를 꺼 대기 시간과 출력 토큰 사용을 줄입니다. 사고 모드만 지원하는 모델과 다른 서비스 제공자에는 영향이 없습니다. (#306)

- 자막을 자동 생성할 때 진행 막대가 전사된 오디오 길이에 맞춰 나아가며, 14%–16%에서 오래 멈추지 않습니다. 앱을 강제 종료하면 백그라운드 서비스와 트랜스코딩 프로세스도 함께 종료됩니다. Windows 제거 후 설치 폴더가 깨끗이 지워지며, 무인 제거에 `/DELETEAPPDATA`를 붙이면 「데이터 삭제(删除数据)」를 체크한 것과 같은 폴더를 지웁니다. (#307)

- 영상 생성 도중 앱을 강제 종료했고 일부 완성 영상이 이미 저장되었으면, 프로젝트에 원인 「서비스 재시작됨(服务已重启)」을 표시합니다. 저장된 완성 영상은 남고, 끝나지 않은 것은 카드에서 다시 시도할 수 있습니다. (#311)

- 익명 사용 통계를 켜면 앱이 기능 플래그를 가져오고, 끄면 가져오지 않습니다. (#308)

## [1.5.5] - 2026-10-06

- 공개 배포하지 않은 1.5.4의 모든 수정을 포함합니다(1.5.4 태그의 배포 빌드가 검수 게이트에 잘못 막혀 설치 파일이 만들어지지 않았음). 배포 빌드가 검수 태그를 읽는 문제도 고쳤습니다.

- 클라우드 전사가 실패하면 클라우드 쪽 원인과 설정 안내를 남기고, 로컬 Whisper가 설치되지 않았다고 잘못 알리지 않습니다. 기존 요청 상한은 그대로입니다.

- 완성 영상을 저장한 뒤 이번 표지 마무리를 계속 동기화해, 마지막 카드의 표지가 생성된 뒤 자동으로 표시되지 않던 문제를 고쳤습니다. 선택 사항인 표지가 실패하거나 서비스가 재시작되어도 이미 만든 영상은 남습니다.

- 게시 소개글의 CEO, CTO, CFO, COO나 "회사 책임자" 같은 직함 표현이 원본 자막에 근거가 없으면, 제목과 해시태그는 남기고 소개글은 생략해 근거 없는 신분이나 경력을 덧붙이지 않습니다. 모델 요청은 늘지 않습니다.

- 무음 컷 지점 검출이 Windows 로컬 인코딩과 FFmpeg 오류 출력 누락을 처리합니다. 선택 사항인 멈춤 검출이 실패해도 자막만으로 구간 선택을 마칠 수 있습니다.

- 제작 선호 설정과 조정안 팝업에서 드롭다운 메뉴가 가려져 마우스로 고를 수 없던 문제를 고쳤습니다.

- 개인정보 설정을 늦게 읽어 올 때 방금 바꾼 충돌 보고 스위치를 덮어쓰던 문제와, 설정 페이지를 떠난 뒤 옛 요청이 새 선택을 덮어쓰던 문제를 고쳤습니다.

- 인터뷰형 완성 영상의 핵심어 태그와 인물 이름표를 자막 영역 아래로 옮겨, 생성 자막이나 원본 영상 자막과 겹치지 않게 했습니다.

- 모델 목록의 로컬 캐시에 쓸 수 없을 때도 이미 받아 온 계정 모델 목록을 계속 돌려줍니다. 선택 사항인 캐시 고장 때문에 설정 페이지 새로 고침이 막히지 않습니다.
- Windows 설치 파일에 Microsoft C++ 런타임을 넣어, 옛 시스템 런타임 때문에 로컬 Whisper 전사가 충돌하던 문제를 고쳤습니다. 전사 병렬 수를 제한하고, 기존 모델 캐시로 다시 시도해도 옛 오류가 남던 문제를 고쳤습니다.
- 낮은 프레임 레이트 소스의 끝부분 프레임 추출 실패를 고쳤습니다. 자동 시각 제작이 읽기나 모델 오류를 만나면 분명히 실패로 표시하고 다시 시도를 제공하며, 몰래 자막 제작으로 바꾸지 않습니다.
- 설정에서 충돌 보고를 켠 뒤 백그라운드 오류에 실행 환경 태그가 빠지던 문제를 고쳐, 검수 알림과 실서비스 알림을 구분할 수 있게 했습니다.

- 로컬 영상 처리 시간 초과의 오류 분류를 바로잡아 모두 알 수 없는 오류로 기록되지 않게 했습니다. 렌더링이 실패해도 기존 완성 영상은 남고 다시 생성할 수 있습니다.

- 자동 시각 영상 생성이 끝나거나 실패하면 프로젝트 목록 상태를 동기화해, 게임 영상을 이미 내려받을 수 있는데도 첫 화면이 계속 "제작 중"으로 표시되던 문제를 고쳤습니다. 옛 프로젝트는 저장된 최종 상태로 복원하며 완성 영상과 원래 설정을 유지합니다.

- 사용 통계를 끄면 통계 SDK를 초기화하거나 원격 설정·기능 플래그를 요청하지 않습니다. 다시 켜면 통계가 정상으로 돌아옵니다.
- Windows 네이티브 포터블 Python 경로에 확장 접두사가 붙으면 내장 SenseVoice wheel을 쓰지 않던 문제를 고쳤습니다. macOS 포터블 런타임 인식과 설치 제한은 그대로입니다.

- 말소리가 없는 시각 하이라이트에서 자막을 쓸 수 없다고 잘못 알리지 않습니다. 인터뷰 자막 누락과 자막 복구에 대한 실제 안내는 그대로 남깁니다.
- Windows 데스크톱 프로그램에 필요한 Visual C++ 런타임을 포함했습니다. 실제 프로그램 의존성 검사를 새로 넣어, 개발 PC에 미리 깔린 구성 요소 때문에 깨끗한 PC에서 실행되지 않는 문제가 가려지지 않게 했습니다.
- 번역 포장에서 자막 줄이 빠지면 쓸 수 있는 번역문이나 원문을 남깁니다. 옛 빈 자막 초안을 다시 내보내면 원래 자막을 복원합니다. 화면은 실제 자막에 따라 이중 언어 여부와 품질 저하 상황을 보여 줍니다.
- 인터뷰 컷 지점이 자막에서 화자 전환을 알아보아 다음 질문의 첫머리가 딸려 들어가지 않게 합니다. 앞 문장과 몇 밀리초만 겹치는 자막은 무시하고, 제목은 자연스러운 구 단위로 줄을 바꿉니다.

- 브라우저 로그인 정보가 사용 중이거나 읽기를 거부당하면, 공개 영상은 브라우저 로그인 정보 없이 한 번 내려받기를 시도합니다. 그래도 로그인이 필요하면 브라우저를 닫고 다시 시도하라고 안내하며, 브라우저 데이터는 건드리지 않습니다.

- 표지 API 주소가 틀렸거나 연결 실패·시간 초과가 나면 로컬 레이아웃이나 프레임 캡처로 계속 진행합니다. 표지 교정 연결이 끊겨도 이미 만든 이미지는 남기며, 안내에는 요청 속 민감한 정보를 넣지 않습니다.
- 문구 다시 쓰기와 자막 번역의 텍스트 서비스 오류를 권한, 요청 제한, 시간 초과, 연결 실패로 구분해 모두 알 수 없는 오류로 묶지 않습니다.
- 그동안 정식 반영되지 않은 패치의 필수 수정을 모았습니다: 업그레이드 후 모델 설정 로딩, 요청 제한·네트워크 끊김 뒤 제한된 재시도와 복구, 데이터베이스 점유 복구, SenseVoice 준비와 설치 의존성, 완성 영상 카드의 세로 미리보기와 촘촘한 배치.
- 인용 카드와 슬라이드 양쪽 내용을 남기고, 바이롄 시각 모델 기능 정보를 채우며, 시각 이벤트 목록 형식을 지원합니다. 화면 인식을 끄면 자동 표지나 자막 판단을 통해 소스 화면을 보내지 않습니다.

- 배포 전에 두 플랫폼 내부 설치 파일 검수를 추가했습니다. 시나리오가 통과하지 못하거나 검수 커밋이 맞지 않으면 공개 후보 빌드를 막아, 연속 패치 번호로 내부 회귀 테스트를 대신하지 않게 합니다.

- 프로젝트 상태를 계속 저장할 수 없을 때 제작 작업이 대기나 진행 중에 멈춰 다시 시도할 수 없던 문제를 고쳤습니다. 기존 완성 영상은 남습니다.
- 프로젝트 상태 파일을 읽을 수 없게 된 뒤 분석·제작·표지 작업이 계속 진행 중으로 보이고 다시 시도할 수 없던 문제를 고쳤습니다. 읽기가 복구되면 실제 최종 상태를 저장하고 프로젝트 목록도 함께 복구하며, 완료된 완성 영상은 남깁니다.
- 내보내기 작업이 빨리 끝나거나 실패하면 완성 영상 카드가 결과를 놓쳐 계속 대기열로 표시되던 문제를 고쳤습니다.

## [1.5.3] - 2026-10-03

> **검수를 통과하지 못했습니다. 이 사전 배포판은 설치를 미뤄 주세요.** 프로젝트 상태 파일을 계속 쓸 수 없을 때 일부 제작 작업이 대기나 진행 중으로 계속 표시될 수 있습니다. 해당 수정은 아직 검수 중이며 이번 설치 파일에는 들어 있지 않습니다.

- 인터뷰형 세로 완성 영상이 인용 카드와 슬라이드 양쪽 글자를 잘라 내던 문제를 고쳤습니다.
- 바이롄 시각 모델에 기능 정보가 없어도 화면 분석을 제대로 쓸 수 있습니다. 알 수 없는 모델의 기능은 설정에서 확인할 수 있습니다.
- 화면 인식을 끄면 자동 표지 프레임 선택과 하드 자막 언어 판단이 더 이상 시각 서비스로 소스 화면을 보내지 않습니다.
- 시각 하이라이트 분석이 모델이 이벤트 목록을 바로 돌려주는 경우를 지원하며, 구간 경계와 잘못된 형식 검사는 그대로 유지합니다.

## [1.5.2] - 2026-10-03

- Windows에서 완성 영상 상태 파일이 잠깐 읽기 점유될 때 내보내기가 실패하던 문제를 고쳤습니다. 계속 쓸 수 없으면 원래 상태를 유지합니다.

- 빠른 시각 판단에서 프레임 추출이 실패하거나 시간 초과가 나면 자막 방식으로 계속하며, 원본 소스와 다시 시도 버튼은 남습니다.
- 콘텐츠 분석이 실패하면 구체적인 단계를 남깁니다. 모델 요청 제한, 네트워크 끊김, 시간 초과, 해석할 수 없는 응답에 각각 맞는 안내를 보여 주어, 모두 알 수 없는 오류로 표시되지 않게 합니다.

## [1.5.1] - 2026-10-02

- 일부 업그레이드 사용자의 AI 모델 설정이 계속 로딩되던 문제를 고쳤습니다. 잘못된 옛 표지 설정은 따로 수정하라고 알려 주고, 원래 설정은 남깁니다.
- 서비스가 계속 실패할 때 요청을 반복해서 다시 시도하던 문제를 고쳐, 실패 후 제때 끝내고 알려 줍니다.
- 옛 데이터베이스가 점유되어 있을 때 시작 단계의 선택 점검 때문에 연결이 실패하던 문제를 고쳤습니다.
- 자동 영상 생성이 실패하면 구체적인 오류 분류를 남겨, 문제를 빨리 발견하고 찾을 수 있게 했습니다.
- 손상된 AI 설정을 설정 페이지에서 고칠 수 있습니다. 유효한 연결은 남기고, 저장할 때 손상된 파일을 백업합니다.
- 손상된 설정을 저장된 것으로 잘못 알리지 않으며, 첫 화면에 서비스 연결 버튼을 다시 보여 줍니다.
- 원클릭 영상 생성을 시작하면 제작 진행 페이지에 머물며, 옛 가져오기 확인 페이지로 잘못 넘어가지 않습니다.
- 로컬 소스에 프로그램 출처가 없으면 게시 문구에 추측한 프로그램 이름이나 빈 출처 자리표시를 남기지 않습니다.
- 로컬 소스의 자동 해시태그는 자막에 나온 원래 단어만 써서, 모델이 근거 없는 인물·회사 이름을 덧붙이지 않게 합니다.
- 옛 Gemini, Grok, GLM 표지 서비스 마이그레이션에서 네이티브 이미지 생성 프로토콜과 서비스 주소를 유지합니다.
- 여러 영상을 동시에 만들 때 인물 인식 결과가 다른 영상에 섞여 화면 구도가 부정확해지던 문제를 고쳤습니다.
- SenseVoice 상태 갱신이 남은 임시 파일을 재사용하지 않으며, 손상된 상태 파일을 복구하고 다시 준비할 수 있습니다.
- SenseVoice 모델 준비가 남아 있는 읽기 전용 ready 임시 파일을 피해 갈 수 있고, 상태와 모델 준비 기록 읽기·쓰기가 동기화됩니다.
- SenseVoice에 필요한 네이티브 의존성을 데스크톱 설치 파일에 넣어, 처음 준비할 때 사용자 PC에서 컴파일을 요구하지 않습니다. 두 플랫폼 빌드에서 패키지 안 실제 설치와 전사를 검증합니다.
- 선별이 실패한 뒤에도 자동 영상 생성이 진행 중에 멈춰 있던 문제와, 필요할 때 생성하는 작업이 시작되지 않은 뒤 다시 시도할 수 없던 문제를 고쳤습니다.
- 자동 영상 생성 요약에 렌더링 실패 분류를 남깁니다. 일부만 성공해도 실패 원인을 기록하고, 다시 시도에 성공하면 옛 분류를 지웁니다.
- 자동 선별에서 수동 확인을 더 이상 요구하지 않습니다. 자동 제작이 실패하면 미완료 상태를 제대로 보여 줍니다.
- 자동 제작이 완성 영상을 만들기 전에 실패하면 다시 시도와 조정안 버튼을 제공합니다. 모델이나 자막 조건을 고친 뒤 이어서 할 수 있고, 복구 결과는 같은 흐름에 연결된 채 시도별로 중복을 없앱니다.
- 완성 영상을 동시에 다시 시도할 때 상태를 다시 확인해, 다른 요청이 이미 대기열에 넣었거나 실행 중이거나 끝낸 작업을 덮어쓰지 않습니다.
- 완성 영상 미리보기가 세로 화면 전체를 보여 주어, 가로 컨테이너가 제목과 자막을 잘라 내지 않습니다. 제목과 소개글을 표지 문구 영역에 모으고 별도 제작 태그를 없앴으며, 카드 아래 동작 버튼을 정렬했습니다. 좁은 창과 여덟 가지 화면 언어에서도 줄바꿈이 정상입니다.

## [1.5.0] - 2026-10-01

- CLI / MCP wheel에 인물 검출 ONNX와 MIT 라이선스를 채워 넣어 세로 구도 대체 동작을 고쳤습니다. CI가 설치 파일에서 실제 소스를 다시 검출하고 중국어 ASS 글꼴을 검사합니다. macOS에서 함께 배포한 글꼴 이름 매칭을 바로잡아 중국어 자막이 네모로 보이지 않게 했습니다.

### 추가
- **원클릭 영상 생성**: 영상 링크 하나를 붙여 넣고 올릴 플랫폼(더우인(抖音), 샤오훙수(小红书), TikTok, Reels, YouTube Shorts, 빌리빌리(B 站), YouTube)을 고르면, 올릴 만한 구간을 자동으로 골라 플랫폼마다 화면비·길이·포장에 맞춰 바로 게시 가능한 완성 영상을 만듭니다. 언제든 플랫폼 버전을 추가할 수 있고, 실패한 개별 영상은 다시 시도할 수 있습니다.
- **두 가지 포장 템플릿**: 더우인 / 샤오훙수는 「인터뷰형(访谈式)」(위쪽 두 줄 제목, 4:3 화자 창, 중영 이중 자막, 왼쪽 아래 이름표, 편집자 코멘트 태그)을, TikTok / Reels / Shorts는 「팟캐스트형(播客式)」(전체 화면 화자 추적, 단어별 강조 자막, 첫머리 hook 한 문장, 이름표)을 씁니다. 외국어 소스는 대상 플랫폼 언어로 자동 번역합니다. 원본에 자막이 있으면 화면 전체를 남기고 자막은 화면 아래에 둡니다.
- **내용 감정에 따라 스타일 변경**: 모델이 구간마다 감정(차분함, 진지함, 강한 주장, 진솔함, 가벼움)을 판단하고, 그에 따라 배색 7가지와 여러 자막 효과 중에서 고릅니다. 구간마다 스타일이 다르고, 같은 구간은 플랫폼마다 일관됩니다.
- **플랫폼마다 가장 좋은 10개를 먼저 생성**: 긴 영상에서 20–40개 구간을 고른 뒤 대상 플랫폼의 길이 조건으로 먼저 거르고, 점수가 가장 높은 10개를 자동으로 만듭니다. 나머지는 「후보 구간(备选片段)」으로 두었다가 「이것 생성(生成这条)」을 누르면 만들어, 시간과 모델 비용을 아낍니다.
- **완성 영상마다 게시 패키지 포함**: 대상 플랫폼에 맞춰 제목, 소개글, 해시태그를 써 둡니다(더우인은 후킹형, 샤오훙수는 노트형, 빌리빌리는 정보 충실형, TikTok / Reels / Shorts는 영어 문구). 플랫폼별 글자 수와 해시태그 수 제한을 따릅니다. 표지는 완성 영상이 끝난 뒤 자동으로 디자인합니다 — 화자 화면, 완성 영상과 같은 제목과 배색, 게스트 이름표를 넣고 플랫폼 비율(세로 9:16, 샤오훙수 3:4, 빌리빌리 16:10, YouTube 16:9)을 따릅니다. 완성 영상 카드에서 문구를 바로 고치고 복사하거나 「게시 패키지(发布包)」(영상 + 표지 + 문구)를 내보낼 수 있고, AI로 표지를 한 번에 다시 디자인할 수도 있습니다. 게시하러 갈 때 이 문구와 표지를 자동으로 가져갑니다.
- **새 엔딩 애니메이션**: 1.8초짜리 AutoClip 로고 애니메이션과 알림음을 세로·가로 한 벌씩 넣었고, 다른 비율은 자동으로 가운데 맞춤합니다.
- 세로 완성 영상이 화자에 맞춰 자동으로 구도를 잡아, 진행자와 게스트가 바뀌면 화면이 말하는 사람을 따라갑니다.
- 후원 파트너 88API를 추가했습니다: 8개 언어 README, 첫 화면과 설정 페이지 추천 버튼, 전용 API Key, 모델 탐색, 호환 표지와 Whisper 전사를 지원합니다. CLI / MCP에서는 `api88`을 씁니다.
- 모델 설정에 후원 파트너 「Infistar 무한성하(无限星河)」를 추가했습니다: API 주소가 미리 설정되어 있어 Key만 넣으면 계정에서 쓸 수 있는 모델을 자동으로 나열합니다. 설정 페이지에 전용 가입 링크($5 체험 크레딧 제공)와 연결 안내가 있습니다. CLI / MCP는 `--provider infistar`와 `INFISTAR_API_KEY`를 지원합니다.
- 설정 → AI 모델을 「AI 서비스 / 자막 전사 / 표지 / 고급」 네 부분으로 다시 정리했습니다: 서비스 하나를 고르고 Key를 넣으면 분석 모델이 자동으로 정해집니다. 화면 인식은 첫 설정 때 기본으로 켜지며, 게임 화면이나 말이 적은 콘텐츠에 알맞다고 표시합니다. 표지는 기본적으로 무료 자동 디자인이고, 이미지 생성 서비스와 모델을 직접 골라야 AI로 생성합니다. 1.4에서 업그레이드한 사용자: 1.4 첫 설정 때 자동으로 켜졌던 AI 표지는 자동 디자인으로 되돌립니다(이미 고른 모델은 남으며, 설정에서 「AI 생성」을 고르면 복원). 백그라운드에서 장당 자동 과금되지 않습니다. 제공자 그룹 안의 후원 파트너는 「추천」으로 바꿨습니다.
- 앱을 처음 열면 「AI 서비스 연결(连接 AI 服务)」 안내가 뜨고, 연결하지 않은 채 가져오면 먼저 연결하라고 알려 줍니다. 설정 페이지를 혼자 헤맬 필요가 없습니다.
- 첫 화면이 비어 있으면 「예제 프로젝트로 결과 보기(用示例项目看看效果)」를 제공합니다: 출처 링크가 달린 완료된 예제 프로젝트(Sam Altman 인터뷰 세 구간)를 한 번에 만들어, 바로 편집기에 들어가 렌더링·표지 생성·내보내기까지 전체 흐름을 체험할 수 있습니다.
- Studio 편집기: 자막을 완성 영상 전체에 통일되는 네 가지 스타일(미리보기 포함)로 바꿨습니다. 오프닝 문구는 선택 사항으로 낮추고 시각 썸네일로 고르게 했습니다. 플레이어가 스크롤을 따라 항상 보입니다. 미리보기 재생 막대를 완성 영상 자체의 타임라인으로 바꿨습니다.
- 세로 「꽉 찬 화면(满屏)」 구도에 장면별 자동 구도를 추가했습니다: 장면 전환을 먼저 알아본 뒤 말하는 사람에게 맞춥니다. 인용 카드, PPT처럼 인물이 없는 장면은 자동으로 전체 화면 + 흐린 배경으로 바꿔 양쪽이 잘리지 않습니다. 처음 쓸 때 약 45 MB의 인물 인식 구성 요소를 내려받아야 합니다. 장면마다 「인물에 맞춤 / 전체 화면」으로 따로 바꾸고 위치를 미세 조정할 수 있습니다.

### 개선
- 클라이언트에서 게시 패키지 저장, AI 표지 결과, 개별 다시 시도, 세로 레이아웃, 실제 엔딩에 대한 익명 통계를 채워 넣어 생성 실패와 품질 저하를 발견하기 쉽게 했습니다. 통계를 끄면 관찰을 멈춥니다.
- CLI / MCP에도 원클릭 영상 생성을 연결했습니다: 플랫폼별로 영상, 표지, 게시 문구, ZIP 게시 패키지를 만들고 진행 상황 조회를 지원하며, 버전을 1.5.0으로 통일했습니다.
- 세로 완성 영상에서 「플랫폼 기본값 / 인터뷰형(인물 창) / 팟캐스트형(꽉 찬 화면)」을 고를 수 있으며, 자막과 문구 언어는 계속 플랫폼을 따릅니다. 추가 플랫폼과 후보 구간도 이 선택을 이어받습니다.
- 설정 페이지에 「브랜드 엔딩 자동 추가」 스위치를 추가했으며 기본으로 켜져 있습니다. 자동 완성 영상을 고친 뒤 다시 내보내도 엔딩이 남습니다.
- **영상 생성 속도 대폭 향상**: 2시간짜리 인터뷰 하나를 링크에서 완성 영상까지 만드는 시간이 약 65분에서 7–8분(영상에 작성자 자막이 있을 때) 또는 약 30분(로컬 음성 인식이 필요할 때)으로 줄었습니다. 구간 고르기를 전체 글을 한 번에 읽는 방식으로 바꿔, 예전에는 모델 호출 수십 번에 30분 넘게 걸리던 것이 이제 1분 안에 끝납니다. 각 단계의 모델 호출을 병렬로 실행합니다. 영상에 작성자가 올린 자막이 있으면 그대로 쓰고 로컬 음성 인식을 하지 않습니다.
- **클라우드 음성 인식 속도 향상**: 클라우드 전사를 고르면 오디오를 나눠 병렬로 올려 인식합니다. 3시간 가까운 중국어 인터뷰 하나를 약 4분에 전사합니다(로컬 Whisper는 약 23분). 알리바바 클라우드 바이롄 연결에서 전용 API 주소를 입력할 수 있습니다.
- **표지가 더 선명하고 사람을 잘못 알아보지 않음**: 완성 영상에서 게스트가 가장 선명한 화면을 고르고(시각 모델이 있으면 어느 게스트인지 확인), 확인된 게스트에게만 이름표를 붙여 진행자를 게스트로 표시하지 않습니다. 긴 영어 제목은 자동으로 줄을 바꾸고 키웁니다. AI 표지는 모델이 사람 이름을 직접 쓰지 않게 하고 이름표는 우리가 덧씌웁니다. 생성 뒤 제목 글자를 대조해 틀리면 다시 시도하고, 그래도 틀리면 자동 디자인 표지를 남깁니다. 플랫폼 비율로 생성해 제목이 잘리거나 위아래 검은 띠가 생기지 않습니다. 완성 영상 카드에 표지 전체를 바로 보여 줍니다.
- **모델 비용 절감**: 2–3시간짜리 인터뷰 하나의 모델 비용이 약 ¥0.6에서 ¥0.1–0.2(qwen-plus 기준 추정)로 줄고, 모델 호출이 200번 가까이에서 30번 안팎으로 줄었습니다. 같은 언어 포장에서는 모델이 자막 전체를 되풀이하지 않습니다.
- **더 조용해짐**: 완성 영상에 PC 내장 하드웨어 인코더(macOS VideoToolbox, Windows NVENC / QSV / AMF)를 써서 CPU 사용량이 약 4분의 1로 줄고 팬이 더 이상 세게 돌지 않습니다. 하드웨어 인코딩을 쓸 수 없으면 자동으로 소프트웨어 인코딩으로 바꿉니다.
- **더 자연스러운 컷 지점**: 구간은 질문이나 주장의 첫 문장에서 시작해, 답변이 끝나고 화자가 뚜렷이 멈출 때 끝납니다. 원본 오디오의 실제 멈춤에서 잘라, 다음 말의 반 문장이나 진행자의 다음 질문이 딸려 들어가지 않습니다.
- 가져오기 확인 페이지에서 중복된 분석 방식 질문을 없애고, 컨트롤과 문구를 설정 페이지와 통일했습니다. 게시 페이지와 편집기의 「번인(烧录)」「제목 카드(标题卡)」 같은 용어를 쉬운 말로 바꿨고, 편집기와 내보내기 대화상자에 표지 버튼을 추가했으며, 게시 페이지는 기본으로 표지를 자동 생성합니다.

### 수정
- YouTube 긴 영상은 먼저 180초 이상인 완전한 구간을 거른 뒤 상위 10개를 골라, 점수 높은 짧은 구간에 밀려 후보로 빠진 채 계속 기다리는 일을 막았습니다. 실행할 작업이 없으면 분명히 종료하며, CLI / MCP가 rendering에 멈춰 있지 않습니다.
- 가로 화면의 긴 자막이 더 이상 화면 전체를 덮지 않습니다. 화면비마다 글자 크기에 따라 화면을 나눠 한 화면에 최대 두 줄을 넣고, 긴 자막의 가운데를 잘라 써도 앞부분 전체를 다시 재생하지 않습니다.
- 완성 영상 카드에는 「게시 문구 복사(复制发布文案)」만 남기고, 복사 내용에 제품 서명을 붙이지 않습니다. AI 표지 다시 디자인은 현재 플랫폼의 디자인 흐름을 쓰며, 여러 번 눌러도 중복 생성되지 않습니다.
- 게시 패키지와 데스크톱 다운로드를 조각별로 파일에 쓰도록 바꿔, 긴 영상을 메모리에 통째로 복사하지 않습니다. 다운로드가 실패하면 불완전한 파일을 지웁니다.
- 외국어 소스 원본에 영어 자막이 박혀 있어도 더우인 버전에는 중국어 자막을 붙입니다.
- 원본에 하드 자막이 이미 있으면 대상 플랫폼에 따라 자막 추가 여부를 판단합니다: 중국어 하드 자막 영상을 더우인에 올릴 때는 중국어 자막을 중복으로 넣지 않고, TikTok에 올릴 때는 영어를 넣습니다. 영어 하드 자막이 달린 외국어 인터뷰는 TikTok에 올릴 때 중복하지 않습니다. 가늘고 테두리 없는 하드 자막(빌리빌리 인터뷰에 흔함)도 알아봅니다.
- YouTube가 가끔 360p 화질만 줄 때 자동으로 방식을 바꿔 720p 이상으로 다시 내려받아, 흐릿한 완성 영상이 나오지 않습니다.
- TikTok / Reels / Shorts / YouTube 버전은 영어만 씁니다: 제목, 자막, 게시 문구, 표지에 중국어가 섞이지 않습니다. 원본에 자막이 없으면 반드시 영어 자막을 넣습니다. 원본에 중국어 자막이 박혀 있으면 영어 버전은 그 자막 띠를 흐리게 가리고 영어 자막을 넣으며, 평소처럼 화자를 따라 구도를 잡습니다. 방송사 로고와 PPT 글자를 원본 자막으로 잘못 알아보지 않습니다.
- 원클릭 영상 생성 프로젝트에 열리지 않는 원본 구간 카드 한 줄이 더 생기지 않습니다(이 구간들은 별도 영상 파일이 없어 미리보기와 다운로드가 모두 실패함). 원본 구간은 계속 「소스 구간(来源片段)」에 있어 새 완성 영상을 만드는 데 쓸 수 있습니다.
- 같은 언어 자막이 소리와 맞춰집니다. 영화풍 자막을 한 번에 2–5단어씩 보여 주도록 바꿔, 한 단어씩 튀지 않습니다.
- 제목에 Markdown 기호나 `&amp;` 같은 이스케이프 문자가 나오지 않습니다. 중국어 플랫폼에 일본어 제목이 나오지 않습니다. 포장이 가끔 규칙에 맞지 않으면 자동으로 한 번 다시 시도하며, 원래 자막으로 통째로 되돌리지 않습니다.
- 타임라인 다시 시도는 이번에 유효한 결과만 써서, 실패 뒤 지난번 후보를 잘못 쓰지 않습니다. 원시 응답 캐시를 이제 제대로 해석하며, 잘못된 캐시가 자동으로 모델 요청을 일으키지 않습니다.
- 스마트 가져오기 백그라운드 작업 제출이 실패하면 분명히 다시 시도할 수 있고, 기존 계획·초안·완성 영상은 남습니다. 계획 수정이 실패하면 선호 설정도 함께 복구합니다.
- 타임라인이 흔한 타임스탬프 형식을 지원합니다. 인접한 짧은 구간은 버리기 전에 합치기를 시도하며, 기존 길이 제한은 그대로입니다.
- 남겨 둔 옛 가져오기 컴포넌트가 더 많은 YouTube 공유 링크 형식을 지원합니다. 현재 Studio 입구에 링크 단독 회귀 테스트를 추가했습니다.
- Windows 덮어쓰기 설치 전에 옛 버전이 남긴 백엔드 프로세스를 끝내, 「쓰기 위해 파일을 열 수 없음 _asyncio.pyd(无法打开要写入的文件 _asyncio.pyd)」 오류가 더 나지 않습니다. 앱 내 업데이트는 백엔드를 먼저 멈추고 설치합니다.
- 링크 가져오기가 내장 ffmpeg를 다운로더에 넘겨, Windows에서 오디오·비디오 병합이 실패하지 않습니다. 다운로드 단계에서 실제 퍼센트를 보여 주어, 같은 진행률에 오래 멈춰 있지 않습니다.
- 테스트가 임시 데이터베이스를 써서 개발자 PC의 `data/autoclip.db`를 비우지 않습니다.

### 보안
- 로컬 백엔드는 AutoClip 자체 화면의 교차 출처 요청만 받아, 다른 웹 페이지가 설정의 API Key를 읽거나 가져오기·게시를 시작할 수 없습니다. 데스크톱판은 로컬이 아닌 Host를 거부해 DNS 리바인딩을 막습니다.
- 디버그 라우트는 기본으로 붙이지 않습니다(`AUTOCLIP_ENABLE_DEBUG_ROUTES=1`로 켬). `python -m backend.main`은 기본으로 127.0.0.1에서만 대기합니다.
- Docker에서 LAN IP나 사용자 지정 도메인으로 프런트엔드를 열 때는 `AUTOCLIP_ALLOWED_ORIGINS`에 프런트엔드 주소를 추가해야 합니다(쉼표로 구분).

## [1.4.0] - 2026-09-27

### 추가
- 게임 시각 분석: 직접 설정한 멀티모달 모델로, 확인한 뒤 녹화 화면 속 독립 이벤트를 알아보고 편집 가능한 하이라이트와 홍보 초안을 만듭니다.
- 두 가지 분석 경로: 저비용 자막 분석을 유지합니다. 옛 설정은 기본 자막 모드입니다. 모델 설정과 호출 권한을 분리했으며, 유료 시각 사전 선별은 명시적으로 켜야 합니다.
- 가져오기·확인·편집·내보내기 통합: 제작 유형을 빠르게 추천하고 수동 교정을 지원합니다. 확인하지 않은 가져오기는 복원할 수 있고, 확인한 뒤에야 정식으로 이해하고 편집합니다.
- 자막 하이라이트와 홍보 초안이 공용 편집기를 씁니다. 문자 템플릿 6종, 언어 설정, 후보 경계 조정, 내보내기 기록을 제공합니다.

### 개선과 수정
- 범위를 제한한 시각 스캔과 유효 후보 유지로, 하이라이트를 독립 이벤트별로 구성하며 최대 6구간입니다. 시간이 붙어 있다고 억지로 전체 영상으로 합치지 않습니다.
- 홍보 초안의 자동 화면비는 세로로 맞추고, 사용자가 직접 고른 것을 우선합니다. 원래 오디오 트랙을 유지하며 로컬 렌더링과 네이티브 저장을 지원합니다.
- 옛 프로젝트를 다시 분석할 때는 명시적으로 확인합니다. 텍스트 작업이 몰래 시각 API로 되돌아가지 않습니다. 내보내기 예약이 실패해도 복구할 수 있습니다.
- 포터블 Python 런타임 리소스 서명을 유지하고, 8개 언어 화면과 익명 비즈니스 통계를 통일했습니다.

### 검수 범위와 알려진 제한
- macOS Apple Silicon에서 후보 패키지 설치, 데이터가 있는 상태의 업그레이드/롤백, 네이티브 편집/내보내기/저장, 실제 파쿠르 샘플을 검증했습니다. 샘플 하나가 모든 게임의 품질을 대표하지는 않습니다. 결과물은 여전히 경계, 잘라내기, 문구를 사람이 확인해야 하며, 광고 성과는 보장하지 않습니다.
- Windows는 빌드 결과물을 제공하지만, 실제 설치·가져오기·저장은 아직 실기기 검수를 기다립니다.
- 이번 버전에는 CTA 애니메이션, 생성형 브랜드 엔딩 카드, 노래방식 / 단어별 자막이 없으며, 이후 별도로 개발합니다.
- 클라우드 시각 모델을 쓰면 샘플 화면과 필요한 텍스트를 보냅니다. 자막 경로는 관련 자막/문구를 보내며, 비용은 고른 서비스 제공자에 따라 다릅니다. 편집과 렌더링은 이 PC에서 합니다.
- macOS는 ad-hoc 서명이고 공증을 받지 않았습니다. Windows 설치 파일은 시스템 코드 서명을 하지 않았습니다. 업데이트 패키지 서명과 시스템 코드 서명은 서로 다른 방식입니다.

## [1.3.5] - 2026-09-26

### 개선
- 가져오기 실패의 모니터링 분류: 자막 없음, API Key 없음, 예상하지 못한 가져오기 장애를 서로 다른 예외 유형으로 나눠 보고합니다. Sentry의 fingerprint는 각각 `import-processing` / `missing-subtitle`, `import-processing` / `missing-key`이며, 예상하지 못한 장애는 여전히 `ImportProcessingError`로 기본 스택 묶음을 따릅니다. 로그에는 `kind=missing-subtitle`, `kind=missing-key` 또는 `kind=unexpected`가 붙습니다. 모니터링 분류만 개선하며, 가져오기 성공 여부나 자막 품질은 바뀌지 않습니다.

### 수정
- YouTube / 링크 가져오기 때 프로젝트 카드가 약 5%에서 멈추지 않습니다. 다운로드 진행률을 데이터베이스에 기록해 진행 막대가 목록의 실제 퍼센트를 따라갑니다. 모든 YouTube 다운로드나 Whisper 전사가 성공한다는 뜻은 아닙니다(Related #163 / #183)
- 클립 미리보기를 기본 video로 바꿨습니다. 재생 주소에 .mp4 확장자가 없으면 ReactPlayer가 플레이어를 붙이지 못해 팝업에 검은 바탕만 남았습니다. 새 클립은 H.264 / AAC로 변환하고 인덱스를 앞으로 옮겨 앱 안에서 화면이 디코딩됩니다. 이미 만들어진 예전 클립은 다시 인코딩하지 않으며, 디코딩할 수 없으면 미리보기에서 다운로드해 시스템 플레이어로 열라고 안내합니다(Related #175)
- DeepSeek 공식 API로 클립 분석을 할 때 사고 모드를 끄고 한 번의 출력 길이를 제한합니다. 사고 모드는 기본으로 켜져 있고 추론 내용이 출력 토큰으로 과금되어, 긴 자막은 보이는 답변보다 훨씬 비싸질 수 있습니다. 긴 영상은 여전히 약 30분 단위로 나눠 여러 번 호출합니다. 페이지를 새로고침해도 다시 과금되지 않고, 처리를 다시 시작할 때만 과금됩니다(Related #175)
- 타임라인이 비었을 때 모델 설정을 바꾸라고 잘못 안내하지 않습니다(Related #182)
- 로컬 가져오기에서 Whisper를 호출할 때 타임스탬프·문장부호·시간 제한 인자를 더 넘겨서 전사 시작 전에 실패하던 문제를 고쳤습니다. 설치되지 않았으면 여전히 「설정 → 전사」로 안내합니다
- Whisper가 빈 구간만 돌려주거나 지난번에 남은 자막 파일에 본문이 없을 때, 빈 파일을 전사 성공으로 처리하지 않습니다
- 로컬 가져오기에 쓸 수 있는 자막이 없으면 실패 설명이 「설정 → 전사」를 가리키며, 다시 가져올 때 .srt를 첨부할 수도 있습니다. 이미 실패해 「자막 파일이 없습니다」만 기록된 프로젝트도 열면 같은 안내가 보입니다(#186)
- 데스크톱에서 프로젝트 보기, 다운로드, 모음집 생성을 연달아 할 때 데이터베이스 연결이 가득 차서 목록과 상세가 열리지 않던 문제를 고쳤습니다(#175)
- 클립 제목에 중국어 등 영어가 아닌 문자가 있어도 응답 헤더를 인코딩하지 못해 미리보기와 다운로드가 실패하지 않습니다

## [1.3.4] - 2026-09-24

### 수정
- macOS 데스크톱에서 클립 생성 후 미리보기가 되고, 다운로드는 「다운로드」 폴더에 저장됩니다(#166 / #168)
- 원본 영상 처리 진행률 표시가 더 정확해졌습니다. 잘못된 필드를 읽어 약 5%에서 멈추지 않습니다. 실제 다운로드 실패는 여전히 로그를 봐야 합니다(Related #163 / #169)
- 가져오기 작업이 실패하면 Celery 결과가 FAILURE로 올바르게 기록됩니다(#20 / #170)
- 자막이 없거나 Whisper가 설치되지 않았을 때 실패 안내가 「설정 → 전사」를 가리킵니다(#165 계열 / #171)
- 쓸 수 있는 모델이 없거나 연결 테스트가 실패하면 API Key를 직접 준비해야 한다고 안내하고 「설정 → 모델」을 가리킵니다(Related #161/#162 / #174)

## [1.3.3] - 2026-09-23

### 수정
- Mac이 아닌 환경에서 Whisper를 설치할 때 「Apple Silicon만 지원」이라고 잘못 알리며 설치를 막지 않습니다(#145)
- 처리 완료 후 진행 팝업이 헛돌지 않고, 프로젝트 폴더를 찾지 못해도 상태 조회가 페이지 전체를 실패시키지 않습니다(#152)
- 분류 목록이 다 불러와지기 전에 가져오기 화면이 멈추지 않습니다(#153)
- 로컬 Whisper 전사가 실패하면 읽을 수 있는 안내를 보여 주고 앱은 계속 실행됩니다(#154)
- 업그레이드 후 프로젝트에 예전 상태나 유형 값이 남아 있으면 시작할 때 자동으로 고쳐 써서 프로젝트 목록이 열립니다(#155)
- 데스크톱에서 Whisper 모델을 내려받을 때 진행 막대가 콘솔에 써서 실패하던 문제를 고쳤습니다(#157)

## [1.3.2] - 2026-09-22

### 추가
- **해외 플랫폼에 게시(Upload-Post)**: 클립을 [Upload-Post](https://www.upload-post.com)로 TikTok / Instagram / YouTube Shorts / Facebook / LinkedIn / X / Threads / Pinterest / Bluesky 등에 한 번에 올릴 수 있으며,
  빌리빌리(B站) 투고와 나란히 둡니다. 먼저 프리셋대로 완성 영상을 렌더링하고(세로 플랫폼 기본 `shorts`) 비동기로 제출한 뒤 플랫폼별 결과를 확인합니다. 영상 처리는 여전히 모두 로컬에서 합니다.
  입구: `autoclip publish`, MCP `publish_clip` / `get_publish_status` / `list_publish_profiles`, API `/api/v1/publish/upload-post/*`.
  설정은 `UPLOAD_POST_API_KEY` / `UPLOAD_POST_USER`, `autoclip publish --api-key … --user … --save`, 또는 설정 페이지 「게시」에서 합니다.
  클립의 「게시 내보내기」에서 「해외 플랫폼에 올리기」를 할 수 있습니다. 연결된 플랫폼을 고르며, 기본은 먼저 비공개로 시험 게시합니다(`docs/PUBLISH_UPLOAD_POST.md`).
  게시 클라이언트를 현재 Upload-Post 문서와 OpenAPI에 맞춰 다시 썼습니다. 만료된 계정으로는 올리지 않고, Reddit은 당분간 보내지 않으며, 너무 긴 YouTube 제목은 따로 줄이고, 제출 후 10초마다 결과를 확인합니다. 잘못된 key로 실제 API를 호출하면 401이 돌아옵니다. 프로세스가 중단되어 제출되지 않은 작업은 계속 대기 중으로 남지 않고 실패로 표시됩니다.
  앱의 게시를 한 흐름으로 정리했습니다. 클립에서 게시를 열어 지금 올리거나 예약하고, 완성 영상의 화면비는 계정을 따릅니다. 프로젝트에서 기록을 보고 아직 나가지 않은 예약을 취소합니다. 기록은 월간 달력으로 바꿔 볼 수 있습니다. 「이번 주 배치」는 아직 올리지 않은 클립을 점수순으로 월·수·금 09:00에 채우며, 확인한 뒤에야 제출합니다.
  빌리빌리와 해외 계정은 같은 곳에서 설정하고 같은 페이지에서 고릅니다. 설정에 Cookie를 붙여 넣고 검증하면 게시 페이지에 빌리빌리가 나타납니다. 빌리빌리만 올리면 가로로 렌더링하고, 세로 계정과 함께 올리면 각각 렌더링합니다. 예약은 지금보다 두 시간 이후여야 하며, 아직 시간이 되지 않은 것은 취소할 수 있습니다. 더우인(抖音), 샤오훙수(小红书), 콰이서우(快手)는 여전히 투고 API가 없습니다.
- **자동 표지**: 설정 페이지 「표지」에서 OpenAI 호환, Seedream(훠산팡저우, 火山方舟) 또는 퉁이완샹(通义万相)을 설정할 수 있습니다. 게시 페이지에서 미리 보고 문구를 고치고 다시 생성할 수 있습니다. 빌리빌리 투고는 디자인 표지를 우선 쓰고, 이미지 생성이 실패했거나 생성하지 않았으면 프레임 캡처로 대신하며, 표지 실패가 투고를 막지 않습니다. Seedream 참조 프레임은 generations의 image 필드로 보내고, 검수는 더우바오(豆包) 비전으로 합니다.

### 개선
- **설정 「게시」에서 빌리빌리와 해외를 분리**: 빌리빌리 Cookie 입력과 저장을 맨 위에 두고 해외 키 뒤에 붙이지 않아, 들어오자마자 Cookie 붙여 넣을 곳을 못 찾는 일이 없습니다.
- **설정 페이지 모델 목록을 서비스 업체에 맞춤**: 드롭다운을 현재 자주 쓰는 모델로 바꾸고 내려간 gpt-4o, gemini-1.5, qwen-turbo 등을 뺐습니다. 퉁이(通义)는 `qwen3.8-max` / `qwen3.8-flash`가 앞에 오고, Gemini 기본값은 `gemini-3.8-flash`입니다(2.5는 예전 계정 대비용). 키를 입력하면 업체에서 최신 `/models`를 받아 내장 목록과 합치며, 받지 못하면 내장 목록을 보여 주고 새로고침할 수 있습니다.
- **DeepSeek / Seed / Kimi / GLM / Grok을 공식 API로 연결**: 설정 페이지에서 바로 고를 수 있고 더는 SiliconFlow(硅基流动)를 거치지 않습니다. DeepSeek 기본값은 `deepseek-flash`(V4.1), Seed는 훠산팡저우(火山方舟)를 쓰며 기본값은 `doubao-seed-2-1-lite-260915`입니다. SiliconFlow는 더는 별도 제공자로 나오지 않습니다(예전 설정은 읽을 수 있고, 설정 페이지를 열면 DeepSeek 공식으로 바뀝니다).
- **게시 사용 안내 입구**: 설정 「게시」, 클립 게시 페이지, 주간 예약 빈 화면에 「사용 안내」를 넣어 공식 사이트 `guides/publish/`를 엽니다. 구체적인 단계(Upload-Post 키, 빌리빌리 Application → Cookies 세 필드, 나만 보기 시험 게시)는 공식 사이트에 적어 두어, 단계를 바꿔도 클라이언트를 새로 낼 필요가 없습니다.
- **앱 안 업데이트 알림**: 데스크톱은 새 버전을 찾으면 백그라운드에서 내려받습니다. 상단 막대의 화살표는 언어·테마·설정이라는 상시 입구 묶음 바깥에 두고, 알림은 아이콘 아래로 펼쳐집니다. 「나중에」를 누르면 이번 알림만 닫히고 아이콘은 남습니다. 새 버전이 없으면 화살표가 나타나지 않습니다. 이미 최신이면 하루에 한 번 확인하고, 새 버전을 찾은 적이 있거나 확인이 실패했으면 다음에 열 때 다시 확인합니다. 알림의 설명은 그 버전의 변경 기록에서 가져옵니다.
- **페이슈(飞书) 표로 피드백을 모으지 않습니다.** 앱 안 피드백은 여덟 가지 화면 언어를 따릅니다. 보내기를 누를 때 익명 통계 스위치와 상관없이 장애는 GitHub Issue로, 아이디어와 기타는 Discussions로 갑니다. 이메일은 공개 글에 쓰지 않습니다.
- **앱 안 피드백 자동 수집.** 매시간 새 `feedback_submitted`를 GitHub에 기록하며, 같은 피드백 번호는 한 번만 기록합니다.
- **실제 비공개 시험 게시 스크립트**: `scripts/verify_live_publish.py`는 이 컴퓨터의 키로 Upload-Post 비공개 투고와 빌리빌리 나만 보기 투고를 한 번씩 하며, 작은 버전을 내기 전에 돌립니다. 키가 없으면 무엇이 빠졌는지 바로 알려 주고 성공한 척하지 않습니다.

### 수정
- 데이터베이스 정리 스크립트가 실패하면 종료 코드 1을 돌려줍니다. 예전에는 예외를 잡은 뒤에도 프로세스가 0으로 끝나 호출한 쪽이 정리가 성공한 줄 알았습니다.
- 게시 내보내기에서 ffmpeg가 실패하면 오류 문구를 한 글자로 잘랐고(`[-800]`), 출력이 비면 바로 `IndexError`가 났습니다. 슬라이스 `[-800:]`로 바꿨습니다

## [1.3.1] - 2026-09-21

### 개선
- **8개 언어 제품 화면과 공식 사이트**: 중국어·영어·일본어·한국어·스페인어·포르투갈어·러시아어·프랑스어로 주요 화면, 언어 선택, 양식 날짜 컴포넌트, 기본 트레이를 다룹니다. 시스템을 따르거나 직접 골라 저장할 수 있고, 바꿔도 편집 중인 내용이 초기화되지 않습니다. 공식 사이트도 8개 언어와 공유 가능한 언어 링크를 맞췄습니다.
- **8개 언어 저장소 첫 페이지**: 중국어·영어·일본어·한국어·스페인어·포르투갈어·러시아어·프랑스어 README로 다운로드 입구, 실제 화면 캡처, 사용 설명, 확인 가능한 성과 배지를 통일했고, 문서 일관성 검사를 추가했습니다.
- **연락처 간소화**: README에서 QQ, 페이슈(飞书), QR 코드를 빼고 이메일만 남겼습니다. 설치, FAQ, Docker, 기여 안내도 함께 정리했습니다.
- **익명 사용 통계 v2**: 가져오기·처리·내보내기·다운로드의 요청과 실제 결과를 구분하고, 버전과 실행 환경 표시를 더해 중복 집계를 막습니다. 통계를 끄면 관찰 대기 작업을 지우며, DOM 텍스트와 원본 오류 내용은 수집하지 않습니다.
- **충돌 진단**: 프런트엔드와 Python 오류 보고, 버전 표시, 프런트엔드 source maps를 붙였습니다. 보내기 전에 요청·로그·변수·오류 본문을 걸러 내며, 설정에서 끌 수 있습니다.
- **데스크톱 업데이트**: 수동 업데이트 확인과 시작 시 하루 한 번 확인을 추가했고, 확인하면 내려받아 설치합니다. 다음 버전부터 서명된 업데이트 패키지를 제공합니다. v1.3.0 사용자는 이번 버전을 먼저 직접 설치해야 합니다.

### 수정
- 웹 개발 미리보기가 통합 버전 설정에서 버전 번호를 읽어, 예전 기본값을 계속 보여 주지 않습니다.
- 수동 업데이트 확인 중 네트워크 오류가 나면 실패로 표시해 "이미 최신 버전입니다"라고 잘못 알리지 않습니다.
- 충돌 보고 스위치를 보내기 전에 다시 확인해, 백엔드에서 끄면 재시작 없이 이후 오류 이벤트를 막습니다.

## [1.3.0] - 2026-09-20

### 추가
- **`autoclip` 명령줄**: `autoclip run video.mp4 --provider ollama` 명령 한 줄로 영상을 만들고, `list / show / providers / doctor` 하위 명령과 스크립트·agent용 `--json`을 제공합니다. 데스크톱 앱과 데이터 폴더·SQLite를 같이 씁니다(`pip install -e .`; `docs/CLI_AND_MCP.md`)
- **MCP server**(`autoclip mcp`, stdio): `clip_video`, `start_clip_job` / `get_job_status`, `get_project`, `list_projects`, `list_providers`, `check_environment`를 Cursor / Claude에서 바로 호출할 수 있습니다. Agent skill `skills/autoclip/SKILL.md`
- **로컬 모델 프리셋 Ollama / LM Studio**: 설정 페이지 제공자 드롭다운에서 바로 고를 수 있고, 서버의 모델을 자동으로 나열하며 API Key가 필요 없습니다. Docker / CLI에서는 `LLM_PROVIDER=ollama`를 씁니다
- `GET /settings/local-presets`, `GET /settings/compatible-models?base_url=`; `POST /settings/test-api`가 `ollama` / `lmstudio`를 받습니다
- **완성 영상 품질 체계화**: 길이별 구간(짧음/중간/김)으로 프롬프트에 박혀 있던 90초 규칙을 덮어씁니다. 타임라인을 자막 경계에 맞추고 중복을 없앱니다. 점수 개수가 맞지 않아도 덩어리째 버리지 않고, 기준보다 낮으면 top-K를 최소로 남깁니다. 회귀 검사 입구는 `python -m backend.eval`
- **게시 내보내기**: 클립을 더우인/샤오훙수/Shorts 9:16 또는 빌리빌리 가로로 렌더링할 수 있습니다(자막 입히기 + 제목 카드). 입구: 상세 페이지 「내보내기」, `autoclip export`, MCP `export_clip`
- **Docker / 로컬 스크립트 모드에서 설정 페이지 사용 가능**: `GET/PUT /settings`, `/test-api`, `/current-provider`, `/compatible-models` 등 설정 엔드포인트가 더는 데스크톱 모드를 요구하지 않습니다. 웹 설정 페이지에서 LLM 제공자와 키를 데이터 폴더의 `settings.json`에 바로 저장하고, api와 worker가 자동으로 다시 불러옵니다. 첫 화면에 `.env`의 `LLM_PROVIDER` / `API_MODEL_NAME`을 그대로 보여 줍니다(#100)
- **실패는 실패답게**: LLM 미설정 / 자막 없음 또는 비어 있음 / 개요 추출이 모두 실패했거나 해석 불가 / 타임라인 비어 있음 / 점수를 통과한 구간 없음 / ffmpeg가 클립을 만들지 못함 —
  파이프라인은 모두 `failed`로 가며, 단계(SUBTITLE / ANALYZE / EXPORT)와 실행할 수 있는 안내 한 줄(어느 설정으로 갈지, 무엇을 설치할지)을 붙입니다. 더는 `Completed · 0 클립`
  이나 끝없는 `processing`이 나오지 않습니다. `ProjectResponse`에 `error_message`를 추가했으며(가장 최근 실패 작업에서 가져오고, CLI 경로는 `project_metadata.last_error`로 대신), 상세 페이지 / 프로젝트 카드 / 앱 안 피드백에 바로 보여 줍니다(#100 #11 #24)
- LLM 텍스트 덩어리 하나가 실패해도 계속 진행하고(긴 영상의 가끔 있는 시간 초과가 전체를 망치지 않음), 모두 실패했을 때만 오류를 냅니다
- **퉁이첸원(通义千问) 국제 사이트**(#45): 설정 페이지 퉁이첸원 카드에 「중국 사이트 / 국제 사이트」 스위치를 추가해 alibabacloud.com에서 발급한 Key를 바로 쓸 수 있습니다. Docker는 `DASHSCOPE_BASE_URL`을 씁니다. 국제 사이트는 OpenAI 호환 모드로 인스턴스별로 분리하며, 전역 SDK 주소는 바꾸지 않습니다
- **설정 페이지 「최저 점수 기준」이 실제로 적용됨**: 예전에는 API 프로세스 메모리만 바꾸고 파이프라인(worker / 로컬 스레드)은 계속 상수 0.7을 썼습니다. 이제 step3가 settings.json을 다시 불러와 읽으며, CLI `--min-score`가 여전히 우선합니다. `chunk_size` / `max_clips`도 settings에 들어가 이후 단계에서 쓸 수 있습니다
- 배포 도구: `scripts/bump_version.py`(네 곳의 버전 번호 통일 + CHANGELOG 넘기기, `--check`로 일치 검사), `scripts/release_notes.py`(CHANGELOG에서 Release 본문 생성). `RELEASE_CHECKLIST.md`를 주간 배포 흐름으로 다시 썼습니다

### 수정
- DashScope 제공자가 전체 API Key를 INFO 로그에 남기지 않습니다
- **로컬로 올린 프로젝트가 처리를 자동으로 시작하지 않던 문제**: `/projects/upload`에서 가져오기 작업을 시작하는 코드가 정의되지 않은 `db`를 참조해 `NameError`가 삼켜졌고, 프로젝트가 계속 pending에 머물러 사용자가 「처리 시작」을 직접 눌러야 했습니다(2026-05 `593cc62b`부터)
- **데스크톱 모드에서 여러 스레드가 SQLite에 쓰며 서로 롤백하던 문제**: 파일형 SQLite가 예전에는 `StaticPool`(프로세스 전체에 연결 하나)을 써서, 가져오기 스레드가 끝날 때의 ROLLBACK이 파이프라인 스레드가 막 쓴 Task 행을 지웠습니다(`ObjectDeletedError`, 작업이 갑자기 사라지고 진행이 멈춤). 기본 연결 풀 + WAL로 바꾸고, `StaticPool`은 `:memory:`에만 남겼습니다
- 데스크톱 모드에서 Celery 작업 안의 `self.update_state()`가 더는 Redis 결과 백엔드에 연결하지 않습니다(바로 ConnectionRefused가 나서 가져오기 작업이 죽었음)
- **브라우저 「이 페이지 번역」을 켠 채 제공자를 바꾸거나 모델 이름을 입력하면 페이지 전체가 멈추던 문제**(#100): Chrome / Edge 번역이 텍스트 노드를 `<font>`로 바꿔 React 업데이트 때 `removeChild NotFoundError`가 났습니다. 이제 마운트 전에 `removeChild` / `insertBefore`를 보호해, 노드가 외부 스크립트로 옮겨졌으면 멈추지 않고 건너뜁니다. 오류 경계 페이지가 이 상황을 알아채면 중국어·영어로 번역을 끄라고 안내합니다
- 오류 경계 대체 페이지를 `DESIGN.md`에 맞춰 다시 만들었습니다(보라색 그라데이션과 AntD `Result`를 빼고 단색 카드 + `Btn` 기본 요소). 「홈으로 돌아가기」가 HashRouter에서 실제로 홈으로 돌아갑니다
- macOS에서 시스템 프록시(Clash 등)를 켜 두면 로컬 Ollama / LM Studio 요청이 프록시로 가서 502가 나던 문제: localhost / 내부망 주소에는 프록시 환경 변수를 읽지 않습니다
- 설정 페이지 첫 화면에서 가끔 현재 모델을 요청하지 않던 문제(`apiConfig.notifyListeners` 순회 중 listener가 스스로를 지움)
- 로컬 프리셋에서 클라우드 제공자로 돌아갈 때 `qwen2.5:7b` 같은 로컬 모델 이름이 남지 않습니다

## [1.2.1] - 2026-09-06

> 긴급 수정판: README가 권하는 `docker compose` 경로와 로컬 스크립트 경로가 실제로 전체 처리를 한 번 끝까지 돌도록 했습니다(issue #88과 그 뒤로 이어진 중복 issue들).

### 추가
- **OpenAI 호환 API의 사용자 지정 `base_url`**: 설정 페이지 OpenAI 제공자에 「API 주소」를 추가해 즈푸(智谱) / DeepSeek / OpenRouter / 로컬 Ollama, vLLM, LM Studio 등에 연결할 수 있습니다. 직접 띄운 서비스는 key를 비워도 됩니다(#72 #57, #78 대체)
- **Windows x64 설치 파일**(첫 버전, NSIS, 사용자별 설치): `scripts/build_windows_x64.sh` + `desktop-build.yml` Windows job. macOS와 `scripts/lib/desktop_build_common.sh`를 같이 씁니다(#73)
- Docker / 스크립트 모드에서 환경 변수로 LLM 설정 가능: `LLM_PROVIDER`, `API_MODEL_NAME`, `OPENAI_BASE_URL`, `API_{DASHSCOPE,OPENAI,GEMINI,SILICONFLOW}_API_KEY`. compose가 api와 worker에 넘기며, CI docker-smoke가 적용 여부를 검사합니다
- `requirements.txt`의 직접 의존성을 모두 버전 고정했습니다(CI / Docker 실제 설치와 일치, 3.11과 포터블 3.13 모두 해석 가능)

### 수정
- **설정 페이지에서 고른 LLM 제공자가 저장된 적이 없던 문제**: `api_provider` / `api_base_url`을 이제 실제로 `settings.json`에 쓰고 파이프라인이 읽습니다. `/settings/current-provider`가 더는 퉁이첸원(通义千问)만 돌려주지 않습니다. 설정을 저장하면 API 프로세스와 Celery worker가 파일 mtime을 보고 자동으로 다시 불러오므로 재시작할 필요가 없습니다
- 모델 선택 상자(`mode="tags"`)에 직접 입력하면 배열을 백엔드로 보내 저장이 실패하던 문제를 문자열로 통일해 고쳤습니다
- Docker 이미지를 빌드할 수 없던 문제: `.dockerignore`가 `docker-entrypoint.sh` / `docker-dev-entrypoint.sh`를 잘못 제외했습니다(#1 #4 #9 #47 #50 #88)
- Windows에서 클론한 뒤 컨테이너가 시작되지 않던 문제: `.gitattributes`를 추가해 셸 스크립트 줄 끝을 LF로 강제합니다(#73 #88)
- Docker에서 어떤 작업도 실행되지 않던 문제: compose / dev compose의 Celery worker가 `-Q`를 지정하지 않아 기본 큐만 듣고 있었습니다. 이제 `celery,processing,video,notification,upload`를 처리합니다. 로컬 스크립트 `start_autoclip.sh`에도 `celery`와 `video` 큐를 함께 보탰습니다(#88)
- Docker에서 프로젝트를 제출하자마자 실패로 표시되던 문제: `task_submission_utils`에서 진단용일 뿐인 `redis.Redis(host='localhost')`가 `try` 안에 있다가 예외를 위로 던졌습니다. `REDIS_URL`을 쓰고 실패하면 warning만 남기도록 바꿨습니다(#88)
- 작성자 컴퓨터 밖에서 YouTube 해석이 500이 나던 문제: `youtube.py`에 하드코딩된 `/Users/zhoukk/...` yt-dlp 경로와 `cwd`를 `sys.executable -m yt_dlp` + 데이터 폴더로 바꿨습니다. `fix_project_thumbnails.py`와 설정 페이지의 하드코딩 경로도 함께 정리했습니다(#88)
- LLM 점수 단계가 list 입력을 JSON으로 직렬화하지 않던 문제(`_build_full_input`)(#53)
- 한 번에 자막 언어 5개를 요청해 YouTube 429가 나던 문제: 기본값을 `zh-Hans,zh,en`으로 바꿨고 `AUTOCLIP_YT_SUBTITLE_LANGS`로 덮어쓸 수 있습니다(#88)

### 개선
- Docker 기본 이미지 `python:3.9-slim` → `python:3.11-slim`(현재 yt-dlp는 3.9를 지원하지 않으며, 3.9에서는 360p만 받을 수 있음)
- `docker-compose.yml`의 서비스 네 개가 `autoclip:local` 이미지를 같이 써서 한 번만 빌드하면 됩니다
- CI에 `docker-smoke` job 추가: 이미지 빌드, redis + api + worker 실행, 상태 검사, yt-dlp 사용 가능 여부, REDIS_URL 연결, worker가 모든 라우팅 큐를 듣는지 확인합니다
- 데스크톱 셸이 백엔드를 시작할 때 `AUTOCLIP_APP_VERSION`을 넣어, 백엔드 `/settings`가 더는 `1.0.0`만 돌려주지 않습니다
- 데스크톱 셸이 플랫폼별로 데이터 폴더 `AUTOCLIP_APP_DIR`를 정합니다(macOS 경로는 그대로, Windows는 `%APPDATA%\AutoClip`). Windows에서는 `PYTHONUTF8=1`을 강제하고 콘솔 창을 띄우지 않습니다
- `src-tauri/Cargo.toml` 버전을 `tauri.conf.json`과 맞췄습니다
- `desktop-build.yml`을 macOS + Windows 병렬 빌드로 바꾸고 `release` job이 결과물을 모읍니다. 한 플랫폼이 실패해도 다른 플랫폼 업로드를 막지 않습니다

### 제거
- 아무 데서도 참조하지 않는 `backend/api/v1/youtube_improved.py`를 지웠습니다

## [1.2.0] - 2026-06-03

> 제품 분석을 붙여 이후 계정 / 상용화를 위한 데이터 기반을 다집니다.

### 추가
- PostHog 익명 제품 분석 연결: 설치/시작/업데이트, 소재 가져오기, 완성 영상 내보내기, 흐름 실패, API key 설정 등 주요 이벤트를 다루며, 모든 이벤트에 앱 버전/시스템/아키텍처 등 전역 속성이 자동으로 붙습니다
- 설정 페이지에 「개인정보와 데이터」 스위치를 추가해 언제든 익명 사용 통계를 끌 수 있습니다(끄면 바로 보고를 멈추고, 재시작해도 유지됨)
- 이벤트 수집 체계 문서 `docs/ANALYTICS.md`와 중국어·영어 개인정보 처리방침 `docs/PRIVACY.md` / `docs/PRIVACY.en.md` 추가

### 지난 누적분(1.0.0 이후 차례로 들어갔지만 따로 기록하지 않았던 것)
- 영상 제목 편집, 빌리빌리 여러 계정 관리와 계정 상태 모니터링, 끌어서 순서 바꾸기, 영상 분류, Docker 관리 스크립트

## [1.1.0] - 2026-05-31

> macOS 데스크톱 클라이언트를 실제로 설치하고 쓰고 영상을 만들 수 있게 했습니다.

### 추가
- 🖥️ 데스크톱 클라이언트 의존성 없는 설치: 포터블 Python 런타임 + 정적 ffmpeg/ffprobe를 내장해 사용자가 Python/ffmpeg를 미리 설치할 필요가 없습니다
- 🗣️ 로컬 자막 전사(필요할 때 설치): 자막 없는 영상은 「설정 → 음성 전사」에서 faster-whisper를 한 번에 설치하고 모델을 고를 수 있습니다

### 수정
- 데스크톱 앱 시작 시 검은 화면 수정(프런트엔드 vendor chunk 로딩 순서 때문에 React가 마운트되지 않았음)
- 프로젝트 목록이 계속 「불러오는 중」이던 문제 수정(런타임에 pytz 등 의존성이 없어 API가 500)
- 가져오기/재시도 때 「재시도 실패 / 재시도를 시작했습니다」 알림이 끝없이 뜨던 반복 수정
- 처리가 0% 「초기화 중」에서 계속 멈추던 문제 수정(데스크톱 모드 파이프라인을 로컬 실행으로 바꿔 더는 Redis에 의존하지 않음)
- 컴퓨터를 바꾼 뒤 영상을 처리할 수 없던 문제 수정(내장 ffmpeg를 정적 자체 포함 버전으로 바꾸고 백엔드에 올바르게 연결)

### 개선
- AI 제공자 Gemini를 공식 새 `google-genai` SDK로 옮겼습니다
- CI 데스크톱 빌드를 검증된 흐름 하나로 통일했습니다(python-build-standalone)
- 저장소 정리: 오래된 스크립트와 일회성 문서를 대거 지우고 프로젝트 구조를 정리했습니다

## [1.0.0] - 2024-01-15

### 추가
- 🎬 YouTube 영상 다운로드 지원
- 🎬 빌리빌리 영상 다운로드 지원
- 🎬 로컬 파일 업로드 지원
- 🤖 AI 스마트 영상 분석
- ✂️ 자동 영상 클립
- 📚 스마트 모음집 생성
- 🎨 현대적인 Web 화면
- 🚀 비동기 작업 처리
- 📊 실시간 진행 모니터링
- 🔐 빌리빌리 계정 관리
- 📱 반응형 디자인
- 🛠️ 원클릭 시작 스크립트

### 기술 특성
- FastAPI 백엔드 프레임워크
- React + TypeScript 프런트엔드
- Celery 비동기 작업 큐
- Redis 메시지 브로커
- SQLite 데이터베이스
- WebSocket 실시간 통신
- 퉁이첸원(通义千问) AI 연동

## [0.9.0] - 2024-01-01

### 추가
- 기본 프로젝트 구조
- 핵심 API
- 기본 프런트엔드 화면
- 영상 처리 파이프라인
- AI 분석 서비스

### 기술 스택
- Python 3.8+
- React 18
- FastAPI
- Celery
- Redis
- SQLite

---

## 버전 안내

### 버전 번호 형식

시맨틱 버전 관리(SemVer)를 씁니다:

- **주 버전**: 호환되지 않는 API 변경
- **부 버전**: 하위 호환되는 기능 추가
- **수정 버전**: 하위 호환되는 문제 수정

### 변경 유형

- **추가**: 새 기능
- **개선**: 기존 기능 개선
- **수정**: 버그 수정
- **제거**: 없앤 기능
- **보안**: 보안 관련 수정

### 링크

- [Unreleased]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.8...HEAD
- [1.7.8]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.7...v1.7.8
- [1.7.7]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.6...v1.7.7
- [1.7.6]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.5...v1.7.6
- [1.7.5]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.4...v1.7.5
- [1.7.4]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.3...v1.7.4
- [1.7.3]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.2...v1.7.3
- [1.7.2]: https://github.com/zhouxiaoka/autoclip/compare/v1.7.1...v1.7.2
- [1.7.1]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.9...v1.7.1
- [1.6.9]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.8...v1.6.9
- [1.6.8]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.6...v1.6.8
- [1.6.6]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.5...v1.6.6
- [1.6.5]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.4...v1.6.5
- [1.6.4]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.3...v1.6.4
- [1.6.3]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.2...v1.6.3
- [1.6.2]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.1...v1.6.2
- [1.6.1]: https://github.com/zhouxiaoka/autoclip/compare/v1.6.0...v1.6.1
- [1.6.0]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.9...v1.6.0
- [1.5.9]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.8...v1.5.9
- [1.5.8]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.7...v1.5.8
- [1.5.7]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.6...v1.5.7
- [1.5.6]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.3...v1.5.6
- [1.5.3]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.2...v1.5.3
- [1.5.2]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.1...v1.5.2
- [1.5.1]: https://github.com/zhouxiaoka/autoclip/compare/v1.5.0...v1.5.1
- [1.5.0]: https://github.com/zhouxiaoka/autoclip/compare/v1.4.0...v1.5.0
- [1.4.0]: https://github.com/zhouxiaoka/autoclip/compare/v1.3.5...v1.4.0
- [1.3.5]: https://github.com/zhouxiaoka/autoclip/compare/v1.3.4...v1.3.5
- [1.3.4]: https://github.com/zhouxiaoka/autoclip/compare/v1.3.3...v1.3.4
- [1.3.3]: https://github.com/zhouxiaoka/autoclip/compare/v1.3.2...v1.3.3
- [1.3.2]: https://github.com/zhouxiaoka/autoclip/compare/v1.3.1...v1.3.2
- [1.3.1]: https://github.com/zhouxiaoka/autoclip/compare/v1.3.0...v1.3.1
- [1.3.0]: https://github.com/zhouxiaoka/autoclip/compare/v1.2.1...v1.3.0
- [1.2.1]: https://github.com/zhouxiaoka/autoclip/compare/v1.2.0...v1.2.1
- [1.2.0]: https://github.com/zhouxiaoka/autoclip/releases/tag/v1.2.0
- [1.1.0]: https://github.com/zhouxiaoka/autoclip/releases/tag/v1.1.0
- [1.0.0]: https://github.com/zhouxiaoka/autoclip/releases/tag/v1.0.0
