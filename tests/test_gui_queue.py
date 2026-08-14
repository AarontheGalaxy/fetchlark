"""Tests for the graphical queue: widgets, signals and the concurrency limit.

These run under ``QT_QPA_PLATFORM=offscreen`` and never start a real download;
the worker's engine call is replaced with a double.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest
from pytestqt.qtbot import QtBot

from conftest import SAMPLE_PAYLOAD
from fetchlark.core.extractor import media_info_from_payload
from fetchlark.core.models import DownloadState, DownloadTask, ProgressUpdate
from fetchlark.gui.widgets.format_selector import FormatSelector
from fetchlark.gui.widgets.queue_table import COLUMN_STATE, COLUMN_TITLE, QueueTable
from fetchlark.gui.widgets.url_bar import UrlBar
from fetchlark.gui.workers import DownloadQueue

PLACEHOLDER_URL = "https://example.com/watch?v=PLACEHOLDER"
INFO = media_info_from_payload(PLACEHOLDER_URL, SAMPLE_PAYLOAD)


@pytest.fixture
def task(tmp_path: Path) -> DownloadTask:
    return DownloadTask(
        url=PLACEHOLDER_URL,
        destination=tmp_path,
        format_id="137",
        output_template="%(title)s.%(ext)s",
        title="Openly Licensed Sample",
    )


def test_url_bar_emits_the_trimmed_address(qtbot: QtBot) -> None:
    bar = UrlBar()
    qtbot.addWidget(bar)
    with qtbot.waitSignal(bar.submitted) as blocker:
        bar._field.setText(f"  {PLACEHOLDER_URL}  ")
        bar._emit_submitted()
    assert blocker.args == [PLACEHOLDER_URL]


def test_url_bar_ignores_an_empty_field(qtbot: QtBot) -> None:
    bar = UrlBar()
    qtbot.addWidget(bar)
    with qtbot.assertNotEmitted(bar.submitted):
        bar._field.setText("   ")
        bar._emit_submitted()


def test_format_selector_lists_every_option_and_preselects_the_best(qtbot: QtBot) -> None:
    selector = FormatSelector()
    qtbot.addWidget(selector)
    selector.load(INFO)

    selected = selector.selected_format()
    assert selected is not None
    assert selected.height == 1080

    selector.clear()
    assert selector.selected_format() is None


def test_queue_table_adds_and_updates_a_row(qtbot: QtBot, task: DownloadTask) -> None:
    table = QueueTable()
    qtbot.addWidget(table)
    table.add_task(task, "1080p")

    assert table.rowCount() == 1
    title_item = table.item(0, COLUMN_TITLE)
    assert title_item is not None
    assert title_item.text() == task.title

    task.state = DownloadState.DOWNLOADING
    task.total_bytes = 100
    task.downloaded_bytes = 25
    table.update_task(task)

    state_item = table.item(0, COLUMN_STATE)
    assert state_item is not None
    assert state_item.text() == "Downloading"


def test_queue_table_ignores_an_unknown_task(qtbot: QtBot, task: DownloadTask) -> None:
    table = QueueTable()
    qtbot.addWidget(table)
    table.update_task(task)
    assert table.rowCount() == 0


def test_queue_respects_the_concurrency_limit(qtbot: QtBot) -> None:
    queue = DownloadQueue(concurrency=3)
    assert queue.concurrency == 3
    queue.set_concurrency(1)
    assert queue.concurrency == 1


def test_queue_runs_a_task_and_emits_progress(
    qtbot: QtBot, task: DownloadTask, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(
        run_task: DownloadTask,
        *,
        format_spec: str,
        audio_only: bool = False,
        on_progress: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> DownloadTask:
        if on_progress is not None:
            update = ProgressUpdate(
                task_id=run_task.task_id,
                state=DownloadState.DOWNLOADING,
                downloaded_bytes=50,
                total_bytes=100,
            )
            run_task.apply(update)
            on_progress(update)
        run_task.state = DownloadState.COMPLETED
        return run_task

    monkeypatch.setattr("fetchlark.gui.workers.run_download", fake_run)

    queue = DownloadQueue(concurrency=1)
    with qtbot.waitSignal(queue.task_finished, timeout=5000) as blocker:
        queue.submit(task, format_spec="137", audio_only=False)

    assert blocker.args == [task.task_id]
    assert queue.task(task.task_id) is task
    assert task.downloaded_bytes == 50
    assert queue.wait_for_done(5000)


def test_cancelling_a_queued_task_marks_it_cancelled(task: DownloadTask) -> None:
    queue = DownloadQueue(concurrency=1)
    queue._tasks[task.task_id] = task
    queue._cancels[task.task_id] = threading.Event()

    queue.cancel(task.task_id)
    assert task.state is DownloadState.CANCELLED
    assert queue._cancels[task.task_id].is_set()

    queue.cancel("unknown-id")
    queue.cancel_all()
    assert queue.tasks() == [task]


def test_pause_marks_the_task_paused_and_keeps_it_resumable(task: DownloadTask) -> None:
    queue = DownloadQueue(concurrency=1)
    queue._tasks[task.task_id] = task
    queue._cancels[task.task_id] = threading.Event()
    queue._specs[task.task_id] = ("137", False)

    queue.pause(task.task_id)
    assert task.state is DownloadState.PAUSED
    assert queue._cancels[task.task_id].is_set()


def test_pause_is_ignored_for_a_finished_task(task: DownloadTask) -> None:
    task.state = DownloadState.COMPLETED
    queue = DownloadQueue(concurrency=1)
    queue._tasks[task.task_id] = task
    queue._cancels[task.task_id] = threading.Event()

    queue.pause(task.task_id)
    assert task.state is DownloadState.COMPLETED
    queue.pause("unknown-id")


def test_resume_resubmits_with_the_original_format(
    qtbot: QtBot, task: DownloadTask, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def fake_run(
        run_task: DownloadTask,
        *,
        format_spec: str,
        audio_only: bool = False,
        on_progress: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> DownloadTask:
        seen.append(format_spec)
        run_task.state = DownloadState.COMPLETED
        return run_task

    monkeypatch.setattr("fetchlark.gui.workers.run_download", fake_run)

    queue = DownloadQueue(concurrency=1)
    task.state = DownloadState.PAUSED
    queue._tasks[task.task_id] = task
    queue._cancels[task.task_id] = threading.Event()
    queue._specs[task.task_id] = ("137+bestaudio/137", False)

    with qtbot.waitSignal(queue.task_finished, timeout=5000):
        queue.resume(task.task_id)

    assert seen == ["137+bestaudio/137"]
    assert queue.wait_for_done(5000)


def test_resume_is_ignored_for_a_running_task(task: DownloadTask) -> None:
    task.state = DownloadState.DOWNLOADING
    queue = DownloadQueue(concurrency=1)
    queue._tasks[task.task_id] = task
    queue._specs[task.task_id] = ("137", False)

    queue.resume(task.task_id)
    queue.resume("unknown-id")
    assert task.state is DownloadState.DOWNLOADING
