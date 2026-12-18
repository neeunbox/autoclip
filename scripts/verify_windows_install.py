#!/usr/bin/env python3
"""Windows 설치 후 스모크: 설치 폴더에 들어 있는 Python으로 실행해 사용자가 실제로 받는 런타임을 검증한다.

네트워크와 모델 key가 필요 없다. 검증 범위:
- 백엔드가 데스크톱 모드로 시작되고 /health를 통과함
- 출처 가드: 자체 Origin은 허용하고, 다른 웹페이지의 쓰기 요청은 거부함
- 내장 ffmpeg로 영상을 생성, 자르기, 탐색할 수 있음(Windows에서 가장 문제가 잦은 부분)
- yt-dlp가 내장 ffmpeg 경로를 얻을 수 있음(링크 가져오기의 영상·음성 병합이 이에 의존)
- provider를 저장하고, 실제 공개 인터뷰와 SRT를 업로드해 전체 파이프라인이 완료되고 H.264/AAC가 산출됨
  모델은 loopback 프로토콜 fixture를 사용하며, 설치 경로를 검증할 뿐 모델의 편집 품질은 주장하지 않는다

사용법(CI가 NSIS 무인 설치 후 호출):
    "<설치 폴더>\\resources\\python\\python.exe" -B scripts\\verify_windows_install.py --resources "<설치 폴더>\\resources"
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from posthog_bundle_check import (  # noqa: E402
    assert_binary_contains_posthog_key,
    assert_packaged_telemetry_identity,
)
# CI 콘솔은 기본이 cp1252라 중국어를 출력하면 바로 죽는다. 데스크톱 쪽은 Rust가 PYTHONUTF8을 주입하므로 여기서 직접 막아 둔다
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

parser = argparse.ArgumentParser()
parser.add_argument("--resources", type=Path, required=True)
parser.add_argument("--report", type=Path)
parser.add_argument("--launch-desktop", action="store_true", help="설치된 데스크톱 exe로 백엔드를 시작")
parser.add_argument('--source-video', type=Path, default=Path(__file__).resolve().parents[1] / 'backend/assets/example/source.mp4')
parser.add_argument('--source-srt', type=Path, default=Path(__file__).resolve().parents[1] / 'backend/assets/example/source.srt')
args = parser.parse_args()
if args.report:
    args.report = args.report.resolve()
args.source_video = args.source_video.resolve(strict=True)
args.source_srt = args.source_srt.resolve(strict=True)
resources = args.resources.resolve(strict=True)
if not Path(sys.executable).resolve().is_relative_to(resources / "python"):
    parser.error("설치 폴더의 python.exe로 실행해야 하며, 개발 환경의 Python으로 실행하면 안 됩니다")

ffmpeg = resources / "ffmpeg" / "ffmpeg.exe"
ffprobe = resources / "ffmpeg" / "ffprobe.exe"
for required in (resources / "backend" / "desktop_main.py", resources / "backend" / "core" / "failure_messages.json", resources / "backend" / "assets" / "fonts" / "NotoSansSC-Medium.ttf", ffmpeg, ffprobe):
    if not required.is_file():
        raise SystemExit(f"설치 폴더에 파일이 없습니다: {required}")

root = Path(tempfile.mkdtemp(prefix="autoclip-win-smoke-"))
os.environ.update(
    AUTOCLIP_APP_DIR=str(root / "data"), AUTOCLIP_DATA_DIR=str(root / "data"),
    AUTOCLIP_DESKTOP_MODE="true", AUTOCLIP_MODE="desktop",
    AUTOCLIP_BUILD_ENVIRONMENT="production",
    DATABASE_URL="sqlite:///" + str(root / "smoke.sqlite").replace("\\", "/"),
    SENTRY_DSN="", PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
    AUTOCLIP_FFMPEG_PATH=str(ffmpeg), AUTOCLIP_FFPROBE_PATH=str(ffprobe),
)
(root / "data").mkdir()
(root / "data" / "privacy.json").write_text('{"crash_reports":false,"analytics":false}', encoding="utf-8")
os.chdir(resources)
sys.path.insert(0, str(resources))
report = {"python": sys.version.split()[0], "resources": str(resources)}
assert_packaged_telemetry_identity()
from windows_python_crt import verify as verify_python_crt
report['python_crt'] = verify_python_crt(resources / 'python')


def step(name):
    print(f"==> {name}", flush=True)


step("내장 ffmpeg 생성, 자르기, 탐색")
source = root / "fixture.mp4"
subprocess.run([str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=3",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3",
                "-c:v", "libx264", "-c:a", "aac", "-shortest", str(source)], check=True, timeout=60)
clip = root / "clip 中文 名.mp4"  # 비 ASCII 파일 이름이 500을 일으킨 적이 있음(#189)
subprocess.run([str(ffmpeg), "-v", "error", "-ss", "1", "-i", str(source), "-t", "1", "-c", "copy", str(clip)],
               check=True, timeout=60)
probe = json.loads(subprocess.run([str(ffprobe), "-v", "error", "-show_format", "-of", "json", str(clip)],
                                  check=True, capture_output=True, text=True, encoding="utf-8").stdout)
assert 0.5 <= float(probe["format"]["duration"]) <= 1.6, probe
report["ffmpeg_clip"] = "passed"

step("yt-dlp가 내장 ffmpeg와 JS 런타임을 얻음")
from backend.utils.ffmpeg_utils import ytdlp_ffmpeg_options  # noqa: E402
from yt_dlp.utils._jsruntime import NodeJsRuntime  # noqa: E402
opts = ytdlp_ffmpeg_options()
assert Path(opts.get("ffmpeg_location", "")).resolve() == ffmpeg.resolve(), opts
node_path = (opts.get("js_runtimes") or {}).get("node", {}).get("path", "")
assert node_path and Path(node_path).resolve().is_relative_to(resources / "python"), opts
node_info = NodeJsRuntime(node_path).info
assert node_info is not None and node_info.supported, node_info
report["ytdlp_ffmpeg"] = "passed"
report["ytdlp_js_runtime"] = f"node {node_info.version}"

step("데스크톱 앱 시작" if args.launch_desktop else "데스크톱 백엔드 시작")
if args.launch_desktop:
    apps = [p for p in resources.parent.glob('*.exe') if 'uninstall' not in p.name.lower()]
    assert len(apps) == 1, f"설치된 앱을 하나로 특정할 수 없습니다: {apps}"
    from windows_desktop_crt import verify
    assert_binary_contains_posthog_key(apps[0], os.environ.get("VITE_PUBLIC_POSTHOG_KEY", ""))
    report['desktop_crt'] = verify(apps[0])
    assert report['desktop_crt']['status'] == 'passed', report['desktop_crt']
    command = [str(apps[0])]
    report['desktop_executable'] = apps[0].name
else:
    command = [sys.executable, "-B", "-m", "backend.desktop_main"]
proc = subprocess.Popen(command, cwd=resources, env=os.environ.copy(),
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
lines, port = [], {}


def pump():
    for line in proc.stdout:
        lines.append(line.rstrip())
        if line.startswith('Backend output: '):
            line = line.removeprefix('Backend output: ')
        if line.startswith("PORT=") and "port" not in port:
            port["port"] = int(line.split("=", 1)[1])


threading.Thread(target=pump, daemon=True).start()
try:
    deadline = time.time() + 90
    while "port" not in port and time.time() < deadline and proc.poll() is None:
        time.sleep(0.5)
    if "port" not in port:
        print("\n".join(lines[-60:]))
        raise SystemExit("데스크톱 백엔드가 90초 안에 PORT=를 출력하지 않았습니다")
    base = f"http://127.0.0.1:{port['port']}"
    with urlopen(base + "/health", timeout=10) as r:
        assert r.status == 200
    with urlopen(base + "/api/v1/projects/", timeout=15) as r:
        assert r.status == 200
    report["backend_health"] = "passed"
    if args.launch_desktop:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL('user32', use_last_error=True)
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        windows = []
        @callback_type
        def inspect_window(handle, _):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            if pid.value == proc.pid and user32.IsWindowVisible(handle):
                windows.append(handle)
            return True
        deadline = time.monotonic() + 15
        while not windows and time.monotonic() < deadline:
            user32.EnumWindows(inspect_window, 0)
            if not windows:
                time.sleep(.5)
        assert windows, "데스크톱 프로그램이 보이는 창을 만들지 않았습니다"
        report['desktop_window'] = 'passed'

    step("출처 가드")
    def post(origin):
        req = Request(base + "/api/v1/settings/privacy", method="PUT", data=b'{"crash_reports":false}',
                      headers={"Content-Type": "application/json", "Origin": origin})
        try:
            with urlopen(req, timeout=10) as r:
                return r.status
        except HTTPError as e:
            return e.code
    assert post("http://tauri.localhost") != 403, "Windows 자체 UI의 Origin이 차단되었습니다"
    assert post("https://evil.example") == 403, "다른 웹페이지의 쓰기 요청이 차단되지 않았습니다"
    report["origin_guard"] = "passed"

    step("provider 저장 후 실제 로컬 영상 처리 완료(loopback 프로토콜 fixture)")
    from installed_video_acceptance import run
    report["installed_video"] = run(base, root, resources, args.source_video, args.source_srt)
except BaseException:
    print("\n".join(lines[-120:]), flush=True)
    raise
finally:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()

print(json.dumps(report, ensure_ascii=False, indent=2))
if args.report:
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
