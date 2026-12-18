# AutoClip

## Design System
시각/UI 결정을 내리기 전에 먼저 `docs/DESIGN.md`를 읽습니다. 모든 색, 글꼴, 간격, 모서리, 상태 표현, 버튼 스타일은 이 문서를 기준으로 합니다.
명확한 동의 없이 벗어나지 않습니다. 코드 리뷰 때 `docs/DESIGN.md`에 맞지 않는 구현을 발견하면 표시합니다.

방향 한 줄: **절제된 전문성 / Calm Premium(Dia Browser 참고)**——조용하고, 여백이 많고, 거의 단색이며, 절제된 파란색 하나만 강조에 씁니다. 장난감 같은 원색 대비, 컬러 칩, 보라색 그라데이션, 네온, 완전한 검정은 쓰지 않습니다.

## Roadmap
제품 로드맵은 `docs/ROADMAP.md`를 봅니다. 공개 커뮤니티 보드는 `docs/COMMUNITY_BOARD.md`를 봅니다(Discussions는 아이디어를 받고, Issue는 확인된 요구만 받음). 내부 운영·비즈니스·감사 문서는 관리자 PC의 저장소 밖 비공개 폴더에 두며 공개 저장소에 커밋하지 않습니다.

## 릴리스
모든 릴리스는 `docs/RELEASE_CHECKLIST.md`를 엄격히 따릅니다. 문제는 먼저 등급을 나눕니다(S1 핫픽스 / S2 주간 버전에 포함 / S3 일정 계획). 정기 버전은 주당 최대 한 번입니다. tag를 찍으면 Pre-release만 내고, Windows + macOS 실기기 스모크 테스트와 관찰 기간을 통과한 뒤에야 `promote-release.yml`로 정식 전환해 모든 사용자에게 배포합니다. 문제 있는 버전은 같은 workflow의 halt로 회수하고, 패치 버전을 새로 내서 앞으로 고칩니다. Pre-release를 건너뛰지 않고, 같은 이름의 tag를 다시 찍지 않습니다.
