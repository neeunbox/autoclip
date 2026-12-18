# 공식 사이트(autoclip_intro)를 정식 버전에 맞춰 자동 갱신

공식 사이트 저장소는 [zhouxiaoka/autoclip_intro](https://github.com/zhouxiaoka/autoclip_intro)이고, GitHub Pages로 <https://zhouxiaoka.github.io/autoclip_intro/>에 게시됩니다. 페이지는 이 저장소에 없습니다. 여기에는 동기화 스크립트를 두어, 이 저장소의 예전 사본이 나중에 공식 사이트를 덮어쓰지 않게 합니다.

```
git tag vX.Y.Z ─▶ desktop-build.yml ─▶ Pre-release(공식 사이트 그대로)
                              … 실기기 스모크 테스트 + 관찰 기간 …
promote-release.yml promote ─▶ GitHub Latest로 정식 전환
                        │
                        └─▶ repository_dispatch(autoclip-release, {tag})
                                      │
                                      ▼
                         autoclip_intro/sync-release.yml
                           Release API를 읽고 draft / prerelease는 거부
                           data/release.json과 현재 버전 칸에 기록
                           main에 커밋한 뒤 Pages 빌드 요청
```

halt 때 알림은 fallback 정식 버전을 씁니다. `WEBSITE_DISPATCH_TOKEN`이 없으면 알림을 건너뛰며 정식 전환에는 영향이 없습니다. 공식 사이트는 매일 03:17 UTC에 GitHub Latest를 읽습니다. API 실패, 사전 배포판, macOS / Windows 설치 파일 누락이면 공식 사이트 스크립트가 실패하고 커밋하지 않으며, 페이지는 직전 정식 버전을 유지합니다.

수동 정정: 공식 사이트 Actions에서 Sync release info를 실행합니다. tag를 비우면 Latest를 쓰고, 이미 정식 전환된 tag를 넣을 수도 있습니다.

## 공식 사이트 저장소에 설치

```bash
bash scripts/website/install.sh ../autoclip_intro
```

기본적으로 동기화 스크립트와 workflow만 갱신하고, 현재 정식 버전에 맞춰 배포 칸을 다시 씁니다. 따로 관리하고 있는 `guides/publish/index.html`은 덮어쓰지 않습니다.

게시 안내 페이지의 예전 템플릿은 아직 `scripts/website/guides/publish/`에 있습니다. 이 예전 템플릿으로 공식 사이트 페이지를 바꾸기로 확정했을 때만 `WITH_PUBLISH_GUIDE=1`을 설정합니다.

## 배포 즉시 실행

1. Fine-grained token: Repository access는 `autoclip_intro`만 고르고, Contents는 Read and write.
2. 이 저장소 Actions secret: `WEBSITE_DISPATCH_TOKEN`.
3. token은 secret에만 둡니다. 공식 사이트 커밋은 그쪽의 `GITHUB_TOKEN`을 씁니다.

tag를 찍으면 Pre-release만 나오며, `promote-release.yml`은 대상이 아직 draft / prerelease이면 알림을 보내지 않습니다.

## 파일

| 파일 | 위치 | 역할 |
|---|---|---|
| `sync_release.py` | `autoclip_intro/scripts/` | 정식 Release를 읽고 현재 버전 칸을 고침 |
| `sync-release.yml` | `autoclip_intro/.github/workflows/` | dispatch / cron / 수동. 실패하면 커밋 안 함 |
| `guides/publish/index.html` | `WITH_PUBLISH_GUIDE=1`일 때만 덮어씀 | 예전 8개 언어 게시 안내 템플릿 |
| `install_publish_guide.py` | 여기에 둠 | 안내 페이지를 다시 설치하고 첫 화면 진입점 추가 |
| `install.sh` | 여기에 둠 | 동기화 스크립트 복사 |

알림 단계는 `.github/workflows/promote-release.yml`에 있으며 `desktop-build.yml`에는 없습니다.
