"""Tests for the download engine: options, progress, cancellation and errors."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from yt_dlp.utils import DownloadError, UnsupportedError

from conftest import FakeDownloadYoutubeDL
from fetchlark.core.downloader import (
    download_options,
    progress_from_hook,
    run_download,
)
from fetchlark.core.errors import DiskFull, DownloadFailed, NetworkError, UnsupportedURL
from fetchlark.core.models import DownloadState, DownloadTask, ProgressUpdate

PLACEHOLDER_URL = "https://example.com/watch?v=PLACEHOLDER"


@pytest.fixture
def task(tmp_path: Path) -> DownloadTask:
    return DownloadTask(
        url=PLACEHOLDER_URL,
        destination=tmp_path / "out",
        format_id="137",
        output_template="%(title)s.%(ext)s",
        title="Openly Licensed Sample",
    )


def test_progress_from_hook_maps_a_downloading_sample() -> None:
    update = progress_from_hook(
        "abc",
        {
            "status": "downloading",
            "downloaded_bytes": 500,
            "total_bytes": 1000,
            "speed": 250.0,
            "eta": 2,
            "filename": "/tmp/out.mp4.part",
        },
    )
    assert update.state is DownloadState.DOWNLOADING
    assert update.percent == pytest.approx(50.0)
    assert update.eta_display == "0:02"
    assert "/s" in update.speed_display


def test_progress_from_hook_uses_the_estimate_when_the_total_is_absent() -> None:
    update = progress_from_hook("abc", {"status": "downloading", "total_bytes_estimate": 900.0})
    assert update.total_bytes == 900


def test_progress_from_hook_maps_terminal_statuses() -> None:
    assert progress_from_hook("a", {"status": "finished"}).state is DownloadState.POSTPROCESSING
    assert progress_from_hook("a", {"status": "error"}).state is DownloadState.FAILED


def test_progress_without_numbers_reports_placeholders() -> None:
    update = ProgressUpdate(task_id="a", state=DownloadState.QUEUED)
    assert update.percent is None
    assert update.speed_display == "--"
    assert update.eta_display == "--"


def test_download_options_target_the_destination_and_allow_resuming(task: DownloadTask) -> None:
    options = download_options(
        task,
        format_spec="137+bestaudio/137",
        audio_only=False,
        progress_hooks=[],
        postprocessor_hooks=[],
    )
    assert options["format"] == "137+bestaudio/137"
    assert options["paths"] == {"home": str(task.destination)}
    assert options["outtmpl"] == task.output_template
    assert options["continuedl"] is True
    assert options["merge_output_format"] == "mp4"


def test_successful_download_reports_progress_and_the_output_path(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL], tmp_path: Path
) -> None:
    fake_download_ydl.events = [
        {"status": "downloading", "downloaded_bytes": 100, "total_bytes": 200, "speed": 50.0},
        {"status": "downloading", "downloaded_bytes": 200, "total_bytes": 200},
        {"status": "finished", "downloaded_bytes": 200, "total_bytes": 200},
    ]
    fake_download_ydl.result = {"requested_downloads": [{"filepath": str(tmp_path / "out.mp4")}]}

    samples: list[ProgressUpdate] = []
    run_download(task, format_spec="137", on_progress=samples.append)

    assert [sample.downloaded_bytes for sample in samples] == [100, 200, 200]
    assert task.state is DownloadState.COMPLETED
    assert task.output_path == tmp_path / "out.mp4"
    assert task.destination.is_dir()


def test_output_path_falls_back_to_the_reported_filename(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL]
) -> None:
    fake_download_ydl.result = {"_filename": "/tmp/fallback.mp4"}
    run_download(task, format_spec="137")
    assert task.output_path == Path("/tmp/fallback.mp4")


def test_output_path_is_none_when_nothing_is_reported(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL]
) -> None:
    fake_download_ydl.result = None
    run_download(task, format_spec="137")
    assert task.output_path is None
    assert task.state is DownloadState.COMPLETED


def test_cancellation_stops_at_the_next_sample(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL]
) -> None:
    fake_download_ydl.events = [
        {"status": "downloading", "downloaded_bytes": 10, "total_bytes": 100},
        {"status": "downloading", "downloaded_bytes": 20, "total_bytes": 100},
    ]
    cancel = threading.Event()
    cancel.set()

    samples: list[ProgressUpdate] = []
    run_download(task, format_spec="137", on_progress=samples.append, cancel_event=cancel)

    assert samples == []
    assert task.state is DownloadState.CANCELLED


def test_an_error_after_cancellation_is_still_reported_as_cancelled(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL]
) -> None:
    fake_download_ydl.error = DownloadError("interrupted")
    cancel = threading.Event()
    cancel.set()
    run_download(task, format_spec="137", cancel_event=cancel)
    assert task.state is DownloadState.CANCELLED


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (UnsupportedError(PLACEHOLDER_URL), UnsupportedURL),
        (DownloadError("OSError: [Errno 28] No space left on device"), DiskFull),
        (DownloadError("The read operation timed out"), NetworkError),
        (DownloadError("fragment not found"), DownloadFailed),
        (OSError("something else entirely"), DownloadFailed),
    ],
)
def test_failures_are_translated_to_domain_errors(
    task: DownloadTask,
    fake_download_ydl: type[FakeDownloadYoutubeDL],
    raised: Exception,
    expected: type[Exception],
) -> None:
    fake_download_ydl.error = raised
    with pytest.raises(expected):
        run_download(task, format_spec="137")
    assert task.state is DownloadState.FAILED
    assert task.error_message


def test_a_sample_for_another_task_is_ignored(task: DownloadTask) -> None:
    task.apply(ProgressUpdate(task_id="someone-else", state=DownloadState.DOWNLOADING))
    assert task.state is DownloadState.QUEUED
