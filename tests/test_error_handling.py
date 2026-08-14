"""Tests for the error paths: display messages out, technical detail to the log."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from fetchlark import strings
from fetchlark.core.errors import (
    DiskFull,
    DownloadFailed,
    ExtractionFailed,
    FetchlarkError,
    FFmpegMissing,
    NetworkError,
    UnsupportedURL,
)
from fetchlark.core.models import DownloadState, DownloadTask
from fetchlark.gui.workers import DownloadWorker, ExtractionWorker
from fetchlark.logging_setup import configure_logging

PLACEHOLDER_URL = "https://example.com/watch?v=PLACEHOLDER"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (UnsupportedURL(), strings.ERR_UNSUPPORTED_URL),
        (ExtractionFailed(), strings.ERR_EXTRACTION_FAILED),
        (DownloadFailed(), strings.ERR_DOWNLOAD_FAILED),
        (NetworkError(), strings.ERR_NETWORK),
        (DiskFull(), strings.ERR_DISK_FULL),
        (FFmpegMissing(), strings.ERR_FFMPEG_MISSING),
    ],
)
def test_every_domain_error_carries_a_display_message(error: FetchlarkError, expected: str) -> None:
    assert error.user_message == expected


def test_a_custom_message_overrides_the_default() -> None:
    assert ExtractionFailed("Specific detail").user_message == "Specific detail"


def test_extraction_worker_reports_domain_errors_as_short_messages(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    def raise_domain_error(_url: str) -> None:
        raise NetworkError

    monkeypatch.setattr("fetchlark.gui.workers.fetch_media_info", raise_domain_error)

    worker = ExtractionWorker(PLACEHOLDER_URL)
    with qtbot.waitSignal(worker.signals.failed) as blocker:
        worker.run()
    assert blocker.args == [strings.ERR_NETWORK]


def test_extraction_worker_survives_an_unexpected_error(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def raise_unexpected(_url: str) -> None:
        raise ValueError("a bug in a helper")

    monkeypatch.setattr("fetchlark.gui.workers.fetch_media_info", raise_unexpected)

    worker = ExtractionWorker(PLACEHOLDER_URL)
    with caplog.at_level(logging.ERROR), qtbot.waitSignal(worker.signals.failed) as blocker:
        worker.run()

    assert blocker.args == [strings.ERR_UNEXPECTED]
    assert "a bug in a helper" in caplog.text


def test_download_worker_survives_an_unexpected_error(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def raise_unexpected(*_args: object, **_kwargs: object) -> None:
        raise ValueError("a bug in the engine")

    monkeypatch.setattr("fetchlark.gui.workers.run_download", raise_unexpected)

    task = DownloadTask(
        url=PLACEHOLDER_URL,
        destination=tmp_path,
        format_id="137",
        output_template="%(title)s.%(ext)s",
    )
    worker = DownloadWorker(
        task, format_spec="137", audio_only=False, cancel_event=threading.Event()
    )
    with caplog.at_level(logging.ERROR), qtbot.waitSignal(worker.signals.failed) as blocker:
        worker.run()

    assert blocker.args == [task.task_id, strings.ERR_UNEXPECTED]
    assert task.state is DownloadState.FAILED
    assert "a bug in the engine" in caplog.text


def test_technical_detail_reaches_the_log_file(tmp_log_dir: Path) -> None:
    path = configure_logging(verbose=True)
    logging.getLogger("fetchlark.test").error("detail with an %s", "identifier")
    logging.shutdown()

    assert path.parent == tmp_log_dir
    assert "detail with an identifier" in path.read_text(encoding="utf-8")
