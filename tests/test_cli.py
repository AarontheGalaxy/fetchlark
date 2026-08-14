"""Tests for the command-line interface.

Extraction and downloading are both replaced by doubles; nothing here reaches
the network or writes a media file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from conftest import SAMPLE_PAYLOAD
from fetchlark import __version__, cli, strings
from fetchlark.core.constants import EXIT_FAILURE, EXIT_FFMPEG_MISSING, EXIT_SUCCESS
from fetchlark.core.errors import NetworkError
from fetchlark.core.extractor import media_info_from_payload
from fetchlark.core.models import DownloadState, DownloadTask, ProgressUpdate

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
    assert cli.main(["--format", "nope", PLACEHOLDER_URL]) == EXIT_FAILURE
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
    assert cli.main([PLACEHOLDER_URL]) == EXIT_FAILURE
    assert strings.ERR_NETWORK in capsys.readouterr().err


def test_extraction_failure_sets_the_exit_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def raise_network_error(_url: str) -> None:
        raise NetworkError

    monkeypatch.setattr("fetchlark.cli.fetch_media_info", raise_network_error)
    assert cli.main(["--json", PLACEHOLDER_URL]) == EXIT_FAILURE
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
