"""Tests for choosing a format and translating it into a yt-dlp specification."""

from __future__ import annotations

import pytest

from conftest import SAMPLE_PAYLOAD
from fetchlark.core.constants import AUDIO_ONLY_FORMAT_ID
from fetchlark.core.errors import ExtractionFailed
from fetchlark.core.extractor import build_format_spec, enumerate_formats, select_format
from fetchlark.core.models import FormatOption

FORMATS = enumerate_formats(SAMPLE_PAYLOAD)


def test_video_only_stream_is_paired_with_best_audio() -> None:
    option = FormatOption(format_id="137", extension="mp4", vcodec="avc1", acodec="none")
    assert build_format_spec(option) == "137+bestaudio/137"


def test_combined_stream_is_requested_alone() -> None:
    option = FormatOption(format_id="18", extension="mp4", vcodec="avc1", acodec="mp4a")
    assert build_format_spec(option) == "18"


def test_audio_only_sentinel_maps_to_best_audio() -> None:
    option = FormatOption(format_id=AUDIO_ONLY_FORMAT_ID, extension="m4a", acodec="mp4a")
    assert build_format_spec(option) == "bestaudio/best"


def test_select_by_exact_identifier() -> None:
    assert select_format(FORMATS, format_id="136").height == 720


def test_select_by_unknown_identifier_fails() -> None:
    with pytest.raises(ExtractionFailed):
        select_format(FORMATS, format_id="does-not-exist")


def test_select_defaults_to_best_video() -> None:
    assert select_format(FORMATS).height == 1080


def test_select_respects_a_height_ceiling() -> None:
    assert select_format(FORMATS, max_height=720).height == 720
    assert select_format(FORMATS, max_height=1440).height == 1080


def test_select_below_every_available_height_falls_back_to_the_smallest() -> None:
    assert select_format(FORMATS, max_height=144).height == 720


def test_select_audio_only() -> None:
    assert select_format(FORMATS, audio_only=True).format_id == AUDIO_ONLY_FORMAT_ID


def test_select_audio_only_when_none_is_offered() -> None:
    video_only = (FormatOption(format_id="1", extension="mp4", vcodec="avc1"),)
    with pytest.raises(ExtractionFailed):
        select_format(video_only, audio_only=True)


def test_select_from_audio_only_list_returns_the_single_entry() -> None:
    audio = (FormatOption(format_id="140", extension="m4a", acodec="mp4a"),)
    assert select_format(audio).format_id == "140"


def test_select_from_an_empty_list_fails() -> None:
    with pytest.raises(ExtractionFailed):
        select_format(())
