# 해외 플랫폼에 게시(Upload-Post)

「게시 내보내기」로 클립을 완성 영상으로 렌더링한 뒤, 예전에는 내려받아 직접 업로드할 수밖에 없었습니다. 이제 앱에서는 한 페이지에서 처리합니다. 해외 플랫폼은
[Upload-Post](https://www.upload-post.com)를 거치고, 빌리빌리(B站)는 이 컴퓨터에 저장한 Cookie로 투고합니다. 더우인(抖音), 샤오훙수(小红书), 콰이쇼우(快手)는 투고 API가 없어 선택지에 나오지 않습니다.

- **영상 처리는 여전히 모두 로컬에서 합니다**: 자막, 분석, 편집, 완성 영상 렌더링은 그대로이며, 최종 mp4만 Upload-Post로 올라갑니다.
- Upload-Post는 서드파티 호스팅 서비스입니다(무료 등급은 매달 한도가 있고, 더 쓰려면 요금제에 따라 결제). 직접 가입하고, 소셜 계정을 연결하고, API Key를 만들어야 합니다.
- 요청 한 번으로 여러 플랫폼에 게시합니다. 플랫폼별 결과(링크 / 오류)는 비동기로 돌아오며, AutoClip이 주기적으로 조회해 모읍니다.

입구: API(`/api/v1/publish/upload-post/...`와 `/api/v1/publish/bilibili/...`), CLI(`autoclip publish`, 현재 해외 플랫폼만), MCP(`publish_clip`).
데스크톱 / Docker / 스크립트 모드 모두 쓸 수 있습니다. 앱에서는 「설정 → 게시」에 Upload-Post 키와 빌리빌리 Cookie를 적고, 클립에서 「게시」를 누른 뒤 바로 선택합니다.

---

## 1. 준비

1. [app.upload-post.com](https://app.upload-post.com)에 가입하고, **Manage Users**에서 profile을 하나 만든 뒤(예: `main`),
   게시할 소셜 계정을 이 profile에 연결합니다.
2. **API Keys**에서 key를 하나 만듭니다.
3. AutoClip에 알려 줍니다(셋 중 하나, 환경 변수가 우선순위 가장 높음).

| 방식 | 방법 |
|---|---|
| 환경 변수(Docker / 스크립트) | `.env`에 `UPLOAD_POST_API_KEY=…`, `UPLOAD_POST_USER=main` 입력(`docker-compose.yml`이 이미 전달함) |
| CLI | `autoclip publish --api-key <key> --user main --save`(key를 먼저 검증한 뒤 `<데이터 폴더>/upload_post.json`에 씀, 권한 0600) |
| API | `PUT /api/v1/publish/upload-post/config` `{"api_key": "…", "user": "main"}`(마찬가지로 먼저 검증) |

준비되었는지, profile에 어떤 플랫폼이 연결되었는지 확인:

```bash
autoclip publish --list-profiles
# ● main          tiktok, youtube, instagram
#   brand         linkedin
```

---

## 2. CLI

```bash
# 2번 클립을 TikTok + YouTube Shorts에 게시(9:16 shorts 프리셋 자동 렌더링, ≤ 60 s)하고 결과를 기다림
autoclip publish <project_id> --clip 2 --platform tiktok --platform youtube --wait

# 여러 클립, 프리셋과 profile 지정, 제목 직접 입력
autoclip publish <project_id> --clip 2 --clip 5 --platform instagram --preset douyin --user brand --title "이번 주 가장 멋진 장면"

# 가로 화면 플랫폼은 자르지 않음
autoclip publish <project_id> --clip 3 --platform linkedin,x --preset original --description "전체 인터뷰는 홈에서"

# 먼저 비공개로 시험 게시: 플랫폼 전용 필드는 --extra key=value로 전달(필드 이름은 Upload-Post 문서 참고)
autoclip publish <project_id> --clip 2 --platform tiktok --extra privacy_level=SELF_ONLY
autoclip publish <project_id> --clip 2 --platform youtube --extra privacyStatus=unlisted

# 예약 게시
autoclip publish <project_id> --clip 2 --platform tiktok --schedule 2026-10-01T09:00:00 --timezone Asia/Shanghai

# 결과 조회(제출할 때 출력된 request_id)
autoclip publish --status <request_id>
autoclip publish --status <request_id> --wait

# 스크립트 / agent용
autoclip publish <project_id> --clip 2 --platform tiktok --wait --json
```

약속:
- `--clip`을 지정하지 않으면 프로젝트의 **모든** 클립을 게시하므로 `--yes`로 확인해야 합니다.
- `--preset`을 지정하지 않으면: 플랫폼에 tiktok / instagram / youtube / facebook / threads / pinterest 중 하나라도 있으면 `shorts`(9:16 crop, 60초에서 자름), 아니면 `original`(원본 화질로 다시 인코딩)을 씁니다.
  같은 인자의 완성 영상은 「게시 내보내기」 캐시를 다시 써서 중복 렌더링하지 않습니다.
- 제목은 기본으로 클립 제목을 씁니다. YouTube는 제목이 꼭 있어야 합니다. `--description`은 YouTube / LinkedIn / Facebook / Pinterest만 씁니다.
- 종료 코드: `0` 제출 성공(`--wait`이면 모든 플랫폼 성공) · `1` 실패한 플랫폼 있음 · `2` 인자 / 설정 오류.
- `--wait`은 10초마다 조회하며, 기본으로 최대 600초 기다립니다(`--timeout`).
- 제출할 때마다 `<프로젝트 폴더>/output/publish/<request_id>.json`에 기록을 남기고, 상태를 조회할 때 갱신합니다.

`--json` 출력(일부):

```json
{
  "ok": true,
  "published": [
    {
      "ok": true,
      "request_id": "7b2c2f5e-…",
      "clip_id": "2",
      "platforms": ["tiktok", "youtube"],
      "user": "main",
      "title": "왜 로컬 우선인가",
      "preset": "shorts",
      "path": "…/output/exports/2_shorts.mp4",
      "status": "completed",
      "results": [
        {"platform": "tiktok", "success": true, "url": "https://www.tiktok.com/@…/video/…"},
        {"platform": "youtube", "success": true, "url": "https://youtube.com/shorts/…"}
      ]
    }
  ]
}
```

---

## 3. API

| 메서드 | 경로 | 설명 |
|---|---|---|
| `GET` | `/api/v1/publish/upload-post/config` | 설정 여부, 가린 key, 기본 profile, 지원 플랫폼 목록 |
| `PUT` | `/api/v1/publish/upload-post/config` | `{api_key?, user?}`. key를 넘기면 먼저 Upload-Post에 검증하며, 잘못되면 401을 돌려주고 예전 key를 덮어쓰지 않음 |
| `DELETE` | `/api/v1/publish/upload-post/config` | 로컬에 저장한 설정 삭제(환경 변수는 영향 없음) |
| `GET` | `/api/v1/publish/upload-post/profiles` | profile 목록과 각각 연결된 플랫폼 |
| `POST` | `/api/v1/publish/upload-post/{project_id}/clips/{clip_id}` | 게시 제출, `job_id` 반환(백그라운드에서 먼저 내보낸 뒤 업로드) |
| `GET` | `/api/v1/publish/upload-post/jobs/{job_id}` | 로컬 작업 상태: `queued / running / submitted / failed`. `submitted` 뒤에는 `request_id`와 `remote`(플랫폼별 결과)가 붙음 |
| `GET` | `/api/v1/publish/upload-post/requests/{request_id}` | request_id로 Upload-Post에 바로 조회 |
| `GET` | `/api/v1/publish/upload-post/{project_id}/records` | 이 프로젝트에서 제출한 게시 기록 |

게시 요청 본문:

```json
{
  "platforms": ["tiktok", "youtube"],
  "user": "main",
  "preset": "shorts",
  "title": "선택, 기본은 클립 제목",
  "description": "선택",
  "subtitles": true,
  "title_card": true,
  "scheduled_date": "2026-10-01T09:00:00",
  "timezone": "Asia/Shanghai",
  "extra": {"privacy_level": "SELF_ONLY", "privacyStatus": "unlisted"}
}
```

프런트엔드는 `jobs/{job_id}`만 주기적으로 조회하면 됩니다. `status=submitted`이고 `remote.final=true`이면 끝나며, `remote.results[]`에는 플랫폼마다
`success / url / error / skipped`가 있습니다. `skipped=true`는 그 profile이 이 플랫폼에 연결되지 않았다는 뜻이며 실패로 치지 않습니다.

---

## 4. MCP

| 도구 | 설명 |
|---|---|
| `list_publish_profiles()` | 설정 준비 여부 + profile 목록. agent가 어떤 `user`를 넣을지 모를 때 먼저 호출 |
| `publish_clip(project_id, clip_id, platforms, user?, preset?, title?, description?, subtitles?, title_card?, scheduled_date?, timezone?, extra?)` | 내보내기 + 제출, `request_id` 반환 |
| `get_publish_status(request_id, project_id?)` | 플랫폼별 결과. `final=true`이면 최종 상태 |

`skills/autoclip/SKILL.md`에 agent용 사용 약속(먼저 비공개로 시험 게시, 모든 클립을 한꺼번에 게시하지 않기 등)이 있습니다.

---

## 5. 자주 묻는 질문

- **401 / Invalid or expired token**: key를 잘못 복사했거나 Upload-Post 관리 화면에서 이미 지웠습니다. `autoclip publish --api-key <새 key> --save`로 다시 저장하세요.
- **profile을 지정하지 않음**: `--user` 또는 `UPLOAD_POST_USER`. `--list-profiles`로 어떤 것이 있는지 보세요.
- **어떤 플랫폼이 `skipped`**: profile이 이 플랫폼에 연결되지 않았습니다. Manage Users에서 연결하세요.
- **TikTok 결과에 `fallback_to_inbox`가 붙음**: 게시는 성공했지만 TikTok의 일일 활성 사용자 상한 때문에 받은편지함 초안으로 들어갔습니다. TikTok 앱에서 직접 게시해야 합니다.
  자세한 내용은 Upload-Post 문서 *reached_active_user_cap*을 보세요.
- **`tiktok_privacy_unavailable`**: 이 계정에는 요청한 `privacy_level`이 없습니다(비공개 계정에는 `PUBLIC_TO_EVERYONE`이 없음). 다른 값을 쓰거나 넘기지 마세요.
- **완성 영상이 60초를 넘어 잘림**: `shorts` 프리셋은 60초 상한이 있습니다. 가로 화면이나 긴 내용은 `--preset douyin`(자르지 않음)이나 `original`을 쓰세요.
- **내보내기 실패 / 중국어 글꼴 없음**: 「게시 내보내기」와 같습니다. `docs/QUALITY_AND_PUBLISH_PLAN.md`를 보세요. `--no-title`로 제목 카드를 건너뛸 수 있습니다.

## 6. 앱에서 쓰는 방법

1. **설정 → 게시**: 해외 계정과 빌리빌리(B站)가 한 페이지에 있습니다. API Key를 붙여 넣으면 저장할 때 먼저 Upload-Post에 검증한 뒤 기본 profile을 고릅니다. 빌리빌리는 브라우저 요청 헤더의 Cookie를 붙여 넣으며(`SESSDATA`, `bili_jct`, `DedeUserID` 필요), 저장할 때 빌리빌리에 로그인 상태를 확인합니다. 키는 이 컴퓨터 데이터 폴더의 `upload_post.json`에, Cookie는 `bilibili.json`에 쓰며, 권한은 모두 0600이고 저장소에 들어가지 않습니다. 환경 변수 `UPLOAD_POST_API_KEY`, `BILIBILI_COOKIE`가 파일보다 우선합니다.
2. 클립에서 **게시**를 누릅니다. 이 페이지에서는 몇 가지만 합니다. 지금 게시하거나 시간을 고르고, 연결된 계정(빌리빌리 포함)을 선택하며, 공개 범위는 기본 「나만 보기」입니다. 세로 화면 계정이 있으면 9:16으로 렌더링하고, 빌리빌리만 게시하면 가로 화면, 가로 화면 해외 계정만 있으면 원본 화질로 렌더링합니다. 한 번에 함께 게시할 수 있으며, 화면 비율은 목적지별로 따로 렌더링합니다. 제목을 비우면 클립 제목을 씁니다. 같은 페이지에서 완성 영상만 내려받을 수도 있습니다. 빌리빌리 예약은 지금보다 두 시간 뒤여야 합니다. 빌리빌리는 디자인한 표지를 먼저 쓰고, 실패하면 프레임을 캡처하며, 표지가 실패해도 투고를 막지 않습니다.
3. 지금 게시하면 먼저 완성 영상을 렌더링한 뒤 플랫폼별 결과를 기다립니다. 예약하면 완성 영상을 올린 뒤 Upload-Post에 넘기고 정한 시각에 게시되므로, 그때는 앱을 닫아도 됩니다. 프로젝트 페이지의 **게시**에서 이 기록을 볼 수 있고, 월 달력으로 바꿀 수도 있으며, 아직 게시되지 않은 예약은 취소할 수 있습니다. **이번 주 일정 짜기**는 아직 게시하지 않은 클립을 점수순으로 월·수·금 09:00에 채우며, 확인한 뒤에야 제출합니다. 완성 영상을 렌더링하는 동안 창을 닫지 마세요.

작은 버전을 내기 전에 로컬 키로 실제 비공개 시험 게시를 한 번 합니다.

```bash
export UPLOAD_POST_API_KEY=…
export UPLOAD_POST_USER=main          # 선택
export UPLOAD_POST_PLATFORM=youtube   # 또는 tiktok
export BILIBILI_COOKIE='SESSDATA=…; bili_jct=…; DedeUserID=…'
python3 scripts/verify_live_publish.py
```

스크립트는 3초짜리 시험 영상을 만듭니다. YouTube는 `privacyStatus=private`, TikTok은 `SELF_ONLY`, 빌리빌리는 `is_only_self`를 씁니다. 키는 출력하지 않습니다.

CLI, MCP, API도 여전히 쓸 수 있습니다. 위를 보세요.

## 7. 클라이언트 확인

게시 클라이언트는 2026-09 공개 문서에 맞춰 다시 썼고, 잘못된 key로 온라인 주소 네 곳(업로드, key 검증, profile 목록, 상태 조회)을 호출해 봤습니다. 모두 HTTP 401을 돌려주며, 본문은 `Invalid API key`, 인증 헤더는 `Authorization: Apikey <key>`입니다.

초기 구현과 다른 점:

- `display_name` / `username` / `handle`이 있는 계정만 연결된 것으로 칩니다. `reauth_required` 계정은 게시에 쓰지 않으며, 화면에서 Upload-Post에서 다시 연결하라고 안내합니다.
- Reddit은 현재 `reddit_unavailable`을 돌려주므로 바로 거절하고 보내지 않습니다.
- YouTube 제목이 100자를 넘으면 `youtube_title`만 줄이고, 다른 플랫폼은 전체 제목을 그대로 씁니다.
- 화면은 완성 영상을 제출한 뒤 10초마다 상태를 조회합니다(문서가 `processing`에 권하는 방식). 로컬 작업은 데이터 폴더의 `publish_jobs/`에 쓰므로, 프로세스를 다시 시작해도 이어서 조회할 수 있습니다.
- 게시할 수 있는 플랫폼은 OpenAPI의 `VideoPlatformEnum`을 기준으로 합니다. 예시의 `twitter`가 아니라 `x`입니다. `mastodon` / `wordpress`는 업로드 페이지 예시에 나오지만 영상 열거값에 없으므로 보내지 않습니다. `twitter`를 입력하면 `x`로 바꿉니다.

참고: [영상 업로드](https://docs.upload-post.com/api/upload-video) · [상태 조회](https://docs.upload-post.com/api/upload-status) · [profile](https://docs.upload-post.com/api/user-profiles).
