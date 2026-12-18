---
name: product-board
description: >-
  AutoClip의 공개 커뮤니티 보드를 관리합니다. 커뮤니티 피드백 확인, 기능 요청 정리, 토론 하나를 로드맵에 올리기,
  또는 GitHub Discussions, Projects, Quackback, Featurebase 연동 방법을 물을 때 사용합니다.
  아이디어는 Discussions에 두고, 사람이 확인한 뒤에만 Issue를 엽니다.
---

# AutoClip 제품 보드

규칙 본문은 `docs/COMMUNITY_BOARD.md`에 있습니다. 상업화 단계는 `ROADMAP.md`, 현재 엔지니어링 상태는 `HANDOFF.md`를 기준으로 합니다.

## 먼저 읽고 움직이기

1. `python3 scripts/feature_signals.py --days 30 --json`을 실행합니다.
2. 의미 기준으로 토론을 몇 개의 요구로 묶습니다. 스크립트의 단어 겹침은 힌트일 뿐입니다.
3. 기존 `status:*` Issue와 대조해 중복을 표시합니다.
4. 우선순위와 「어느 열에 두면 좋을지」를 제안합니다. 이 단계에서는 Issue를 만들지 않습니다.

## 언제 GitHub에 쓸 수 있나

사람이 「어느 열에 넣어」 또는 「Issue로 열어」라고 분명히 말했을 때만 씁니다.

- Exploring 또는 Researching은 제안할 수 있습니다.
- Planned, Building, Testing, Shipped는 사람이 말한 열을 그대로 써야 하며, 스스로 올리면 안 됩니다.
- PR 병합은 Shipped가 아닙니다. 릴리스 노트에 적힌 뒤에야 카드를 Shipped로 옮깁니다.

승격할 때는 `docs/community/issue-body.md`에 따라 본문을 쓰고, `feature`와 해당 `status:*` 라벨을 달고, **AutoClip Roadmap**이라는 Project에 넣은 뒤 원래 토론 글에 답글을 남깁니다.

## 하지 말 것

- Q&A와 재현 가능한 버그를 로드맵에 섞지 않습니다. 버그는 기존 버그 템플릿을 씁니다.
- 보드 때문에 Quackback, Featurebase, Linear를 배포하지 않습니다. 도입 조건은 `docs/COMMUNITY_BOARD.md`에 있습니다.
- 투표 수를 지어내지 않습니다. 반응 수가 없으면 없다고 말합니다.
- 앱 내 피드백은 `scripts/ingest_app_feedback.py`가 Issue(장애) 또는 Discussions(아이디어 / 기타)에 씁니다. 이 글들은 수신함이며 피드백 번호가 붙어 있습니다. `from-app`을 Planned로 올리지 않습니다. 사용자를 페이슈(飞书) 표로 다시 안내하지 않습니다.
