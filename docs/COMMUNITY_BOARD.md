# AutoClip 커뮤니티 보드

공개 아이디어는 GitHub Discussions로, 이미 하기로 정한 일은 GitHub Issues로, 공개 로드맵은 GitHub Projects로 관리합니다.
세 가지 모두 공개 저장소의 무료 한도 안에 있습니다. 직접 운영하는 Quackback은 2단계에서 검토하며, 지금은 만들지 않습니다.

현재 제품 상태는 [HANDOFF.md](../HANDOFF.md), 상용화 단계는 [ROADMAP.md](../ROADMAP.md)를 봅니다.
`docs/PROJECT_MANAGEMENT.md`는 2024년의 리팩터링 계획이며, 일정의 근거로 쓰지 않습니다.

## 왜 지금 이 방식을 정하는가

AutoClip 사용자는 이미 GitHub에 있습니다. v1.2.1 다운로드는 Windows 설치 패키지가 대부분이고, 저장소에는 데스크톱, Docker, CLI 사용자가 함께 있습니다.
계정, 투표, 보드를 따로 하나 더 들이면 한 사람이 제품 두 개를 관리하는 셈이 됩니다.

지금 피드백은 흩어져 있습니다. 앱 안에서 한마디, GitHub Issue에 한 무더기, Discussions는 열려 있지만 기본 분류 그대로이고, 공개 로드맵이 없습니다. 페이수(飞书) 표로는 더 이상 피드백을 받지 않습니다. 화면은 여덟 개 언어인데 중국어 표 하나로는 따라갈 수 없습니다.
Issue 영역에는 한때 「안 돼요」와 「이렇게 해야 할 것 같아요」가 뒤섞여 있었습니다. 진입점을 나눈 뒤에야 Agent가 안정적으로 읽을 곳이 생겼습니다.

| 방안 | 현재 | 이유 |
| --- | --- | --- |
| GitHub Discussions + Projects | 이 방식을 씀 | 공개 저장소는 무료이고, Agent가 `gh`로 읽고 쓸 수 있음 |
| Quackback 직접 운영 | 기록만 하고 착수하지 않음 | 비개발자 피드백이 Discussions로 감당 못 할 만큼 늘 때까지 기다림 |
| Featurebase / Productlane | 쓰지 않음 | 무료 등급에 Agent가 쓸 API가 없고, 유료는 월 요금부터 시작 |
| Linear | 쓰지 않음 | 일반 대중이 요구 사항을 내는 곳으로 맞지 않음 |

GitHub를 열지 않는 사람은 앱 내 피드백을 씁니다. 화면 언어를 따라갑니다. 보내기를 누르면 익명 통계 스위치와 상관없이 문장이 먼저 PostHog에 들어가고, 매시간 `.github/workflows/ingest-feedback.yml`이 GitHub에 씁니다. 고장은 Issue로, 아이디어는 Ideas로, 그 밖은 Q&A로 엽니다. 이 글들에는 `from-app` 또는 피드백 번호가 붙으며, 받은 편지함일 뿐 바로 로드맵 카드가 되지 않습니다. 이메일 주소는 공개 글에 쓰지 않습니다. 설정이 없거나 네트워크가 실패하면 앱이 미리 채운 GitHub 페이지를 엽니다.

## 세 가지 통로

```text
사용자
  │
  ├─ 아이디어, 사용법, 모델, 질문 → Discussions
  ├─ 재현 가능한 고장 → Issue(bug 템플릿)
  └─ GitHub를 쓰기 싫음 → 앱 내 피드백(Issue 또는 Discussions에 자동 기록)
          │
          ▼
     Product Agent가 묶기, 중복 제거, 정렬
          │
          ├─ 일단 처리 안 함
          └─ 사람이 연구할 가치가 있다고 확인
                 │
                 ▼
            GitHub Issue
                 │
                 ▼
         AutoClip Roadmap
     Exploring → Researching → Planned → Building → Testing → Shipped
                 │
                 ▼
           Pull Request → Release
```

Discussions의 글은 약속이 아닙니다. Issue가 되어야 backlog에 들어간 요구입니다. Project의 카드 하나는 Issue 하나에 대응합니다.

## Discussions 분류

외부에는 이 다섯 가지만 안내합니다. 저장소에 원래 있던 General, Polls, Show and tell은 남겨 두고, 설명을 아래 분류로 안내하도록 바꿉니다.

| 분류 | 누가 쓰나 | 무엇을 쓰나 |
| --- | --- | --- |
| Ideas | 누구나 | AutoClip이 무엇을 지원하길 바라는지. 상황부터 씀 |
| Use Cases | 누구나 | 게임 클립, 팟캐스트, 강의, 숏드라마에 어떻게 쓰는지 |
| AI Models | 누구나 | 어떤 모델을 지원하길 바라는지, 지금 목록에 없는지 아니면 결과가 나쁜지 |
| Q&A | 누구나 | 사용법. 재현 가능한 고장은 여전히 Issue로 엶 |
| Announcements | 관리자 | 버전, 알려진 문제, 방향 변화 |

양식은 `.github/DISCUSSION_TEMPLATE/`에 있습니다. GitHub는 파일 이름으로 분류에 자동 연결하지 않으므로, 분류를 만든 뒤 저장소 설정에서 각각 한 번씩 골라야 합니다.

Polls는 관리자가 투표를 열 때만 쓰며, 일상적인 진입점으로 쓰지 않습니다.

## 로드맵 여섯 열

Project 이름은 **AutoClip Roadmap**이고, 공개로 설정합니다. Status는 이 여섯 열뿐입니다:

| 열 | 뜻 | 누가 넣을 수 있나 |
| --- | --- | --- |
| Exploring | 커뮤니티에 나왔지만, 할지 말지 아직 정하지 않음 | Agent가 제안할 수 있고, 사람이 동의하면 넣음 |
| Researching | 방법과 범위를 알아볼 가치가 있음 | 반드시 사람이 확인 |
| Planned | 이미 약속했지만, 아직 쓰지 않음 | 반드시 사람이 확인 |
| Building | 작업 중이거나, 코드가 main에 있지만 아직 릴리스 전 | 반드시 사람이 확인 |
| Testing | 패키지나 실행 가능한 버전이 있고, 사람이 봐 주길 기다림 | 반드시 사람이 확인 |
| Shipped | 이미 어떤 Release에 들어감 | 릴리스 노트에 적혀야 인정 |

라벨 `status:exploring`부터 `status:shipped`까지는 이 여섯 열의 거울로, Issue만 읽는 스크립트를 위한 것입니다. 공개 페이지는 Project의 Status를 기준으로 합니다.

Agent는 카드를 스스로 Planned, Building, Testing, Shipped로 옮길 수 없습니다.
Pull Request 병합은 Shipped가 아니며, 릴리스해야 인정됩니다.

## 사람이 어떻게 말하면 Agent가 어떻게 하는가

매일 또는 「이번 주 커뮤니티에서 무슨 얘기가 나오나」라고 물을 때마다:

```bash
python3 scripts/feature_signals.py --days 30
```

스크립트는 찬성, 댓글, 반응 순으로 정렬하고, 단어 겹침으로 중복 가능성을 알려 줍니다. 의미상 결론은 내리지 않습니다.
Agent는 다 읽은 뒤 이번 주 신호를 씁니다. 어떤 것들이 같은 일인지, 어떤 것에 이미 Issue가 있는지, 어떤 것이 아직 요청 수준인지.

「게임 하이라이트 인식을 Researching에 넣어」라고 하면, Agent는 이 다섯 단계를 마치고 멈춥니다:

1. [issue-body.md](community/issue-body.md)에 따라 Issue를 만들고, 제목은 `[Feature] …`
2. `feature`와 해당 `status:*` 라벨을 붙임
3. 본문에 관련 Discussions를 링크
4. Issue를 AutoClip Roadmap에 넣고, Status를 말한 열로 설정
5. 토론 글에 답글로 Issue 링크를 남김

「최근 30일 동안 요청이 가장 많고 아직 로드맵에 없는 요구」라고 하면, Agent는 분석만 하고 Issue는 열지 않습니다.

## 초기 보드

아래는 2026-09-21 저장소 상태를 기준으로 짠 첫 버전이며, 커뮤니티 투표 결과가 아닙니다.
Testing은 비어 있습니다. 「패키지가 있고 사람에게 검증받는 중」인 항목이 아직 하나도 없습니다. 이미 릴리스된 이력은 Project 소개에 적고, Issue를 따로 열지 않습니다.

전체 필드는 [roadmap-seed.json](community/roadmap-seed.json)에 있습니다.

v1.3.0, v1.3.1, v1.3.2, v1.3.3은 이미 배포되었습니다. 8개 언어 화면, 크래시 보고, 앱 내 업데이트, 게시 페이지, 자동 표지, 실패 문구, 통의(通义) 국제판, Docker 설정 페이지, 세로 화면 내보내기, CLI / MCP는 Shipped로 보고 Project 소개에 적으며, 카드를 더 열지 않습니다.
Building과 Testing은 지금 비어 있습니다. 업데이트 로그에 「다 썼지만 아직 릴리스 전」이나 「패키지가 있어 사람에게 검증받는 중」인 항목이 없습니다.

**Researching**

- 로컬 ASR 모델 추가(#67: SenseVoiceSmall은 필요할 때 연결, Whisper는 기본 유지, 범용 플러그인 프로토콜은 계속 검토)
- 클립 품질 비교(5분과 60분 실제 영상)
- Step 3 점수 매기기 백엔드 교체 가능화

**Planned**

- Windows 설치 패키지 실기기 검증
- Apple 공증과 Windows 코드 서명(앱 내 업데이트는 v1.3.1에 있음, 서명은 아직 없음)
- 홈 화면과 프로젝트 카드를 디자인 시스템에 맞춰 새로 만들기
- CLI / MCP 실제 영상 엔드투엔드
- Intel mac 설치 패키지
- 청크 크기와 모음 개수를 파이프라인에 연결
- 세로 화면 프리셋 세 개를 사람이 직접 보기

**Exploring**(제안은 있었지만 약속하지 않음)

- 1080p60 내보내기
- 화자 중심 크롭과 표지 이미지

## 일정

main에 합치는 것과 릴리스는 별개입니다. 현재 버전은 **v1.3.3**에 머물러 있습니다. 이후에는 먼저 변경을 main에 합치고 카드를 Building에 두었다가, 모아서 tag를 하나 찍습니다. 피드백 하나 때문에 따로 핫픽스하지 않습니다.

다음 배포는 Building에 무엇이 모였는지를 보고 정하며, PR 하나로 정하지 않습니다. 커뮤니티의 새 아이디어는 기본적으로 Exploring에 머물고, 이미 정한 순서에 끼어들지 않습니다. 그중 하나의 재현일 때만 예외입니다.

1. **보드가 곧 일정입니다.** 여섯 열은 공개 Project 「AutoClip Roadmap」에 있습니다. 시드 Issue는 `docs/community/roadmap-seed.json`에 따라 해당 열에 넣습니다.
2. **v1.3.1 이후에는 이 순서로 제품을 만들고, 커뮤니티 새 아이디어는 기본적으로 Exploring에 머뭅니다:**
   - Windows 실기기 검증. 설치 패키지가 이미 다운로드의 주력인데, 인수인계 기록에는 깨끗한 기기에서 끝까지 돌린 결론이 아직 없습니다.
   - Apple 공증과 Windows 코드 서명. 앱 내 업데이트와 크래시 보고는 v1.3.1에 이미 있지만, 서명이 없으면 여전히 설치가 막힙니다.
   - 홈 화면과 프로젝트 카드를 디자인 시스템에 맞춰 새로 만들기. 8개 언어 화면은 이미 나왔지만, 이 두 곳은 아직 Ant Design 기본 부품입니다.
   - CLI 실제 영상, 그리고 세로 화면 프리셋 세 개를 사람이 직접 보기.
3. **범용 인식·점수 플러그인 인터페이스는 계속 검토합니다.** #67은 관리자의 2026-09-30 연결 요구에 따라 선택형 로컬 SenseVoiceSmall로 구현했습니다. [PR #244](https://github.com/zhouxiaoka/autoclip/pull/244)와 [모델 설정](AI_MODEL_CONFIGURATION.md#로컬-sensevoice67)을 봅니다. 기존 전사 진입점이 라우팅을 통일하며, 단어 단위 타임스탬프는 완전하고 단조 증가하며 오디오 길이를 넘지 않아야 합니다. 이 결과물이 모든 FunASR 모델이나 범용 플러그인 프레임워크가 완성되었다는 뜻은 아닙니다. 계정 기능은 여전히 공증과 코드 서명이 끝나기를 기다리며, 화면 언어가 나왔다고 앞당겨 열지 않습니다.
4. **커뮤니티의 새 요구는 위의 몇 가지 앞에 끼워 넣지 않습니다.** 그중 하나의 재현일 때만 예외이며, 예를 들어 클립 결과가 비는 경우입니다.

Quackback은 아래 세 조건을 모두 만족해야 착수합니다. 하나라도 빠지면 계속 GitHub를 씁니다:

- 4주 연속, Ideas와 Use Cases에 비기여자의 새 글이 매주 triage로 다 볼 수 없을 만큼 많음
- 앱 내 피드백에서 GitHub를 쓰지 않는 사람이 다수가 되었고, PostHog로는 공개 로드맵을 만들기 어려워짐
- 비개발자용 독립 페이지가 필요함: `/feedback`, `/roadmap`, `/changelog`

그때의 경로는 이렇습니다. Quackback이 수집과 투표를 맡고, Agent가 그 API를 읽으며, 확인된 요구는 여전히 GitHub Issue와 이 Project에 다시 쓰고, 코드는 계속 저장소에서 진행합니다.

## 설치

미리보기:

```bash
python3 scripts/setup_community_board.py
```

GitHub의 API로는 Discussion 분류를 만들 수 없습니다. 스크립트가 어떤 분류가 빠졌는지, 어떻게 바꿔야 하는지 출력하며, 분류 자체는 저장소의 Discussions 설정에서 한 번 클릭해 만듭니다.
라벨과 공개 Project는 스크립트가 씁니다:

```bash
python3 scripts/setup_community_board.py --apply
```

Project 권한이 부족할 때:

```bash
gh auth refresh -s project,read:project
```

시드 목록에 동의한 뒤 Issue를 엽니다:

```bash
python3 scripts/setup_community_board.py --apply --seed-issues
```

그다음 GitHub 저장소 설정의 Discussions에서 양식을 분류에 대응시킵니다:

| 분류 | 양식 |
| --- | --- |
| Ideas | `.github/DISCUSSION_TEMPLATE/ideas.yml` |
| Use Cases | `.github/DISCUSSION_TEMPLATE/use-cases.yml` |
| AI Models | `.github/DISCUSSION_TEMPLATE/ai-models.yml` |
| Q&A | `.github/DISCUSSION_TEMPLATE/q-a.yml` |
| Announcements | `.github/DISCUSSION_TEMPLATE/announcements.yml` |

## 하지 않는 것

- 일반 사용자가 Issue로 「이랬으면 좋겠다」를 내게 하지 않습니다. 고장은 여전히 bug 템플릿을 씁니다.
- 앱 안에 투표 벽을 만들지 않고, Discussions를 데이터베이스에 동기화하지도 않습니다.
- 페이수(飞书) 표로 피드백을 받지 않습니다. GitHub를 쓰지 않는 사람은 앱 내 피드백을 씁니다.
- 이미 닫힌 「안 돼요」 Issue를 다시 열지 않습니다.
- Featurebase, Linear, Productlane을 쓰지 않습니다.
