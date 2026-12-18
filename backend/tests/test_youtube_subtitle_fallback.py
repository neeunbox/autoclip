"""YouTube 예비 자막 전략: 영상은 이미 받았으므로 재시도할 때는 자막만 받고 영상을 다시 내려받지 않는다"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.api.v1 import youtube


class _RecordingYDL:
    calls = []

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def download(self, urls):
        _RecordingYDL.calls.append(self.opts)
        return 0


def test_subtitle_fallbacks_do_not_download_the_video(tmp_path, monkeypatch):
    _RecordingYDL.calls = []
    monkeypatch.setattr(youtube.yt_dlp, "YoutubeDL", _RecordingYDL)
    url = "https://www.youtube.com/watch?v=x"

    assert asyncio.run(youtube._try_download_with_different_formats(url, tmp_path)) == ""
    assert asyncio.run(youtube._try_download_with_different_langs(url, tmp_path)) == ""

    # 형식 3종 + 언어 5묶음, 매번 자막만 내려받아야 한다
    assert len(_RecordingYDL.calls) == 8
    for opts in _RecordingYDL.calls:
        assert opts.get("skip_download") is True
        assert "format" not in opts
