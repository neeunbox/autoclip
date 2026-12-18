#!/usr/bin/env bash
# 공식 사이트 자동 동기화 구성을 autoclip_intro 저장소에 설치한다(일회성).
#
#   bash scripts/website/install.sh ../autoclip_intro
#
# 복사한 뒤 공식 사이트 저장소의 브랜치에서 검토하고 커밋하세요. main에 직접 푸시하지 마세요.
# 메인 저장소의 알림은 .github/workflows/promote-release.yml에 있습니다. Pre-release는 알리지 않습니다.
# 선택 secret: WEBSITE_DISPATCH_TOKEN(fine-grained PAT, autoclip_intro에만 권한 부여, Contents: Read and write).
# secret이 없으면 공식 사이트의 일일 cron이 GitHub Latest를 읽습니다.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:-}"
if [[ -z "$TARGET" || ! -f "$TARGET/index.html" ]]; then
  echo "사용법: bash scripts/website/install.sh <autoclip_intro 저장소 경로> (해당 디렉터리에 index.html이 있어야 함)" >&2
  exit 1
fi

mkdir -p "$TARGET/scripts" "$TARGET/.github/workflows"
cp "$HERE/sync_release.py" "$TARGET/scripts/sync_release.py"
cp "$HERE/sync-release.yml" "$TARGET/.github/workflows/sync-release.yml"
chmod +x "$TARGET/scripts/sync_release.py" "$HERE/install_publish_guide.py"
grep -q '__pycache__' "$TARGET/.gitignore" 2>/dev/null || echo '__pycache__/' >> "$TARGET/.gitignore"

echo "${TARGET}에 복사했습니다:"
echo "  scripts/sync_release.py"
echo "  .github/workflows/sync-release.yml"
echo
if [[ "${SKIP_RELEASE_SYNC:-}" == "1" ]]; then
  echo "Release 동기화를 건너뛰었습니다(SKIP_RELEASE_SYNC=1, 덮어쓰기 스위치 확인용)."
else
  echo "지금 최신 정식 Release로 한 번 동기화합니다:"
  (cd "$TARGET" && python3 scripts/sync_release.py)
fi
if [[ "${WITH_PUBLISH_GUIDE:-}" == "1" ]]; then
  echo
  echo "명시적 요청에 따라 게시 튜토리얼 페이지를 다시 설치합니다. 공식 사이트에 이미 있는 guides/publish/index.html을 덮어씁니다."
  python3 "$HERE/install_publish_guide.py" "$TARGET"
else
  echo "guides/publish를 덮어쓰지 않았습니다. 이 페이지는 공식 사이트에서 따로 관리하며, 옛 템플릿을 다시 설치할 때만 WITH_PUBLISH_GUIDE=1을 설정하세요."
fi
echo
echo "다음 단계: ${TARGET}에서 diff를 검토한 뒤 커밋해 공식 사이트 저장소의 브랜치에 푸시하세요. main에 직접 푸시하지 마세요."
