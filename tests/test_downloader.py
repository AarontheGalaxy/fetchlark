"""Tests for the download engine: options, progress, cancellation and errors."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from yt_dlp.utils import DownloadError, UnsupportedError

from conftest import FakeDownloadYoutubeDL
from fetchlark import strings
from fetchlark.core.downloader import (
    download_options,
    progress_from_hook,
    run_download,
    sanitize_info_fields,
    validate_output_template,
)
from fetchlark.core.errors import (
    DiskFull,
    DownloadFailed,
    NetworkError,
    UnsafeOutputPath,
    UnsupportedURL,
)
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
    finished = task.destination / "out.mp4"
    fake_download_ydl.result = {"requested_downloads": [{"filepath": str(finished)}]}

    samples: list[ProgressUpdate] = []
    run_download(task, format_spec="137", on_progress=samples.append)

    assert [sample.downloaded_bytes for sample in samples] == [100, 200, 200]
    assert task.state is DownloadState.COMPLETED
    assert task.output_path == finished
    assert task.destination.is_dir()


def test_output_path_falls_back_to_the_reported_filename(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL]
) -> None:
    fallback = task.destination / "fallback.mp4"
    fake_download_ydl.result = {"_filename": str(fallback)}
    run_download(task, format_spec="137")
    assert task.output_path == fallback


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


# --- Output path safety -----------------------------------------------------


@pytest.mark.parametrize(
    "template",
    [
        "%(title)s.%(ext)s",
        "%(uploader)s/%(title)s.%(ext)s",
        "%(extractor)s/%(upload_date>%Y)s/%(title)s.%(ext)s",
    ],
)
def test_templates_that_build_subdirectories_are_accepted(template: str) -> None:
    assert validate_output_template(template) is None


@pytest.mark.parametrize(
    "template",
    [
        "../%(title)s.%(ext)s",
        "%(uploader)s/../../%(title)s.%(ext)s",
        "/etc/%(title)s.%(ext)s",
        "..\\%(title)s.%(ext)s",
    ],
)
def test_templates_that_escape_the_destination_are_refused(template: str) -> None:
    assert validate_output_template(template) == strings.ERR_TEMPLATE_ESCAPES


def test_a_traversal_hidden_in_a_field_value_is_not_a_template_error() -> None:
    # yt-dlp replaces separators inside field values, so this one is harmless
    # and must not be confused with a template that traverses.
    assert validate_output_template("%(title)s/%(id)s.%(ext)s") is None


def test_reserved_names_and_trailing_characters_are_rewritten_before_use() -> None:
    payload = {"title": "CON", "uploader": "Publisher...", "id": "NUL", "ext": "mp4"}
    sanitize_info_fields(payload)
    assert payload["title"] == "CON_file"
    assert payload["uploader"] == "Publisher"
    assert payload["id"] == "NUL_file"
    assert payload["ext"] == "mp4"


def test_fields_outside_the_template_set_are_left_alone() -> None:
    payload = {"description": "trailing dots...", "webpage_url": "https://example.com/a/b"}
    sanitize_info_fields(payload)
    assert payload["description"] == "trailing dots..."
    assert payload["webpage_url"] == "https://example.com/a/b"


def test_an_escaping_output_path_is_refused_before_anything_is_written(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL], tmp_path: Path
) -> None:
    escaped = tmp_path / "escaped.mp4"
    fake_download_ydl.filename_override = str(escaped)
    fake_download_ydl.filter_payload = {"id": "X", "title": "..", "ext": "mp4"}

    with pytest.raises(UnsafeOutputPath):
        run_download(task, format_spec="137")

    assert task.state is DownloadState.FAILED
    assert not escaped.exists(), "nothing may be written when the path is refused"


def test_a_contained_output_path_is_allowed(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL]
) -> None:
    fake_download_ydl.filter_payload = {"id": "X", "title": "Sample", "ext": "mp4"}
    fake_download_ydl.result = {
        "requested_downloads": [{"filepath": str(task.destination / "out.mp4")}]
    }

    run_download(task, format_spec="137")
    assert task.state is DownloadState.COMPLETED


def test_a_post_processor_that_relocates_the_file_is_caught(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL], tmp_path: Path
) -> None:
    # The pre-download check passed, but post-processing reports a file that
    # ended up outside the destination -- an extraction or merge gone astray.
    fake_download_ydl.filter_payload = {"id": "X", "title": "Sample", "ext": "mp4"}
    fake_download_ydl.result = {
        "requested_downloads": [{"filepath": str(tmp_path / "elsewhere" / "Sample.m4a")}]
    }

    with pytest.raises(UnsafeOutputPath):
        run_download(task, format_spec="137")

    assert task.state is DownloadState.FAILED
    assert task.error_message == strings.ERR_UNSAFE_OUTPUT_PATH


def test_a_renamed_extension_inside_the_destination_is_still_accepted(
    task: DownloadTask, fake_download_ydl: type[FakeDownloadYoutubeDL]
) -> None:
    # Audio extraction changes the extension; that must not trip the check.
    fake_download_ydl.filter_payload = {"id": "X", "title": "Sample", "ext": "mp4"}
    fake_download_ydl.result = {
        "requested_downloads": [{"filepath": str(task.destination / "Sample.m4a")}]
    }

    run_download(task, format_spec="bestaudio/best", audio_only=True)

    assert task.state is DownloadState.COMPLETED
    assert task.output_path == task.destination / "Sample.m4a"
