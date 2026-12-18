"""D#739 audit: Screening / ingest failures must preserve specific error codes & user copy instead of degrading to 'unknown'."""
from __future__ import annotations

import pytest

from backend.core.failure_attribution import ModelResponseInvalid
from backend.core.failure_codes import sentence, user_visible_error
from backend.core.quota_precheck import QuotaExhausted
from backend.core.sentry_setup import studio_error_code, studio_failure_context
from backend.pipeline.failures import PipelineFailure
from backend.services.studio.intelligence import VisionRequestError
from backend.utils import download_recovery as dr


def test_download_nonzero_exit_preserves_ingest_connection_error_instead_of_unknown(monkeypatch):
    class FakeYDL:
        def __init__(self, _opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def download(self, _urls):
            return 1

    monkeypatch.setattr(dr.yt_dlp, "YoutubeDL", FakeYDL)
    with pytest.raises(PipelineFailure) as caught:
        dr.download_with_recovery("https://www.bilibili.com/video/BV1xx411c7mD", {})
    err = caught.value
    assert studio_error_code(err) == "connection"
    assert studio_failure_context(err, "screening")["failure_stage"] == "ingest"
    assert user_visible_error(err) != sentence("unknown")
    assert "다운로드가 끝나지 않았습니다" in user_visible_error(err)


def test_extract_info_non_dict_preserves_source_unsupported_instead_of_unknown(monkeypatch):
    class FakeYDL:
        def __init__(self, _opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, _url, download=False):
            return None

    monkeypatch.setattr(dr.yt_dlp, "YoutubeDL", FakeYDL)
    with pytest.raises(PipelineFailure) as caught:
        dr.extract_info_with_recovery("https://www.bilibili.com/video/BV1xx411c7mD", {})
    err = caught.value
    assert studio_error_code(err) == "source_unsupported"
    assert user_visible_error(err) != sentence("unknown")
    assert "동영상 정보를 읽을 수 없습니다" in user_visible_error(err)


def test_screening_model_quota_timeout_and_invalid_response_never_degrade_to_unknown():
    unknown_copy = sentence("unknown")
    for err, expected_code in (
        (QuotaExhausted(quota_precheck="exhausted"), "provider_error"),
        (VisionRequestError("timeout", "비전 모델 응답이 시간 초과"), "timeout"),
        (ModelResponseInvalid("추천 결과의 구조가 올바르지 않습니다. 다시 시도해 주세요"), "invalid_response"),
    ):
        assert studio_error_code(err) == expected_code
        assert user_visible_error(err) != unknown_copy
