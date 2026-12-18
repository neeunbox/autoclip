# AutoClip TemplateSpec v2 요약표

## 1. 안전성·결정성 금지선(어기면 `registry.load_folder`가 바로 거부)

- 캔버스 크기는 `1080×1920`, `30fps`, `aspects: [portrait]`로 고정입니다.
- 폴더에는 `template.yaml`, `index.html`, `style.css`, `template.js`가 반드시 있어야 하고, `template.yaml`의 `id`는 폴더 이름과 정확히 같아야 합니다.
- `template.js`에 반드시 정의할 것:
  - `window.setData(fill)`
  - `window.renderFrame(seconds)` → 현재 화면 상태의 해시 문자열을 반환(같은 상태는 다시 캡처하지 않아 크게 빨라짐)
  - `window.occupiedRects()` → `[{x, y, w, h}, ...]`를 반환
- **절대 금지**: `Date.now`, `performance.now`, `fetch(`, `XMLHttpRequest`, `WebSocket`, `importScripts`, `sendBeacon`, `@keyframes`, `animation:`, 모든 외부 `http://` / `https://` 리소스 참조(SVG `xmlns`는 예외).
- `progress_bar.height`는 반드시 **짝수 픽셀**이어야 합니다(`yuva420p` 요구 사항).

---

## 2. `template.yaml` 핵심 선언 블록

```yaml
id: xhs_tech_card
version: 2
name: {zh: "极客干货", en: "Tech Card"}
fit:
  formats: {sit_down_interview: 1.0, keynote_stage: 0.85, podcast_studio: 0.7}
  needs_face: true
canvas: {aspects: [portrait], overlay_px: [1080, 1920], fps: 30}
base:
  framing: full_face          # full_face | window | square
  face_y: 0.38                # 0..1, 얼굴 목표 세로 위치 비율
  head_zone: [260, 860]       # [top, bottom] px, 얼굴 보호 영역
  zoom:
    mode: creep               # creep | step
    creep: 0.04
    intro: {from: 1.06, dur: 0.8}
  transitions: {broll: cut, max: 1}
  grade: "eq=contrast=1.04:saturation=1.02"
  step_window: false          # true면 crop 모드에서 박자 맞춤 자르기 창 사용
  scrim: {enabled: true, height: 840, color: "0x0E1014", mid_stop: 0.4, mid_alpha: 0.32, bottom_alpha: 0.76}
  progress_bar: {enabled: true, height: 4, inset_x: 48, y_from_bottom: 72, color: "0x5A8BFF@0.9"}
overlay:
  entry: index.html
  slots:
    hook: {top: 180, alt_top: 180}
    subtitle: {top: 1500, max_rows: 2}
  safe_area: xiaohongshu      # xiaohongshu | douyin | tiktok | instagram_reels | youtube_shorts
  limits: {emphasis_gap_s: 3.0}
fields:
  required: [title_lines, cues]
  optional: [kicker, emphasis, numbers, gloss, speakers]
audio: {bgm: none}
cover: {layout: xhs_tech_card_3x4, from_overlay: true}
caption_layout:
  font_px: 48                 # 줄당 CJK 글자 수 예산 계산에 사용
  inset_px: 64                # 좌우 여백 px
  source_limit: 34            # 영어 원문 문장 예산
  paging_mode: phrase         # phrase | grouped_screen | sentence
  screen_chars: null          # grouped_screen일 때 한 화면 글자 수 제한 가능(예: 8)
  screen_sec: null            # grouped_screen일 때 한 화면 표시 시간 제한 가능(예: 2.6)
  hold_slack: 0               # 짧게 스치는 문장을 합칠 때 허용 글자 수
  bilingual_align: per_cue    # synced | per_cue | sentence_screens
  strip_speaker_prefix: false # true면 자막의 화자 접두어(「화자:」) 제거
  en_key_propagates: true     # 영어 키워드가 걸리면 중국어도 함께 강조할지
meta:
  desc: {zh: "适合小红书技术访谈与干货观点切片", en: "Clean bilingual tech talk style"}
  tags: [tech, interview, bilingual]
  category: interview
  order: 50
  package_version: "1.0.0"
  preview_layout: blur
qa: {}
```

---

## 3. `window.setData(fill)` 주요 필드 구조

```js
{
  kicker: "AI ENGINEER CODE",     // 상단 작은 라벨(선택)
  deck: "",                       // 부제 설명(선택)
  moments: [
    {
      t0: 0.2,                    // 등장 시각(초)
      t1: 2.6,                    // 종료 시각(초)
      speaker: "Lauren Tan",      // 현재 화자(선택)
      zh: [
        { s: "核心不是生成代码，", t0: 0.2, t1: 1.4, key: false, acc: false, hl: "" },
        { s: "而是验证代码。",     t0: 1.4, t1: 2.6, key: true,  acc: false, hl: "验证代码" }
      ],
      en: [                       // 영어 단어는 필드 w 사용(s 아님)
        { w: "The", t0: 0.2, t1: 0.4, key: false },
        { w: "bottleneck", t0: 0.4, t1: 0.9, key: true }
      ]
    }
  ],
  cards: [                        // 숫자 카드 / 용어 카드(gloss / numbers)
    { kind: "gloss", t0: 1.0, t1: 4.0, term: "Harness", note: "约束 Agent 的自动化测试与门禁环境" }
  ]
}
```
