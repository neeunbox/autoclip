"""
완성된 영상을 Bilibili에 업로드합니다. 설정 방식은 Upload-Post와 같습니다. 키는 이 컴퓨터에만 보관하고 발행 페이지에서 바로 선택합니다.

업로드 단계는 공개된 크리에이터 센터 흐름(preupload → upos 분할 업로드 → web/add/v3)에 맞췄습니다.
나만 보기는 is_only_self, 예약 발행은 dtime을 사용합니다(현재보다 두 시간 이후여야 함).
Douyin / Xiaohongshu / 콰이쇼우에는 이런 업로드 API가 없으므로 여기서 발행되는 척하지 않습니다.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import threading
import time
import urllib.parse
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

from backend.services.publish_common import (
    PublishJobStore,
    clear_secret_json,
    read_secret_json,
    write_secret_json,
)

logger = logging.getLogger(__name__)

CONFIG_FILENAME = "bilibili.json"
REQUIRED_COOKIE_FIELDS = ("SESSDATA", "bili_jct", "DedeUserID")
TITLE_LIMIT = 80
DEFAULT_TID = 21  # 생활 · 일상
SCHEDULE_LEAD_SEC = 2 * 60 * 60
UPOS_LINES: tuple[str, ...] = ("bda2", "tx", "qn")
PARTITIONS: tuple[dict[str, Any], ...] = (
    {"tid": 21, "name": "생활 · 일상"},
    {"tid": 188, "name": "과학기술 · 디지털"},
    {"tid": 201, "name": "지식 · 과학 상식"},
    {"tid": 207, "name": "지식 · 경제·비즈니스"},
    {"tid": 17, "name": "게임 · 싱글 플레이 게임"},
    {"tid": 171, "name": "게임 · e스포츠"},
    {"tid": 181, "name": "영화·드라마 · 이야기"},
    {"tid": 5, "name": "예능"},
    {"tid": 3, "name": "음악"},
    {"tid": 160, "name": "생활 · 종합"},
)
QR_GENERATE_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/generate"
QR_POLL_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/poll"
QR_SESSION_TTL_SEC = 240
_QR_MAX_SESSIONS = 32
_AUTH_CODES = frozenset({-101, -111, -102})
_RISK_CODES = frozenset({21540, 21541, 21542, -352, -412})
_RISK_KEYWORDS = ("验证码", "极验", "风控", "安全验证", "geetest", "captcha", "操作频繁", "请求过于频繁")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
_job_store = PublishJobStore(subdir="bilibili_jobs", provider="bilibili")
_jobs = _job_store.jobs
_jobs_lock = _job_store.lock
_qr_sessions: dict[str, dict[str, Any]] = {}
_qr_lock = threading.Lock()


class BilibiliError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class BilibiliConfig:
    cookie: str = ""
    nickname: str = ""
    uid: str = ""
    source: str = "none"  # env / file / none

    @property
    def configured(self) -> bool:
        return bool(self.cookie)

    def public(self) -> dict[str, Any]:
        return {
            "configured": self.configured,
            "source": self.source,
            "nickname": self.nickname,
            "uid": self.uid,
        }


@dataclass
class BilibiliPublishRequest:
    project_id: str
    clip_id: str
    output_variant_id: str | None = None
    title: str | None = None
    description: str | None = None
    subtitles: bool = True
    title_card: bool = True
    scheduled_date: str | None = None
    timezone: str | None = None
    visibility: str = "private"
    tid: int = DEFAULT_TID


def config_path() -> Path:
    from backend.core.path_utils import get_data_directory
    return get_data_directory() / CONFIG_FILENAME


def parse_cookie(raw: str) -> dict[str, str]:
    """요청 헤더의 Cookie 문자열에서 업로드에 필요한 세 항목을 꺼냅니다. 줄바꿈은 허용하지 않아 요청 헤더에 섞여 들어가는 것을 막습니다."""
    text = (raw or "").strip()
    if text.lower().startswith("cookie:"):
        text = text.split(":", 1)[1].strip()
    parsed: dict[str, str] = {}
    for part in text.split(";"):
        piece = part.strip()
        if not piece or "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key or any(ch in key or ch in value for ch in "\r\n"):
            raise BilibiliError("Cookie 형식이 올바르지 않습니다")
        parsed[key] = value
    missing = [name for name in REQUIRED_COOKIE_FIELDS if not parsed.get(name)]
    if missing:
        raise BilibiliError("Cookie에 다음 항목이 없습니다: " + ", ".join(missing))
    return parsed


def cookie_header(parsed: dict[str, str]) -> str:
    return "; ".join(f"{key}={value}" for key, value in parsed.items())


def load_config() -> BilibiliConfig:
    """환경 변수 BILIBILI_COOKIE가 데이터 디렉터리의 bilibili.json보다 우선합니다."""
    env_cookie = (os.getenv("BILIBILI_COOKIE") or "").strip()
    data = read_secret_json(config_path())
    file_cookie = str(data.get("cookie") or "").strip()
    nickname = str(data.get("nickname") or "").strip()
    uid = str(data.get("uid") or "").strip()
    if env_cookie:
        try:
            parsed = parse_cookie(env_cookie)
        except BilibiliError:
            logger.warning("환경 변수 BILIBILI_COOKIE에 업로드에 필요한 필드가 없습니다")
            return BilibiliConfig(source="none")
        env_uid = parsed.get("DedeUserID", "")
        env_nickname = nickname if (uid and env_uid and uid == env_uid) else ""
        return BilibiliConfig(cookie=cookie_header(parsed), nickname=env_nickname, uid=env_uid, source="env")
    if file_cookie:
        return BilibiliConfig(cookie=file_cookie, nickname=nickname, uid=uid, source="file")
    return BilibiliConfig(source="none")


def save_config(cookie: str, nickname: str, uid: str) -> BilibiliConfig:
    """bilibili.json에 쓰며 권한은 0600입니다. cookie는 이미 검증된 요청 헤더 문자열이어야 합니다."""
    write_secret_json(config_path(), {"cookie": cookie, "nickname": nickname, "uid": uid})
    return load_config()


def clear_config() -> None:
    with _qr_lock:
        _qr_sessions.clear()
    clear_secret_json(config_path())


def _headers(cookie: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "Cookie": cookie,
        "User-Agent": UA,
        "Referer": "https://member.bilibili.com/",
    }
    if extra:
        headers.update(extra)
    return headers


def normalize_tid(tid: int | str | None) -> int:
    """Bilibili 분류 번호를 검증합니다. 빈 값은 기본 생활 분류로 되돌립니다."""
    if tid is None or tid == "":
        return DEFAULT_TID
    try:
        value = int(tid)
    except (TypeError, ValueError) as exc:
        raise BilibiliError(f"유효하지 않은 Bilibili 분류 번호: {tid}", 400) from exc
    if value <= 0 or value > 99999:
        raise BilibiliError(f"유효하지 않은 Bilibili 분류 번호: {tid}", 400)
    return value


def resolve_upos_lines(lines: Sequence[str] | None = None) -> tuple[str, ...]:
    """이번 업로드에서 차례로 시도할 UPOS CDN 라인 목록을 반환합니다."""
    candidates: list[str] = []
    if lines:
        raw_items = list(lines)
    else:
        env_line = (os.getenv("BILIBILI_UPCDN") or "").strip().lower()
        raw_items = ([env_line] if env_line else []) + list(UPOS_LINES)
    for item in raw_items:
        line = str(item or "").strip().lower()
        if line and line not in candidates:
            candidates.append(line)
    return tuple(candidates) or UPOS_LINES


def _api_error(code: Any, message: Any, what: str) -> BilibiliError:
    """Bilibili API 오류 코드를 읽기 쉬운 안내로 바꾸고, 로그인 만료와 Geetest/위험 제어 차단을 명확히 구분합니다."""
    msg = str(message or "").strip()
    lower = msg.lower()
    if code in _AUTH_CODES or "未登录" in msg or "csrf" in lower:
        return BilibiliError("Bilibili 로그인 상태가 만료되었습니다. QR 코드로 다시 로그인하거나 Cookie를 갱신해 주세요.", 401)
    if code in _RISK_CODES or any(keyword in lower for keyword in _RISK_KEYWORDS):
        detail = f"（{msg}）" if msg else ""
        return BilibiliError(
            f"Bilibili에서 보안 인증(Geetest 슬라이더/위험 제어 제한)이 발생했습니다{detail}. "
            "먼저 이 컴퓨터의 브라우저에서 Bilibili 크리에이터 센터(member.bilibili.com)를 열어 인증을 마치거나, 잠시 뒤 다시 시도하거나 QR 코드로 다시 로그인해 주세요.",
            403,
        )
    if code == 21070 or ("重复" in msg and "稿件" in msg):
        return BilibiliError(f"{what} 실패: Bilibili에서 원고 제목 또는 내용이 중복된다고 알렸습니다. 제목을 바꾼 뒤 다시 시도해 주세요.", 400)
    if code == 21015:
        return BilibiliError("Bilibili 예약 발행 시간이 올바르지 않습니다. 현재 시각보다 최소 두 시간 이후로 설정해 주세요.", 400)
    return BilibiliError(msg or f"{what} 실패")


def _json_body(resp: requests.Response, what: str) -> dict[str, Any]:
    if resp.status_code == 412:
        raise BilibiliError(
            "Bilibili에서 요청 위험 제어(HTTP 412)가 발생했습니다. 먼저 브라우저에서 member.bilibili.com을 열거나, 네트워크를 바꾸거나 잠시 뒤 다시 시도해 주세요.",
            403,
        )
    if resp.status_code == 429:
        raise BilibiliError("Bilibili 요청이 너무 잦습니다(HTTP 429). 잠시 뒤 다시 시도해 주세요.", 429)
    try:
        data = resp.json()
    except ValueError as exc:
        if resp.status_code == 401:
            raise BilibiliError("Bilibili 로그인 상태가 만료되었습니다. QR 코드로 다시 로그인하거나 Cookie를 갱신해 주세요.", 401) from exc
        if resp.status_code == 403:
            raise _api_error(-352, f"HTTP {resp.status_code}", what) from exc
        raise BilibiliError(f"{what} 실패(HTTP {resp.status_code})") from exc
    if not isinstance(data, dict):
        if resp.status_code == 401:
            raise BilibiliError("Bilibili 로그인 상태가 만료되었습니다. QR 코드로 다시 로그인하거나 Cookie를 갱신해 주세요.", 401)
        if resp.status_code == 403:
            raise _api_error(-352, f"HTTP {resp.status_code}", what)
        raise BilibiliError(f"{what} 실패")
    if resp.status_code >= 400:
        if resp.status_code == 401:
            raise BilibiliError(str(data.get("message") or "Bilibili 로그인 상태가 만료되었습니다. QR 코드로 다시 로그인하거나 Cookie를 갱신해 주세요."), 401)
        if resp.status_code == 403:
            raise _api_error(-352, data.get("message") or f"HTTP {resp.status_code}", what)
        raise BilibiliError(str(data.get("message") or f"{what} 실패(HTTP {resp.status_code})"))
    return data


def _prune_qr_sessions(now: float) -> None:
    expired = [sid for sid, item in _qr_sessions.items() if now - item["created_at"] > QR_SESSION_TTL_SEC]
    for sid in expired:
        _qr_sessions.pop(sid, None)
    if len(_qr_sessions) >= _QR_MAX_SESSIONS:
        oldest = sorted(_qr_sessions.items(), key=lambda pair: pair[1]["created_at"])
        for sid, _ in oldest[: len(_qr_sessions) - _QR_MAX_SESSIONS + 1]:
            _qr_sessions.pop(sid, None)


def make_qr_data_url(qr_url: str) -> str:
    """로그인 링크를 로컬 PNG data URL로 인코딩하며 외부 QR 코드 서비스에 의존하지 않습니다."""
    import qrcode

    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(qr_url)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def start_qr_login(session: requests.Session | None = None) -> dict[str, Any]:
    """Bilibili에 웹 QR 로그인 코드를 요청하며 세션은 이 컴퓨터의 메모리에만 보관됩니다."""
    http = session or requests.Session()
    try:
        resp = http.get(
            QR_GENERATE_URL,
            headers={"User-Agent": UA, "Referer": "https://passport.bilibili.com/login"},
            timeout=15,
        )
    except requests.RequestException as exc:
        raise BilibiliError(f"Bilibili 로그인 QR 코드 가져오기 실패({type(exc).__name__})") from exc
    data = _json_body(resp, "로그인 QR 코드 가져오기")
    if data.get("code") != 0:
        raise _api_error(data.get("code"), data.get("message"), "로그인 QR 코드 가져오기")
    info = data.get("data") if isinstance(data.get("data"), dict) else {}
    qr_url = str(info.get("url") or "").strip()
    qrcode_key = str(info.get("qrcode_key") or "").strip()
    if not qr_url or not qrcode_key:
        raise BilibiliError("로그인 QR 코드 가져오기 실패: Bilibili가 유효한 QR 코드 데이터를 반환하지 않았습니다")
    qr_image = make_qr_data_url(qr_url)
    session_id = uuid.uuid4().hex
    now = time.monotonic()
    with _qr_lock:
        _prune_qr_sessions(now)
        _qr_sessions[session_id] = {"qrcode_key": qrcode_key, "created_at": now}
    return {
        "ok": True,
        "session_id": session_id,
        "qr_url": qr_url,
        "qr_image": qr_image,
        "expires_in": 180,
    }


def _extract_qr_cookies(resp: requests.Response, info: dict[str, Any], session: requests.Session | None = None) -> dict[str, str]:
    """Set-Cookie 응답 헤더, Session CookieJar, 콜백 URL 파라미터에서 업로드에 필요한 세 Cookie 필드를 추출합니다."""
    merged: dict[str, str] = {}
    url_text = str(info.get("url") or "").strip()
    if url_text:
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url_text).query)
        for key, values in query.items():
            if values and values[0]:
                merged[key] = values[0]
    for source in (getattr(session, "cookies", None), getattr(resp, "cookies", None)):
        if source is None:
            continue
        if hasattr(source, "get_dict"):
            for key, value in source.get_dict().items():
                if value:
                    merged[str(key)] = str(value)
        elif isinstance(source, dict):
            for key, value in source.items():
                if value:
                    merged[str(key)] = str(value)
    return parse_cookie(cookie_header(merged))


def poll_qr_login(session_id: str, session: requests.Session | None = None) -> dict[str, Any]:
    """Bilibili QR 스캔 상태를 폴링하고, 확인되면 자동으로 검증해 Cookie를 저장합니다(Cookie는 프런트엔드에 돌려주지 않음)."""
    sid = (session_id or "").strip()
    with _qr_lock:
        entry = _qr_sessions.get(sid)
    if not entry:
        raise BilibiliError("QR 스캔 세션이 없거나 만료되었습니다. QR 코드를 다시 생성해 주세요.", 404)
    if time.monotonic() - entry["created_at"] > QR_SESSION_TTL_SEC:
        with _qr_lock:
            _qr_sessions.pop(sid, None)
        return {"ok": True, "status": "expired", "message": "QR 코드가 만료되었습니다. 새로 고친 뒤 다시 시도해 주세요."}
    http = session or requests.Session()
    try:
        resp = http.get(
            QR_POLL_URL,
            params={"qrcode_key": entry["qrcode_key"]},
            headers={"User-Agent": UA, "Referer": "https://passport.bilibili.com/login"},
            timeout=15,
        )
    except requests.RequestException as exc:
        raise BilibiliError(f"QR 스캔 상태 조회 실패({type(exc).__name__})") from exc
    data = _json_body(resp, "QR 스캔 상태 조회")
    if data.get("code") != 0:
        raise _api_error(data.get("code"), data.get("message"), "QR 스캔 상태 조회")
    info = data.get("data") if isinstance(data.get("data"), dict) else {}
    poll_code = info.get("code")
    if poll_code == 86101:
        return {"ok": True, "status": "pending", "message": "Bilibili 앱에서 QR 스캔 대기 중"}
    if poll_code == 86090:
        return {"ok": True, "status": "scanned", "message": "스캔되었습니다. 휴대폰 Bilibili 앱에서 로그인을 확인해 주세요"}
    if poll_code == 86038:
        with _qr_lock:
            _qr_sessions.pop(sid, None)
        return {"ok": True, "status": "expired", "message": "QR 코드가 만료되었습니다. 새로 고친 뒤 다시 시도해 주세요."}
    if poll_code == 0:
        with _qr_lock:
            _qr_sessions.pop(sid, None)
        parsed = _extract_qr_cookies(resp, info, session=http)
        account = verify_cookie(cookie_header(parsed), session=http)
        cfg = save_config(account["cookie"], account["nickname"], account["uid"])
        payload: dict[str, Any] = {"ok": True, "status": "confirmed", **cfg.public()}
        if cfg.source == "env":
            payload["note"] = "파일에는 저장했지만 현재 프로세스는 환경 변수 BILIBILI_COOKIE 를 쓰는 중"
            payload["saved_fallback"] = {"nickname": account["nickname"], "uid": account["uid"]}
        return payload
    raise _api_error(poll_code, info.get("message"), "QR 로그인")


def verify_cookie(raw: str, session: requests.Session | None = None) -> dict[str, str]:
    """Bilibili nav API로 로그인 상태를 확인하고 닉네임을 반환합니다. cookie는 로그에 쓰지 않습니다."""
    parsed = parse_cookie(raw)
    header = cookie_header(parsed)
    try:
        resp = (session or requests.Session()).get(
            "https://api.bilibili.com/x/web-interface/nav",
            headers=_headers(header, {"Referer": "https://www.bilibili.com/"}),
            timeout=15,
        )
    except requests.exceptions.SSLError:
        raise BilibiliError("Bilibili TLS/SSL 인증서 검증에 실패했습니다. 시스템 프록시나 네트워크 환경을 확인한 뒤 다시 시도해 주세요", 502) from None
    except requests.RequestException:
        raise BilibiliError("Bilibili API에 연결할 수 없습니다. 네트워크나 프록시 설정을 확인한 뒤 다시 시도해 주세요", 502) from None
    data = _json_body(resp, "Cookie 검증")
    info = data.get("data") if isinstance(data.get("data"), dict) else {}
    if data.get("code") != 0 or not info.get("isLogin"):
        raise BilibiliError("Cookie가 유효하지 않거나 만료되었습니다", 401)
    nickname = str(info.get("uname") or "").strip() or "Bilibili"
    uid = str(info.get("mid") or parsed["DedeUserID"])
    return {"cookie": header, "nickname": nickname, "uid": uid}


def schedule_unix(scheduled_date: str | None, timezone_name: str | None, now: float | None = None) -> int | None:
    """로컬 시간을 Unix 초로 변환합니다. Bilibili 예약 발행은 현재보다 두 시간 이후여야 합니다."""
    if not scheduled_date:
        return None
    text = scheduled_date.strip()
    if len(text) == 16:
        text += ":00"
    try:
        when = datetime.fromisoformat(text)
    except ValueError as exc:
        raise BilibiliError("보낼 시간을 고르세요") from exc
    if when.tzinfo is None:
        try:
            zone = ZoneInfo(timezone_name or "UTC")
        except Exception as exc:
            raise BilibiliError(f"알 수 없는 시간대: {timezone_name or ''}") from exc
        when = when.replace(tzinfo=zone)
    stamp = int(when.timestamp())
    current = time.time() if now is None else now
    if stamp < current + SCHEDULE_LEAD_SEC:
        raise BilibiliError("Bilibili 예약은 지금으로부터 2시간 이후여야 합니다.")
    return stamp


def build_submit(
    *,
    title: str,
    description: str,
    private: bool,
    dtime: int | None,
    csrf: str,
    filename: str,
    cid: int,
    tid: int = DEFAULT_TID,
    cover: str = "",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    text = title.strip()[:TITLE_LIMIT].rstrip() or "클립"
    cover_url = (cover or "").strip()
    body: dict[str, Any] = {
        "copyright": 1,
        "videos": [{"filename": filename, "title": text, "desc": "", "cid": cid}],
        "cover": cover_url,
        "cover43": cover_url,
        "title": text,
        "tid": tid,
        "tag": ",".join(tag.replace(",", " ") for tag in (tags or [])[:10]) or "일상",
        "desc_format_id": 9999,
        "desc": (description or "")[:2000],
        "recreate": -1,
        "dynamic": "",
        "interactive": 0,
        "act_reserve_create": 0,
        "no_disturbance": 0,
        "no_reprint": 1,
        "subtitle": {"open": 0, "lan": ""},
        "dolby": 0,
        "lossless_music": 0,
        "up_selection_reply": False,
        "up_close_reply": False,
        "up_close_danmu": False,
        "web_os": 3,
        "csrf": csrf,
    }
    if private:
        body["is_only_self"] = 1
    if dtime:
        body["dtime"] = dtime
    return body


def extract_cover_jpeg(video_path: Path, at_sec: float = 0.5) -> bytes:
    """완성된 영상에서 JPEG 한 프레임을 캡처합니다. 업로드에는 이 이미지로 표지를 올려야 하며, 빈 표지는 크리에이터 센터에서 차단됩니다."""
    from backend.services.cover import extract_frame_jpeg

    try:
        return extract_frame_jpeg(Path(video_path), at_sec=at_sec)
    except Exception as exc:  # noqa: BLE001
        raise BilibiliError(str(exc) or "완성된 영상에서 표지 캡처 실패") from exc


def upload_cover(
    cookie: str,
    jpeg: bytes,
    *,
    session: requests.Session | None = None,
) -> str:
    """POST /x/vu/web/cover/up, 표지 URL을 반환합니다."""
    if not jpeg:
        raise BilibiliError("표지가 비어 있습니다")
    parsed = parse_cookie(cookie)
    header = cookie_header(parsed)
    data_uri = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    resp = (session or requests.Session()).post(
        "https://member.bilibili.com/x/vu/web/cover/up",
        headers=_headers(header, {"Content-Type": "application/x-www-form-urlencoded"}),
        params={"ts": int(time.time() * 1000)},
        data={"csrf": parsed["bili_jct"], "cover": data_uri},
        timeout=60,
    )
    result = _json_body(resp, "표지 업로드")
    if result.get("code") != 0:
        raise _api_error(result.get("code"), result.get("message"), "표지 업로드")
    info = result.get("data") if isinstance(result.get("data"), dict) else {}
    url = str(info.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        raise BilibiliError("표지 업로드가 주소를 반환하지 않았습니다")
    return url


def _upload_url(preupload: dict[str, Any]) -> str:
    endpoint = str(preupload.get("endpoint") or "")
    if endpoint.startswith("//"):
        endpoint = "https:" + endpoint
    endpoint = endpoint.rstrip("/")
    upos = str(preupload.get("upos_uri") or "").removeprefix("upos://").lstrip("/")
    if not endpoint or not upos:
        raise BilibiliError("사전 업로드가 업로드 주소를 반환하지 않았습니다")
    return f"{endpoint}/{upos}"


def _upload_via_line(
    http: requests.Session,
    header: str,
    path: Path,
    size: int,
    upcdn: str,
) -> tuple[str, int]:
    """단일 UPOS CDN 라인으로 preupload + 분할 업로드 + 병합을 완료하고 (filename, biz_id)를 반환합니다."""
    pre = http.get(
        "https://member.bilibili.com/preupload",
        headers=_headers(header),
        params={
            "name": path.name,
            "size": size,
            "r": "upos",
            "profile": "ugcfx/bup",
            "ssl": 0,
            "version": "2.14.0",
            "build": "2140000",
            "upcdn": upcdn,
            "probe_version": "20221109",
        },
        timeout=30,
    )
    preupload = _json_body(pre, "사전 업로드")
    if preupload.get("code") not in (None, 0):
        raise _api_error(preupload.get("code"), preupload.get("message"), "사전 업로드")
    if preupload.get("OK") != 1:
        raise _api_error(preupload.get("code"), preupload.get("message"), "사전 업로드")
    url = _upload_url(preupload)
    auth = str(preupload.get("auth") or "")
    if not auth:
        raise BilibiliError("사전 업로드가 자격 증명을 반환하지 않았습니다")
    chunk_size = int(preupload.get("chunk_size") or 10485760)
    biz_id = int(preupload["biz_id"])
    init = http.post(
        url,
        headers=_headers(header, {"X-Upos-Auth": auth}),
        params={
            "uploads": "",
            "output": "json",
            "profile": "ugcfx/bup",
            "filesize": size,
            "partsize": chunk_size,
            "biz_id": biz_id,
        },
        timeout=30,
    )
    started = _json_body(init, "업로드 시작")
    if started.get("OK") != 1 or not started.get("upload_id"):
        raise BilibiliError(str(started.get("message") or "업로드 시작 실패"))
    upload_id = started["upload_id"]
    chunks = max(1, (size + chunk_size - 1) // chunk_size)
    with path.open("rb") as handle:
        for index in range(chunks):
            blob = handle.read(chunk_size)
            offset = index * chunk_size
            put = http.put(
                url,
                headers={"X-Upos-Auth": auth},
                params={
                    "partNumber": index + 1,
                    "uploadId": upload_id,
                    "chunk": index,
                    "chunks": chunks,
                    "size": len(blob),
                    "start": offset,
                    "end": offset + len(blob),
                    "total": size,
                },
                data=blob,
                timeout=120,
            )
            text = (put.text or "").strip()
            if put.status_code == 401:
                raise BilibiliError("Bilibili 로그인 상태가 만료되었습니다. QR 코드로 다시 로그인하거나 Cookie를 갱신해 주세요.", 401)
            if put.status_code in (403, 412):
                raise _api_error(-352, text or f"HTTP {put.status_code}", "분할 업로드")
            if put.status_code == 429:
                raise BilibiliError("Bilibili 요청이 너무 잦습니다(HTTP 429). 잠시 뒤 다시 시도해 주세요.", 429)
            if put.status_code >= 400 or (text and text != "MULTIPART_PUT_SUCCESS"):
                raise BilibiliError(f"분할 업로드 실패: {text or put.status_code}")
    merged = http.post(
        url,
        headers=_headers(header, {"X-Upos-Auth": auth, "Content-Type": "application/json"}),
        params={
            "output": "json",
            "name": path.name,
            "profile": "ugcfx/bup",
            "uploadId": upload_id,
            "biz_id": biz_id,
        },
        json={"parts": [{"partNumber": i, "eTag": "etag"} for i in range(1, chunks + 1)]},
        timeout=60,
    )
    done = _json_body(merged, "분할 병합")
    if done.get("OK") != 1:
        raise BilibiliError(str(done.get("message") or "분할 병합 실패"))
    key = str(done.get("key") or preupload.get("upos_uri") or "")
    filename = os.path.splitext(key.removeprefix("upos://").lstrip("/"))[0]
    if not filename:
        raise BilibiliError("분할 병합이 파일 이름을 반환하지 않았습니다")
    return filename, biz_id


def upload_video(
    cookie: str,
    video_path: Path,
    *,
    title: str,
    description: str,
    private: bool,
    dtime: int | None,
    session: requests.Session | None = None,
    cover_jpeg: bytes | None = None,
    project_id: str | None = None,
    clip_id: str | None = None,
    tags: list[str] | None = None,
    tid: int = DEFAULT_TID,
    lines: Sequence[str] | None = None,
) -> dict[str, Any]:
    """mp4 하나를 Bilibili에 업로드하고 bvid / aid / line / tid를 반환합니다.

    UPOS 라인은 bda2 → tx → qn 순으로 자동 장애 조치합니다(인증 실패나 위험 제어 차단은 무작정 재시도하지 않고 바로 오류를 냅니다).
    표지: 호출자가 넘긴 디자인 표지 / 이미 저장된 표지를 우선 사용하고, 없으면 영상에서 프레임을 캡처합니다.
    표지 단계가 어디서 실패해도 업로드를 막지 않습니다.
    """
    parsed = parse_cookie(cookie)
    header = cookie_header(parsed)
    target_tid = normalize_tid(tid)
    path = Path(video_path)
    size = path.stat().st_size
    if size <= 0:
        raise BilibiliError("완성된 영상이 비어 있습니다")
    http = session or requests.Session()
    filename = ""
    biz_id = 0
    used_line = ""
    line_errors: list[str] = []
    for upcdn in resolve_upos_lines(lines):
        try:
            filename, biz_id = _upload_via_line(http, header, path, size, upcdn)
            used_line = upcdn
            break
        except BilibiliError as exc:
            if exc.status_code in (401, 403, 429):
                raise
            logger.warning("Bilibili UPOS 라인 %s 업로드 실패, 라인 전환 시도: %s", upcdn, exc)
            line_errors.append(f"{upcdn}: {exc}")
        except requests.RequestException as exc:
            logger.warning("Bilibili UPOS 라인 %s 네트워크 이상, 라인 전환 시도: %s", upcdn, type(exc).__name__)
            line_errors.append(f"{upcdn}: {type(exc).__name__}")
    if not used_line:
        raise BilibiliError(f"Bilibili 영상 업로드 실패, 모든 라인을 시도했습니다({'; '.join(line_errors)})")
    cover_url = ""
    try:
        jpeg = cover_jpeg
        if not jpeg and project_id and clip_id:
            from backend.services.cover import ensure_publish_cover_jpeg
            jpeg = ensure_publish_cover_jpeg(project_id, clip_id, platform="bilibili", video_path=path)
        if not jpeg:
            jpeg = extract_cover_jpeg(path)
        cover_url = upload_cover(cookie, jpeg, session=http)
    except BilibiliError as exc:
        # 표지 실패가 업로드를 막지 않음: 대부분의 계정은 크리에이터 센터에서 빈 표지를 받아주며, 플랫폼이 자동으로 프레임을 캡처합니다.
        logger.warning("Bilibili 표지 미업로드, 업로드 계속 진행: %s", exc)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Bilibili 표지 미업로드, 업로드 계속 진행: %s", exc)
    body = build_submit(
        title=title,
        description=description,
        private=private,
        dtime=dtime,
        csrf=parsed["bili_jct"],
        filename=filename,
        cid=biz_id,
        tid=target_tid,
        cover=cover_url,
        tags=tags,
    )
    submitted = http.post(
        "https://member.bilibili.com/x/vu/web/add/v3",
        headers=_headers(header, {"Content-Type": "application/json"}),
        params={"csrf": parsed["bili_jct"], "ts": int(time.time() * 1000)},
        json=body,
        timeout=60,
    )
    result = _json_body(submitted, "업로드")
    if result.get("code") != 0:
        raise _api_error(result.get("code"), result.get("message"), "업로드")
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    bvid = str(data.get("bvid") or "")
    aid = data.get("aid")
    if not bvid:
        raise BilibiliError("업로드가 BV 번호를 반환하지 않았습니다")
    return {"bvid": bvid, "aid": aid, "url": f"https://www.bilibili.com/video/{bvid}", "line": used_line, "tid": target_tid}


def _write_record(project_id: str, record: dict[str, Any]) -> None:
    from backend.services.upload_post_publisher import records_dir
    path = records_dir(project_id) / f"{record['request_id']}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def publish_clip(req: BilibiliPublishRequest, session: requests.Session | None = None) -> dict[str, Any]:
    """Bilibili 가로형 완성본을 렌더링한 뒤(캐시에 있으면 다시 렌더링하지 않음) 업로드합니다."""
    from backend.services.publish_export import ExportRequest, export_clip, load_clip_meta

    cfg = load_config()
    if not cfg.configured:
        raise BilibiliError("아직 Bilibili 계정을 설정하지 않음")
    target_tid = normalize_tid(req.tid)
    dtime = schedule_unix(req.scheduled_date, req.timezone)
    variant_cover = None
    if req.output_variant_id:
        from backend.services.studio import publish_kit
        from backend.services.studio.publishing import output_variant_meta
        clip = output_variant_meta(req.project_id, req.output_variant_id)
        if clip.get('strategy_id') != 'bilibili':
            raise BilibiliError('Bilibili 가로형 완성본 버전을 선택한 뒤 업로드해 주세요')
        variant_cover,_ = publish_kit.cover_file(req.project_id,clip['studio_job_id'],clip['strategy_id'],req.output_variant_id)
        export = {'ok': True, 'path': clip['video_path'], 'preset': clip['strategy_id']}
    else:
        clip = load_clip_meta(req.project_id, req.clip_id)
        export = export_clip(ExportRequest(
            project_id=req.project_id,
            clip_id=req.clip_id,
            preset="bilibili",
            subtitles=req.subtitles,
            title_card=req.title_card,
        ))
    post = clip.get("post") or {}
    title = (req.title or post.get("title") or clip.get("generated_title") or clip.get("title") or clip.get("outline") or f"클립 {req.clip_id}").strip()
    if not title:
        title = f"클립 {req.clip_id}"
    description = req.description if req.description is not None else post.get("description", "")
    video_path = Path(export["path"])
    dtime = schedule_unix(req.scheduled_date, req.timezone)
    uploaded = upload_video(
        cfg.cookie,
        video_path,
        title=title,
        description=description or "",
        private=req.visibility != "public",
        dtime=dtime,
        session=session,
        project_id=req.project_id,
        clip_id=None if req.output_variant_id else req.clip_id,
        cover_jpeg=variant_cover.read_bytes() if variant_cover else None,
        tags=post.get("tags") or None,
        tid=target_tid,
    )
    request_id = str(uuid.uuid4())
    record = {
        "request_id": request_id,
        "provider": "bilibili",
        "job_id": str(uploaded.get("aid") or ""),
        "project_id": req.project_id,
        "clip_id": req.clip_id,
        "platforms": ["bilibili"],
        "title": title[:TITLE_LIMIT],
        "tid": uploaded.get("tid", normalize_tid(req.tid)),
        "line": uploaded.get("line"),
        "preset": export.get("preset", "bilibili"),
        "path": str(video_path),
        **({"studio_job_id": clip["studio_job_id"], "revision": clip["revision"]} if clip.get("source_type") == "studio" else {}),
        "scheduled_date": req.scheduled_date,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "status": "scheduled" if dtime else "completed",
        "bvid": uploaded["bvid"],
        "aid": uploaded.get("aid"),
        "url": uploaded["url"],
    }
    _write_record(req.project_id, record)
    return record


def cancel_record(project_id: str, request_id: str, session: requests.Session | None = None) -> dict[str, Any]:
    """아직 시각이 되지 않은 Bilibili 예약 원고를 취소합니다. 이미 공개된 것은 여기서 삭제하지 않습니다."""
    from backend.services.upload_post_publisher import records_dir

    path = records_dir(project_id) / f"{request_id}.json"
    if not path.exists():
        raise BilibiliError("이 발행 기록이 없습니다", 404)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BilibiliError(f"이 발행 기록을 읽을 수 없습니다: {exc}") from exc
    if not isinstance(record, dict) or record.get("provider") != "bilibili":
        raise BilibiliError("이 발행 기록이 없습니다", 404)
    if record.get("status") != "scheduled":
        raise BilibiliError("아직 발행되지 않은 예약만 취소할 수 있습니다")
    aid = str(record.get("aid") or record.get("job_id") or "").strip()
    if not aid:
        raise BilibiliError("이 예약에는 원격 번호가 없어 취소할 수 없습니다")
    cfg = load_config()
    if not cfg.configured:
        raise BilibiliError("아직 Bilibili 계정을 설정하지 않음")
    parsed = parse_cookie(cfg.cookie)
    resp = (session or requests.Session()).post(
        "https://member.bilibili.com/x/web/archive/delete",
        headers=_headers(cookie_header(parsed)),
        data={"aid": aid, "csrf": parsed["bili_jct"]},
        timeout=30,
    )
    data = _json_body(resp, "예약 취소")
    if data.get("code") not in (0, None):
        raise _api_error(data.get("code"), data.get("message"), "예약 취소")
    record["status"] = "cancelled"
    record["cancelled_at"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "request_id": request_id, "status": "cancelled"}


_remember_job = _job_store.remember
_read_job = _job_store.read


def start_publish(req: BilibiliPublishRequest) -> dict[str, Any]:
    return _job_store.start(req, _run_job, _remember_job, "bilibili")


def _run_job(job_id: str, req: BilibiliPublishRequest) -> None:
    job = _read_job(job_id) or {"job_id": job_id, "project_id": req.project_id, "clip_id": req.clip_id}
    job.update(status="running", stage="export")
    _remember_job(job)
    try:
        record = publish_clip(req)
        job.update(
            status=record["status"],
            stage="submitted",
            request_id=record["request_id"],
            results=[{"platform": "bilibili", "success": True, "url": record.get("url"), "message": record.get("bvid")}],
        )
    except BilibiliError as exc:
        from backend.core.log_redaction import redact_text

        logger.warning("Bilibili 업로드 미완료: status=%s reason=%s", exc.status_code, redact_text(str(exc))[:200])
        job.update(status="failed", error=str(exc)[:500])
    except Exception as exc:
        logger.exception("Bilibili 업로드 실패")
        job.update(status="failed", error=str(exc)[:500])
    _remember_job(job)


def get_publish_job(job_id: str) -> dict[str, Any] | None:
    job, _ = _job_store.get_with_restart_guard(job_id, _read_job, _remember_job, require_provider=True)
    return job
