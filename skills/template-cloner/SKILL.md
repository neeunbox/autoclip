---
name: template-cloner
description: >-
  인기 클립 참고 영상(.mp4/.mov), 샤오훙수(小红书)/더우인(抖音) 캡처 몇 장, 또는 스타일 요구 설명을
  거꾸로 분해해 AutoClip TemplateSpec v2 규약에 맞는 동적 완성 영상 템플릿 패키지로 복제하고,
  보안·규약 검증, 이 PC의 AutoClip에 한 번에 바로 설치, 또는 GitHub Releases catalog.json으로 패키징·배포까지 마칩니다.
  사용자가「이 영상 스타일 복제해 줘」「이 클립 템플릿 뜯어 봐」「샤오훙수/인터뷰 스타일 비슷한 완성 영상 템플릿 만들어 줘」라고 할 때 씁니다.
---

# AutoClip Template Cloner: 참고 영상 → 바로 업데이트되는 완성 영상 템플릿

아무 인기 클립 스타일(샤오훙수 기술 인터뷰, 팟캐스트 명언, 거리 빠른 편집, 2개 국어 강연 등)이든 **결정적이고, 오프라인에서 안전하며, 바로 업데이트되는** AutoClip 템플릿 패키지로 거꾸로 복원합니다. AutoClip 소스를 고치거나 새 버전을 낼 필요가 없습니다.

템플릿을 쓰기 전에 먼저 [references/spec-v2-cheatsheet.md](references/spec-v2-cheatsheet.md)의 `TemplateSpec v2` 필드와 `window.setData` 데이터 구조를 빠르게 훑어보세요.

---

## 작업 흐름(5단계 순환)

### 1단계: 참고 프레임과 메타 정보 추출

사용자가 로컬 참고 영상이나 캡처를 주면, 먼저 프레임 추출 분석 스크립트를 실행합니다:

```bash
python scripts/template_cloner.py extract-ref /path/to/reference.mp4 --out /tmp/ref_work --frames 6
```

사용자가 캡처 여러 장을 보냈다면:

```bash
python scripts/template_cloner.py extract-ref /path/to/shot1.png /path/to/shot2.png --out /tmp/ref_work
```

이미지 보기 도구로 출력된 `contact_sheet.jpg`(또는 각 `frame_*.jpg`)와 `reference_brief.json`을 읽습니다.

### 2단계: 7가지 차원으로 시각 문법 분해

느낌대로 스타일을 쓰지 말고, 참고 화면의 시각 문법을 항목별로 AutoClip의 선언형 규약에 대응시킵니다:

1. **캔버스와 구도(`base.framing` / `head_zone` / `zoom`)**: 전체 화면 인물(`full_face`), 액자 창(`window`), 정사각형(`square`) 중 무엇인가? 카메라가 천천히 다가가는지(`creep`), 박자에 맞춰 점프 컷하는지(`step` + `step_window: true`)?
2. **색 보정과 아래쪽 어둡게 하기(`base.grade` / `base.scrim`)**: 차가운 톤, 따뜻한 필름, 고대비 중 무엇인가? 아래쪽 자막 영역에 그라데이션 어둡게 하기가 필요한가(`base.scrim`으로 선언하며 FFmpeg가 한 프레임을 반복 합성함. CSS로 넓은 영역을 흐리게 하지 말 것).
3. **진행 막대(`base.progress_bar`)**: 아래쪽/가장자리 진행 막대가 있는가? `progress_bar`로 높이(짝수 픽셀), 여백, 색, 투명도를 선언하며, FFmpeg가 영상 시계에 맞춰 움직이므로 프레임마다 PNG를 다시 그리지 않습니다.
4. **자막 배치와 페이지 나누기(`caption_layout`)**: 글자 크기(`font_px`), 좌우 여백(`inset_px`), 짧은 화면 단위 문장 나누기(`grouped_screen`) 또는 문장별(`phrase` / `sentence`), 중국어·영어 2개 국어 정렬 방식(`synced` / `per_cue` / `sentence_screens`).
5. **키워드 강조와 색 체계(`style.css` + `template.js`)**: 주 자막 색, 강조어 하이라이트 색(`seg.hl` / `seg.key`), 외곽선/그림자/캡슐 바탕색, 영어 자막 계층.
6. **보조 포장 요소(`overlay.slots` & `fields.optional`)**: 위쪽 `kicker` 태그, 화자 명함(`speakers`), 숫자 팝업 카드(`numbers`), 용어 설명 카드(`gloss`). 완성 영상에는 기본적으로 표지 큰 제목을 새기지 않습니다(`paint_fill`이 `title_lines`를 비움).
7. **플랫폼 안전 영역과 얼굴 피하기 철칙(`overlay.safe_area`)**: 샤오훙수(`xiaohongshu`), 더우인(`douyin`), TikTok(`tiktok`) 등에서 말 자막이 반드시 **얼굴 피하기 안전 영역**(`y: 1220..1520` 또는 머리 위 `y: 160..320`) 안에 들어가게 합니다. 선명한 얼굴 위에 큰 글자를 바로 덮는 것은 **엄격히 금지**합니다. FFmpeg 타임라인 흐림(`base.grade: "gblur=sigma=14:enable='lt(t,1.35)'"`)이나 전체 화면 단색 리듬 삽입 카드와 함께 쓸 때만 잠깐 가운데에 거대한 제목을 둘 수 있습니다.
8. **3층 로컬 ONNX 인물 심도(`1.6.3+` 선택,「큰 글자가 인물 뒤로 지나감」(「大字穿人像背后」))**:
   - `template.yaml`에 `base.subject_layer: true`, `overlay.back_entry: back.html`, `meta.min_app_version: "1.6.3"`을 선언합니다.
   - `back.html` + `back.js`는 인물 머리·어깨 **뒤**에 렌더링합니다(머리선 심도 띠 `y=505..535`에 두어 위쪽 75%~80%는 선명하게 읽히고 아래쪽은 머리카락에 자연스럽게 가려지게 하길 권함). 또한 반드시 **말하는 문장마다 동적으로 등장 → 머무름 → 사라짐**이 되어야 하며, 고정된 글자로 계속 두지 않습니다.
   - `index.html` + `template.js`는 인물 **앞쪽** 안전 영역의 자막과 태그를 렌더링합니다.
9. **포장 엔진 v2: 브랜드 변수 & `ACMotion` 기본 동작 효과 라이브러리(`1.6.4+` 권장)**:
   - `template.yaml` 최상위에 `variables:`를 선언하면(`kind: color | number | boolean | select` 지원, 예: `accent_color`, `font_scale` (`S/M/L`), `depth_enabled`), 사용자가 템플릿을 고른 뒤 한 줄 도구 막대에서 색 바꾸기/글자 크기 조정/심도 켜고 끄기를 실시간으로 할 수 있고, 렌더링 전에 엔진이 `fill.vars`를 자동으로 넣습니다.
   - 공용 SDK `./ac-template-sdk.js`에는 `window.ACMotion` 기본 동작 효과 모음(`springPop` / `blurIn` / `clipWipe` / `kineticSlam` / `staggerIndex` / `chunkCaption` / `safeBands` / `renderVignette` / `renderGrain` / `getVar`)과, GSAP 템플릿용 `ACMotion.bindTimeline(tl)` 결정적 일시 정지 타임라인 연결(`motion_runtime: gsap`)이 들어 있습니다.
   - `.zip` 템플릿 패키지 표준 주고받기를 지원합니다. 사용자는 AutoClip 데스크톱 템플릿 막대에서「템플릿 패키지 가져오기」(「导入模板包」)를 눌러 `.zip`을 가져오거나, 설치된 템플릿에서「내보내기」(「导出」)를 눌러 다른 사람과 나눌 수 있습니다.

### 3단계: 뼈대를 만들고 템플릿 작성

먼저 템플릿 공장으로 표준 뼈대 폴더를 만듭니다(slug는 소문자, 숫자, 밑줄, 하이픈만 허용, 2–32자):

```bash
python scripts/template_factory.py scaffold <slug> \
  --name-zh "중국어 스타일 이름" \
  --name-en "English Style Name" \
  --desc-zh "중국어 한 줄 사용 장면" \
  --desc-en "One-line English description" \
  --out ./custom_templates
```

그다음 2단계 분해 결과에 따라 생성된 파일 4개를 고칩니다(뼈대에는 공용 SDK `./ac-template-sdk.js`가 이미 들어 있어 `ACTemplate.momentAt / moments / zhHtml / enText / activeGloss / occupiedRects / labels`를 바로 부를 수 있음):
- `template.yaml`: `caption_layout`, `base.scrim`, `base.progress_bar`, `base.grade`, `meta`를 선언(3D 심도 템플릿은 `base.subject_layer: true`와 `overlay.back_entry: back.html` 추가)
- `index.html`: 투명 배경 `1080×1920` 무대, 로컬 `./style.css`와 `./template.js`만 참조(OFL 오픈 소스 `.ttf` 글꼴을 `./fonts/`에 함께 넣을 수 있음)
- `style.css`: 엄격히 결정적인 스타일(**`@keyframes`, `animation:`, 외부 `http(s)://` 글꼴/이미지 금지**)
- `template.js`(와 선택 사항 `back.js`): 반드시 `window.setData(fill)`, `window.renderFrame(seconds)`, `window.occupiedRects()`를 노출해야 함(**`Math.random`, `Date.now`, `performance.now`, `fetch(`, `XMLHttpRequest`, `WebSocket` 금지**):
  - **빈 프레임 대비**: `renderFrame(seconds)`는 자막이 없는 조용한 프레임에서도 빈 문자열이 아닌 값을 돌려줘야 합니다(예: `return capD || 'IDLE'`). 그렇지 않으면 수집기가 화면 캡처 실패로 판단합니다.
  - **타임라인 필드**: `ACTemplate.moments(state)`가 돌려주는 각 cue의 시작·끝 시간 필드는 `t0` / `t1`입니다(`start` / `end`도 호환).
  - **SVG 글꼴 따옴표**: SVG 문자열 안에 `font-family` 속성을 쓸 때 안쪽 글꼴 이름은 작은따옴표를 씁니다(예: `var SANS = "'ACSpace', Inter, sans-serif"`). 큰따옴표가 겹치면 XML이 조용히 기본 세리프 글꼴로 돌아갑니다.

### 4단계: 자동 검증 후 이 PC의 AutoClip에 바로 설치

```bash
python scripts/template_factory.py verify ./custom_templates/<slug>
python scripts/template_cloner.py install-local ./custom_templates/<slug>
```

설치가 끝나면 템플릿이 `<AUTOCLIP_DATA_DIR>/templates/<slug>/`에 원자적으로 기록됩니다:
- 데스크톱 앱을 재시작하거나 다시 컴파일할 필요 없이, AutoClip의 스타일 선택기, `GET /api/v1/studio/templates`, CLI `--template <slug>`, MCP `list_styles` / `start_quick_output`이 곧바로 알아보고 바로 영상을 만들 수 있습니다.

### 5단계: 패키징 후 클라우드 목록에 배포(선택)

새 템플릿을 모든 AutoClip 사용자에게 바로 업데이트로 보내려면:

```bash
python scripts/template_factory.py pack ./custom_templates/<slug> --out ./dist-templates
python scripts/template_factory.py build-catalog ./dist-templates \
  --base-url "https://github.com/zhouxiaoka/autoclip-templates/releases/download/<tag>" \
  --out ./dist-templates/catalog.json
```

또는 템플릿 폴더를 저장소에 합친 뒤 GitHub Actions 워크플로 `.github/workflows/publish-templates.yml`을 실행해 자동으로 검증, 패키징, Release 배포를 합니다.
