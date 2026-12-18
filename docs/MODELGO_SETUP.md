# ModelGo 연결 안내(AutoClip)

[English](MODELGO_SETUP.en.md) · **简体中文**

**ModelGo**는 개발자, 팀, 기업을 위한 원스톱 AI 모델 통합 플랫폼입니다. API Key 하나로 Claude, GPT, Gemini, DeepSeek 같은 인기 텍스트 모델과 이미지·음성·영상 멀티모달 모델을 호출할 수 있고, OpenAI와 Anthropic 프로토콜을 완전히 지원합니다. 서비스 가용성은 99.99%이며, 연중무휴 24시간 기술 지원과 건별 청구서/예산 상한 관리를 제공합니다.

> **AutoClip 전용 혜택**: [ModelGo 전용 링크](https://modelgo.ai/?utm_source=autoclip&utm_medium=sponsorship&utm_content=docs&campaign_id=autoclip&ad_group_id=docs)로 가입하면 **DeepSeek V4.1 Flash 40% 할인**을 받고, 첫 충전 때 최대 **25달러 보너스**를 받을 수 있습니다.

---

## 1단계: 가입하고 API Key 만들기

1. [ModelGo 공식 가입 페이지](https://modelgo.ai/?utm_source=autoclip&utm_medium=sponsorship&utm_content=docs&campaign_id=autoclip&ad_group_id=docs)를 열어 계정을 만들고 콘솔에 로그인합니다.
2. 콘솔에서 첫 충전을 하고(최대 25달러 보너스), **API Keys** 페이지에서 키(`sk-...`)를 새로 만듭니다.
3. 키를 안전하게 보관하고, 공개 저장소에 커밋하거나 스크린숏으로 노출하지 마세요.

---

## 2단계: AutoClip에서 원클릭 연결

### 방법 A: 추천 항목에서 바로 선택(`v1.6.3+`부터 바로 사용 가능)

1. AutoClip을 열면 첫 실행 팝업에 **ModelGo**가 기본으로 선택되어 있습니다. 또는 **설정 → AI 모델**로 가서 「추천」 맨 앞의 **ModelGo**를 누릅니다.
2. 앞 단계에서 만든 ModelGo API Key를 키 입력란에 붙여 넣습니다.
3. **연결 테스트** / **원클릭 모델 설정**을 누르면 AutoClip이 분석, 비전, 표지 이미지 생성 모델을 자동으로 맞춥니다.

### 방법 B: OpenAI 호환 인터페이스를 직접 입력(모든 버전 공통)

예전 버전 클라이언트를 쓰거나 직접 설정이 필요하면 **설정 → AI 모델 → 사용자 지정 OpenAI 호환 인터페이스**에 다음을 입력합니다.

| 필드 | 입력값 |
| :--- | :--- |
| **프로토콜** | OpenAI 호환(`openai-completions`) |
| **Base URL** | `https://api.modelgo.ai/v1` |
| **API Key** | 내 ModelGo API Key |

---

## 3단계: 추천 모델 대조표

아래 모델은 모두 ModelGo 모델 마켓에 있으며, 예산과 속도에 따라 자유롭게 바꿀 수 있습니다.

| 용도 | 추천 모델 ID | 설명 |
| :--- | :--- | :--- |
| **하이라이트 분석과 자막 영상 제작(주력)** | `deepseek-flash`, `gemini-3.5-flash`, `qwen3.8-flash` | 가성비가 좋고 응답이 빠름(DeepSeek V4.1 Flash는 가입 시 40% 할인) |
| **고정밀 심층 이해** | `gpt-5.4-mini`, `claude-sonnet-5.5` | 긴 인터뷰, 심층 팟캐스트, 고품질 영어 제목 문구에 적합 |
| **화면 이해(비전 프레임 추출)** | `gemini-3.5-flash`, `gpt-5.4-mini`, `claude-sonnet-5.5` | 게임 방송, 자막 없는 말하기 영상, 다중 카메라 인식에 적합 |
| **AI 표지 이미지 생성** | `gpt-image-2`, `seedream-5.5`, `gemini-3.1-flash-image` | 표준 `/v1/images/generations` 인터페이스로 바로 이미지 생성 |

> 전체 프로토콜과 최신 모델 목록은 [ModelGo 공식 빠른 시작 문서](https://modelgo.ai/docs/quickstart/overview)를 보세요.
