#!/usr/bin/env python3
"""로컬 키로 실제 비공개 시험 게시를 한 번 수행한다: Upload-Post + Bilibili.

필요한 환경 변수(저장소에는 기록되지 않음):

  UPLOAD_POST_API_KEY   Upload-Post API Key
  UPLOAD_POST_USER      연결된 계정의 profile(기본값 main)
  UPLOAD_POST_PLATFORM  선택 사항, 기본값 youtube(privacyStatus=private가 붙음)
  BILIBILI_COOKIE       브라우저 요청 헤더 Cookie(SESSDATA / bili_jct / DedeUserID)

사용법:

  python3 scripts/verify_live_publish.py

성공하면 BV 번호와 Upload-Post request_id를 출력하며, 키와 Cookie는 출력하지 않는다.
실패하면 0이 아닌 코드로 종료한다. 키가 없으면 무엇이 없는지 그대로 알리고 성공한 척하지 않는다.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _die(message: str, code: int = 1) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(code)


def _need(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if not value:
        _die(f"환경 변수 {name}이(가) 없습니다")
    return value


def _make_sample(path: Path) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "color=c=#1a1a19:s=1280x720:d=3",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-shortest",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-movflags", "+faststart",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not path.exists() or path.stat().st_size <= 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        _die("ffmpeg 시험 영상 생성 실패" + (f": {detail[-1]}" if detail else ""))


def verify_upload_post(video: Path) -> dict:
    from backend.services import upload_post_publisher as up

    key = _need("UPLOAD_POST_API_KEY")
    user = (os.getenv("UPLOAD_POST_USER") or "main").strip() or "main"
    platform = (os.getenv("UPLOAD_POST_PLATFORM") or "youtube").strip().lower() or "youtube"
    cfg = up.UploadPostConfig(api_key=key, user=user, source="env")
    me = up.verify_api_key(cfg)
    profiles = up.list_profiles(cfg)
    connected = []
    for profile in profiles:
        if profile.get("username") == user or profile.get("display_name") == user:
            connected = list(profile.get("connected_platforms") or [])
            break
    if not connected and profiles:
        connected = list(profiles[0].get("connected_platforms") or [])
        user = str(profiles[0].get("username") or user)
    if platform not in connected:
        _die(f"profile {user!r} 에 {platform}이(가) 연결되어 있지 않습니다(연결됨: {', '.join(connected) or '없음'})")

    extra: dict[str, str] = {}
    if platform == "tiktok":
        extra["privacy_level"] = "SELF_ONLY"
    elif platform == "youtube":
        extra["privacyStatus"] = "private"
    else:
        _die(f"비공개 시험 게시는 현재 tiktok / youtube만 지원하며, 받은 값은 {platform}입니다")

    request_id = str(uuid.uuid4())
    title = f"AutoClip private check {time.strftime('%Y%m%d-%H%M%S')}"
    form = {
        "user": user,
        "platform[]": [platform],
        "title": title,
        "async_upload": "true",
        "request_id": request_id,
        "external_id": f"autoclip:live-verify:{request_id[:8]}",
        **extra,
    }
    headers = up._headers(cfg)
    headers["Idempotency-Key"] = request_id
    import requests
    with video.open("rb") as handle:
        resp = requests.post(
            f"{cfg.base_url}/api/upload",
            headers=headers,
            data=form,
            files={"video": (video.name, handle, "video/mp4")},
            timeout=(30, 900),
        )
    data = up._raise_for_response(resp, "비공개 시험 게시 제출")
    job_id = data.get("job_id")
    rid = data.get("request_id") or request_id
    print(f"OK upload-post: platform={platform} profile={user} request_id={rid} job_id={job_id or '-'}")
    # 상태를 한 차례 기다려 원격이 받았는지 확인한다. 즉시 전부 완료될 필요는 없다
    deadline = time.time() + 120
    last = {}
    while time.time() < deadline:
        last = up.get_status(rid, cfg)
        status = str(last.get("status") or "")
        results = last.get("results") or []
        if status in {"completed", "failed", "partial"} or results:
            break
        time.sleep(5)
    print(f"OK upload-post status={last.get('status') or 'pending'} results={len(last.get('results') or [])}")
    return {"request_id": rid, "job_id": job_id, "me": bool(me), "platform": platform, "user": user}


def verify_bilibili(video: Path) -> dict:
    from backend.services import bilibili_publisher as bili

    cookie = _need("BILIBILI_COOKIE")
    info = bili.verify_cookie(cookie)
    uploaded = bili.upload_video(
        info["cookie"],
        video,
        title=f"AutoClip 비공개 시험 게시 {time.strftime('%Y%m%d-%H%M%S')}",
        description="나만 볼 수 있습니다. scripts/verify_live_publish.py에서 올렸습니다.",
        private=True,
        dtime=None,
    )
    print(f"OK bilibili: nickname={info['nickname']} bvid={uploaded['bvid']} url={uploaded['url']}")
    return uploaded


def main() -> int:
    missing = [name for name in ("UPLOAD_POST_API_KEY", "BILIBILI_COOKIE") if not (os.getenv(name) or "").strip()]
    if missing:
        print("이 기기에서는 아직 실제 게시를 할 수 없습니다. 먼저 환경에 다음을 설정하세요:", file=sys.stderr)
        for name in missing:
            print(f"  {name}", file=sys.stderr)
        print("선택: UPLOAD_POST_USER(기본값 main), UPLOAD_POST_PLATFORM(기본값 youtube)", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="autoclip-live-publish-") as tmp:
        video = Path(tmp) / "private-check.mp4"
        _make_sample(video)
        up = verify_upload_post(video)
        bili = verify_bilibili(video)
    print(f"DONE private upload-post={up['request_id']} bilibili={bili['bvid']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
