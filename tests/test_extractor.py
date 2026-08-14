"""Tests for metadata extraction and format enumeration.

Every yt-dlp call is replaced by the ``fake_ydl`` double; nothing here reaches
the network.
"""

from __future__ import annotations

from typing import Any

import pytest
from yt_dlp.utils import DownloadError, ExtractorError, UnsupportedError

from conftest import SAMPLE_PAYLOAD, FakeYoutubeDL
from fetchlark.core.constants import AUDIO_ONLY_FORMAT_ID
from fetchlark.core.errors import ExtractionFailed, NetworkError, UnsupportedURL
from fetchlark.core.extractor import (
    enumerate_formats,
    extraction_options,
    fetch_media_info,
    media_info_from_payload,
)

PLACEHOLDER_URL = "https://example.com/watch?v=PLACEHOLDER"


def test_extraction_options_never_download() -> None:
    options = extraction_options()
    assert options["skip_download"] is True
    assert options["quiet"] is True


def test_fetch_media_info_maps_payload(fake_ydl: type[FakeYoutubeDL]) -> None:
    info = fetch_media_info(PLACEHOLDER_URL)

    assert info.url == PLACEHOLDER_URL
    assert info.title == "Openly Licensed Sample"
    assert info.uploader == "Example Publisher"
    assert info.duration_seconds == 125.0
    assert info.extractor == "Generic"
    assert fake_ydl.instances[0].extract_calls == [(PLACEHOLDER_URL, False)]


def test_fetch_media_info_passes_extra_options(fake_ydl: type[FakeYoutubeDL]) -> None:
    fetch_media_info(PLACEHOLDER_URL, options={"retries": 9})
    assert fake_ydl.instances[0].options["retries"] == 9


def test_enumerate_formats_orders_video_and_appends_audio_only() -> None:
    formats = enumerate_formats(SAMPLE_PAYLOAD)

    assert [option.format_id for option in formats] == ["137", "136", AUDIO_ONLY_FORMAT_ID]
    assert [option.height for option in formats[:2]] == [1080, 720]
    assert formats[-1].is_audio_only


def test_enumerate_formats_uses_approximate_size_when_exact_is_absent() -> None:
    formats = enumerate_formats(SAMPLE_PAYLOAD)
    by_id = {option.format_id: option for option in formats}
    assert by_id["136"].filesize_bytes == 25_000_000


def test_enumerate_formats_drops_streams_without_any_track() -> None:
    assert all(option.format_id != "sb0" for option in enumerate_formats(SAMPLE_PAYLOAD))


def test_enumerate_formats_without_audio_returns_video_only() -> None:
    payload: dict[str, Any] = {
        "formats": [
            {"format_id": "1", "ext": "mp4", "vcodec": "avc1", "acodec": "none", "height": 480}
        ]
    }
    formats = enumerate_formats(payload)
    assert [option.format_id for option in formats] == ["1"]


def test_enumerate_formats_handles_missing_formats_key() -> None:
    assert enumerate_formats({}) == ()


def test_media_info_from_payload_falls_back_for_missing_fields() -> None:
    info = media_info_from_payload(PLACEHOLDER_URL, {})
    assert info.media_id == ""
    assert info.uploader is None
    assert info.thumbnail_url is None
    assert info.formats == ()


def test_unsupported_url_is_translated(fake_ydl: type[FakeYoutubeDL]) -> None:
    fake_ydl.error = UnsupportedError(PLACEHOLDER_URL)
    with pytest.raises(UnsupportedURL):
        fetch_media_info(PLACEHOLDER_URL)


def test_transport_wording_is_translated_to_network_error(fake_ydl: type[FakeYoutubeDL]) -> None:
    fake_ydl.error = DownloadError("The read operation timed out")
    with pytest.raises(NetworkError):
        fetch_media_info(PLACEHOLDER_URL)


def test_other_extractor_failures_become_extraction_failed(
    fake_ydl: type[FakeYoutubeDL],
) -> None:
    fake_ydl.error = ExtractorError("Unable to parse the response")
    with pytest.raises(ExtractionFailed):
        fetch_media_info(PLACEHOLDER_URL)


def test_os_errors_become_network_errors(fake_ydl: type[FakeYoutubeDL]) -> None:
    fake_ydl.error = OSError("connection refused")
    with pytest.raises(NetworkError):
        fetch_media_info(PLACEHOLDER_URL)


def test_missing_payload_becomes_extraction_failed(fake_ydl: type[FakeYoutubeDL]) -> None:
    fake_ydl.payload = None
    with pytest.raises(ExtractionFailed):
        fetch_media_info(PLACEHOLDER_URL)
