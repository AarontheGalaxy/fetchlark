"""Tests for the command-line interface.

Extraction and downloading are both replaced by doubles; nothing here reaches
the network or writes a media file.
"""

from __future__ import annotations

import io
import json
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from conftest import SAMPLE_PAYLOAD
from fetchlark import __version__, cli, strings
from fetchlark.config.settings import Settings
from fetchlark.core.constants import (
    EXIT_EXTRACTION_FAILED,
    EXIT_FAILURE,
    EXIT_FFMPEG_MISSING,
    EXIT_INTERRUPTED,
    EXIT_NETWORK_ERROR,
    EXIT_SUCCESS,
)
from fetchlark.core.errors import (
    DiskFull,
    DownloadFailed,
    ExtractionFailed,
    FetchlarkError,
    FFmpegMissing,
    NetworkError,
    UnsupportedURL,
)
from fetchlark.core.extractor import media_info_from_payload
from fetchlark.core.models import DownloadState, DownloadTask, ProgressUpdate
from fetchlark.core.paths import PartialFileTracker

PLACEHOLDER_URL = "https://example.com/watch?v=PLACEHOLDER"
OTHER_URL = "https://example.com/watch?v=SECOND"
INFO = media_info_from_payload(PLACEHOLDER_URL, SAMPLE_PAYLOAD)


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep every run away from the user's real settings, logs and PATH lookup."""
    monkeypatch.setattr("fetchlark.cli.configure_logging", lambda **_kwargs: tmp_path / "log")
    monkeypatch.setattr("fetchlark.cli.find_ffmpeg", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(
        "fetchlark.config.settings.settings_path", lambda: tmp_path / "settings.json"
    )
    monkeypatch.setattr(
        "fetchlark.config.settings.default_destination", lambda: tmp_path / "downloads"
    )
    monkeypatch.delenv("FETCHLARK_DESTINATION", raising=False)
    monkeypatch.delenv("FETCHLARK_OUTPUT_TEMPLATE", raising=False)
    monkeypatch.delenv("FETCHLARK_CONCURRENCY", raising=False)


@pytest.fixture
def fake_extraction(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return the sample metadata for any address."""
    monkeypatch.setattr("fetchlark.cli.fetch_media_info", lambda _url: INFO)


@pytest.fixture
def recorded_downloads(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Record every download the interface asks the engine to run."""
    calls: list[dict[str, Any]] = []

    def fake_run(task: DownloadTask, **kwargs: Any) -> DownloadTask:
        calls.append({"task": task, **kwargs})
        on_progress = kwargs.get("on_progress")
        if on_progress is not None:
            on_progress(
                ProgressUpdate(
                    task_id=task.task_id,
                    state=DownloadState.DOWNLOADING,
                    downloaded_bytes=50,
                    total_bytes=100,
                    speed_bytes_per_second=25.0,
                    eta_seconds=2,
                )
            )
        task.state = DownloadState.COMPLETED
        task.output_path = task.destination / "file.mp4"
        return task

    monkeypatch.setattr("fetchlark.cli.run_download", fake_run)
    return calls


def test_version_flag_exits_zero_and_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["--version"])
    assert exc_info.value.code == EXIT_SUCCESS
    assert __version__ in capsys.readouterr().out


def test_no_address_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == EXIT_SUCCESS
    assert "usage: fetchlark" in capsys.readouterr().out


def test_list_formats_prints_every_option(
    fake_extraction: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["--list-formats", PLACEHOLDER_URL]) == EXIT_SUCCESS
    out = capsys.readouterr().out
    assert "137" in out
    assert "audio-only" in out
    assert INFO.title in out


def test_json_output_is_machine_readable(
    fake_extraction: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["--json", PLACEHOLDER_URL]) == EXIT_SUCCESS
    payload = json.loads(capsys.readouterr().out)
    assert payload["title"] == INFO.title
    assert payload["formats"][0]["format_id"] == "137"


def test_reporting_does_not_require_ffmpeg(
    fake_extraction: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("fetchlark.cli.find_ffmpeg", lambda: None)
    assert cli.main(["--json", PLACEHOLDER_URL]) == EXIT_SUCCESS


def test_download_requires_ffmpeg(
    fake_extraction: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("fetchlark.cli.find_ffmpeg", lambda: None)
    assert cli.main([PLACEHOLDER_URL]) == EXIT_FFMPEG_MISSING
    assert strings.ERR_FFMPEG_MISSING in capsys.readouterr().err


def test_default_download_picks_the_best_video(
    fake_extraction: None,
    recorded_downloads: list[dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main([PLACEHOLDER_URL]) == EXIT_SUCCESS
    assert len(recorded_downloads) == 1
    assert recorded_downloads[0]["format_spec"] == "137+bestaudio/137"
    assert recorded_downloads[0]["audio_only"] is False
    assert "Completed:" in capsys.readouterr().out


def test_audio_only_flag_selects_the_audio_stream(
    fake_extraction: None, recorded_downloads: list[dict[str, Any]]
) -> None:
    assert cli.main(["--audio-only", PLACEHOLDER_URL]) == EXIT_SUCCESS
    assert recorded_downloads[0]["format_spec"] == "bestaudio/best"
    assert recorded_downloads[0]["audio_only"] is True


def test_max_height_limits_the_resolution(
    fake_extraction: None, recorded_downloads: list[dict[str, Any]]
) -> None:
    assert cli.main(["--max-height", "720", PLACEHOLDER_URL]) == EXIT_SUCCESS
    assert recorded_downloads[0]["task"].format_id == "136"


def test_exact_format_identifier_is_honoured(
    fake_extraction: None, recorded_downloads: list[dict[str, Any]]
) -> None:
    assert cli.main(["--format", "136", PLACEHOLDER_URL]) == EXIT_SUCCESS
    assert recorded_downloads[0]["task"].format_id == "136"


def test_unknown_format_identifier_fails(
    fake_extraction: None,
    recorded_downloads: list[dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["--format", "nope", PLACEHOLDER_URL]) == EXIT_EXTRACTION_FAILED
    assert recorded_downloads == []
    assert "nope" in capsys.readouterr().err


def test_destination_and_template_flags_reach_the_task(
    fake_extraction: None, recorded_downloads: list[dict[str, Any]], tmp_path: Path
) -> None:
    destination = tmp_path / "elsewhere"
    assert (
        cli.main(["--dest", str(destination), "--template", "%(id)s.%(ext)s", PLACEHOLDER_URL])
        == EXIT_SUCCESS
    )
    task = recorded_downloads[0]["task"]
    assert task.destination == destination
    assert task.output_template == "%(id)s.%(ext)s"


def test_an_unusable_template_is_refused(
    fake_extraction: None,
    recorded_downloads: list[dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["--template", "%(title)", PLACEHOLDER_URL]) == EXIT_FAILURE
    assert recorded_downloads == []
    assert capsys.readouterr().err


def test_several_addresses_are_downloaded(
    fake_extraction: None, recorded_downloads: list[dict[str, Any]]
) -> None:
    assert cli.main(["--concurrency", "2", PLACEHOLDER_URL, OTHER_URL]) == EXIT_SUCCESS
    assert len(recorded_downloads) == 2


def test_a_failing_address_sets_the_exit_code(
    fake_extraction: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def raise_network_error(*_args: Any, **_kwargs: Any) -> None:
        raise NetworkError

    monkeypatch.setattr("fetchlark.cli.run_download", raise_network_error)
    assert cli.main([PLACEHOLDER_URL]) == EXIT_NETWORK_ERROR
    assert strings.ERR_NETWORK in capsys.readouterr().err


def test_extraction_failure_sets_the_exit_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def raise_network_error(_url: str) -> None:
        raise NetworkError

    monkeypatch.setattr("fetchlark.cli.fetch_media_info", raise_network_error)
    assert cli.main(["--json", PLACEHOLDER_URL]) == EXIT_NETWORK_ERROR
    assert strings.ERR_NETWORK in capsys.readouterr().err


def test_quiet_suppresses_ordinary_output(
    fake_extraction: None,
    recorded_downloads: list[dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["--quiet", PLACEHOLDER_URL]) == EXIT_SUCCESS
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_progress_printer_throttles_by_percentage(capsys: pytest.CaptureFixture[str]) -> None:
    printer = cli._ProgressPrinter("Sample")
    for downloaded in (1, 2, 3, 50):
        printer(
            ProgressUpdate(
                task_id="a",
                state=DownloadState.DOWNLOADING,
                downloaded_bytes=downloaded,
                total_bytes=100,
            )
        )
    assert len(capsys.readouterr().err.strip().splitlines()) == 2


def test_progress_printer_handles_an_unknown_total(capsys: pytest.CaptureFixture[str]) -> None:
    printer = cli._ProgressPrinter("Sample")
    printer(ProgressUpdate(task_id="a", state=DownloadState.DOWNLOADING, downloaded_bytes=10))
    assert "Sample" in capsys.readouterr().err


# --- Exit codes -------------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (NetworkError(), EXIT_NETWORK_ERROR),
        (ExtractionFailed(), EXIT_EXTRACTION_FAILED),
        (UnsupportedURL(), EXIT_EXTRACTION_FAILED),
        (FFmpegMissing(), EXIT_FFMPEG_MISSING),
        (DiskFull(), EXIT_FAILURE),
        (DownloadFailed(), EXIT_FAILURE),
    ],
)
def test_every_error_maps_to_its_documented_exit_code(error: FetchlarkError, expected: int) -> None:
    assert cli.exit_code_for(error) == expected


def test_a_download_failure_reports_the_generic_code(
    fake_extraction: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def raise_disk_full(*_args: Any, **_kwargs: Any) -> None:
        raise DiskFull

    monkeypatch.setattr("fetchlark.cli.run_download", raise_disk_full)
    assert cli.main([PLACEHOLDER_URL]) == EXIT_FAILURE


def test_the_first_specific_code_survives_a_mixed_run() -> None:
    assert cli._combine([EXIT_SUCCESS, EXIT_NETWORK_ERROR, EXIT_FAILURE]) == EXIT_NETWORK_ERROR
    assert cli._combine([EXIT_SUCCESS, EXIT_SUCCESS]) == EXIT_SUCCESS


# --- Interruption -----------------------------------------------------------


def test_partial_file_tracker_removes_only_partial_files(tmp_path: Path) -> None:
    finished = tmp_path / "video.mp4"
    part = tmp_path / "video.mp4.part"
    resume = tmp_path / "video.mp4.ytdl"
    for path in (finished, part, resume):
        path.write_text("x", encoding="utf-8")

    tracker = PartialFileTracker()
    tracker.record(str(part))
    removed = tracker.cleanup()

    assert set(removed) == {part, resume}
    assert not part.exists()
    assert not resume.exists()
    assert finished.exists(), "a finished file must never be deleted"


def test_partial_file_tracker_ignores_absent_and_empty_entries(tmp_path: Path) -> None:
    tracker = PartialFileTracker()
    tracker.record(None)
    tracker.record(str(tmp_path / "never-written.mp4"))
    assert tracker.cleanup() == []


def test_interrupt_cancels_cleans_up_and_exits_130(
    fake_extraction: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    destination = tmp_path / "downloads"
    destination.mkdir()
    part = destination / "sample.mp4.part"
    part.write_text("partial bytes", encoding="utf-8")

    seen_cancel: list[threading.Event] = []

    def interrupted(task: DownloadTask, **kwargs: Any) -> DownloadTask:
        cancel_event = kwargs["cancel_event"]
        seen_cancel.append(cancel_event)
        on_progress = kwargs.get("on_progress")
        if on_progress is not None:
            on_progress(
                ProgressUpdate(
                    task_id=task.task_id,
                    state=DownloadState.DOWNLOADING,
                    downloaded_bytes=10,
                    total_bytes=100,
                    filename=str(part),
                )
            )
        raise KeyboardInterrupt

    monkeypatch.setattr("fetchlark.cli.run_download", interrupted)

    assert cli.main(["--dest", str(destination), PLACEHOLDER_URL]) == EXIT_INTERRUPTED
    assert not part.exists(), "the partial file should have been removed"
    assert seen_cancel and seen_cancel[0].is_set(), "the cancel event should have been set"
    assert "Interrupted" in capsys.readouterr().err


def test_a_cancelled_task_reports_the_interrupt_code(
    fake_extraction: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def cancelled(task: DownloadTask, **_kwargs: Any) -> DownloadTask:
        task.state = DownloadState.CANCELLED
        return task

    monkeypatch.setattr("fetchlark.cli.run_download", cancelled)
    assert cli.main([PLACEHOLDER_URL]) == EXIT_INTERRUPTED


# --- Progress rendering -----------------------------------------------------


class _FakeStream(io.StringIO):
    """A stream whose terminal-ness the test controls."""

    def __init__(self, interactive: bool) -> None:
        super().__init__()
        self._interactive = interactive

    def isatty(self) -> bool:
        return self._interactive


def _drive(printer: cli._ProgressPrinter) -> None:
    for downloaded in (10, 50, 100):
        printer(
            ProgressUpdate(
                task_id="a",
                state=DownloadState.DOWNLOADING,
                downloaded_bytes=downloaded,
                total_bytes=100,
            )
        )
    printer.finish()


def test_progress_redraws_one_line_on_a_terminal() -> None:
    stream = _FakeStream(interactive=True)
    printer = cli._ProgressPrinter("Sample", stream)
    assert printer.interactive is True

    _drive(printer)
    written = stream.getvalue()

    assert written.count("\r") == 3, "each sample should redraw in place"
    assert written.count("\n") == 1, "only the closing newline should be written"


def test_progress_writes_plain_lines_when_redirected() -> None:
    stream = _FakeStream(interactive=False)
    printer = cli._ProgressPrinter("Sample", stream)
    assert printer.interactive is False

    _drive(printer)
    written = stream.getvalue()

    assert "\r" not in written, "a redirected stream must not receive control characters"
    assert "\x1b" not in written
    assert len(written.strip().splitlines()) == 3, "one complete line per update"


# --- Stream separation ------------------------------------------------------


def test_json_stays_parseable_while_a_warning_is_emitted(
    fake_extraction: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("fetchlark.cli.find_ffmpeg", lambda: None)

    assert cli.main(["--json", PLACEHOLDER_URL]) == EXIT_SUCCESS

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["title"] == INFO.title
    assert "FFmpeg" in captured.err, "the warning belongs on standard error"


def test_human_messages_stay_off_stdout_in_json_mode(
    fake_extraction: None,
    recorded_downloads: list[dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.download_one(
        PLACEHOLDER_URL,
        Settings.defaults(),
        cli.build_parser().parse_args(["--json", PLACEHOLDER_URL]),
    )
    captured = capsys.readouterr()
    assert captured.out == "", "nothing human-readable may reach stdout in JSON mode"
    assert INFO.title in captured.err


# --- Bounded drain on interrupt ---------------------------------------------


@pytest.fixture
def force_exits(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Record forced exits instead of terminating the test process."""
    calls: list[int] = []
    monkeypatch.setattr("fetchlark.cli._force_exit", calls.append)
    return calls


def _stalled_pool(release: threading.Event) -> tuple[ThreadPoolExecutor, list[Future[int]]]:
    """Start a worker that ignores cancellation until ``release`` is set."""
    pool = ThreadPoolExecutor(max_workers=1)
    started = threading.Event()

    def never_yields() -> int:
        started.set()
        release.wait(timeout=30)
        return EXIT_SUCCESS

    futures = [pool.submit(never_yields)]
    assert started.wait(timeout=5), "the stalled worker never started"
    return pool, futures


def test_a_stalled_download_does_not_block_the_interrupt(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    force_exits: list[int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("fetchlark.cli.INTERRUPT_DRAIN_TIMEOUT_SECONDS", 0.2)

    part = tmp_path / "stalled.mp4.part"
    part.write_text("partial", encoding="utf-8")
    tracker = PartialFileTracker()
    tracker.record(str(part))

    release = threading.Event()
    pool, futures = _stalled_pool(release)
    cancel_event = threading.Event()
    try:
        started = time.monotonic()
        code = cli._interrupt(cancel_event, tracker, futures, pool, quiet=False)
        elapsed = time.monotonic() - started
    finally:
        release.set()
        pool.shutdown(wait=True)

    assert elapsed < 5, "the drain must be bounded, not open-ended"
    assert code == EXIT_INTERRUPTED
    assert cancel_event.is_set()
    assert not part.exists(), "partial files are removed even when a worker stalls"
    assert force_exits == [EXIT_INTERRUPTED], "a stalled worker requires a forced exit"

    err = capsys.readouterr().err
    assert "Interrupted" in err
    assert "did not stop in time" in err


def test_a_second_interrupt_skips_the_wait(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    force_exits: list[int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("fetchlark.cli.INTERRUPT_DRAIN_TIMEOUT_SECONDS", 30.0)

    def second_interrupt(*_args: Any, **_kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("fetchlark.cli.wait", second_interrupt)

    part = tmp_path / "second.mp4.part"
    part.write_text("partial", encoding="utf-8")
    tracker = PartialFileTracker()
    tracker.record(str(part))

    release = threading.Event()
    pool, futures = _stalled_pool(release)
    cancel_event = threading.Event()
    try:
        started = time.monotonic()
        code = cli._interrupt(cancel_event, tracker, futures, pool, quiet=False)
        elapsed = time.monotonic() - started
    finally:
        release.set()
        pool.shutdown(wait=True)

    assert elapsed < 1, "a second interrupt must not wait for the timeout"
    assert code == EXIT_INTERRUPTED
    assert not part.exists(), "partial files are removed on a forced exit too"
    assert force_exits == [EXIT_INTERRUPTED]
    assert "Interrupted" in capsys.readouterr().err


def test_a_drain_that_completes_returns_without_forcing(
    tmp_path: Path, force_exits: list[int]
) -> None:
    pool = ThreadPoolExecutor(max_workers=1)
    futures = [pool.submit(lambda: EXIT_SUCCESS)]
    tracker = PartialFileTracker()

    code = cli._interrupt(threading.Event(), tracker, futures, pool, quiet=True)
    pool.shutdown(wait=True)

    assert code == EXIT_INTERRUPTED
    assert force_exits == [], "a clean drain must exit through the normal path"
