"""Tests for the core data structures and their display helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from fetchlark import strings
from fetchlark.core.constants import AUDIO_ONLY_FORMAT_ID
from fetchlark.core.models import (
    DownloadState,
    DownloadTask,
    FormatOption,
    MediaInfo,
    format_duration,
    format_size,
)


@pytest.mark.parametrize(
    ("num_bytes", "expected"),
    [
        (0, "0 B"),
        (512, "512 B"),
        (1024, "1.0 KiB"),
        (1024 * 1024 * 3, "3.0 MiB"),
        (None, strings.SIZE_UNKNOWN),
        (-1, strings.SIZE_UNKNOWN),
    ],
)
def test_format_size(num_bytes: int | None, expected: str) -> None:
    assert format_size(num_bytes) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0:00"),
        (61, "1:01"),
        (3661, "1:01:01"),
        (None, strings.DURATION_UNKNOWN),
        (-5, strings.DURATION_UNKNOWN),
    ],
)
def test_format_duration(seconds: float | None, expected: str) -> None:
    assert format_duration(seconds) == expected


def test_video_format_label_includes_resolution_and_size() -> None:
    option = FormatOption(format_id="137", extension="mp4", height=1080, vcodec="avc1")
    assert option.label.startswith("1080p")
    assert not option.is_audio_only


def test_audio_only_option_labels_itself_without_resolution() -> None:
    option = FormatOption(format_id=AUDIO_ONLY_FORMAT_ID, extension="m4a", acodec="mp4a")
    assert option.is_audio_only
    assert strings.FORMAT_AUDIO_ONLY in option.label


def test_format_without_resolution_falls_back_to_placeholder() -> None:
    option = FormatOption(format_id="0", extension="mp4", vcodec="avc1")
    assert strings.FORMAT_UNKNOWN_RESOLUTION in option.label


def test_media_info_duration_display() -> None:
    info = MediaInfo(url="https://example.com/watch?v=PLACEHOLDER", media_id="x", title="t")
    assert info.duration_display == strings.DURATION_UNKNOWN
    assert MediaInfo(url="u", media_id="x", title="t", duration_seconds=90).duration_display == (
        "1:30"
    )


@pytest.mark.parametrize(
    ("state", "terminal", "active"),
    [
        (DownloadState.QUEUED, False, False),
        (DownloadState.DOWNLOADING, False, True),
        (DownloadState.POSTPROCESSING, False, True),
        (DownloadState.PAUSED, False, False),
        (DownloadState.COMPLETED, True, False),
        (DownloadState.CANCELLED, True, False),
        (DownloadState.FAILED, True, False),
    ],
)
def test_download_state_classification(state: DownloadState, terminal: bool, active: bool) -> None:
    assert state.is_terminal is terminal
    assert state.is_active is active


def test_download_task_percent(tmp_path: Path) -> None:
    task = DownloadTask(
        url="https://example.com/watch?v=PLACEHOLDER",
        destination=tmp_path,
        format_id="137",
        output_template="%(title)s.%(ext)s",
    )
    assert task.percent is None
    task.total_bytes = 200
    task.downloaded_bytes = 50
    assert task.percent == pytest.approx(25.0)
    task.downloaded_bytes = 500
    assert task.percent == pytest.approx(100.0)


def test_download_tasks_get_unique_ids(tmp_path: Path) -> None:
    first = DownloadTask(url="u", destination=tmp_path, format_id="1", output_template="t")
    second = DownloadTask(url="u", destination=tmp_path, format_id="1", output_template="t")
    assert first.task_id != second.task_id
