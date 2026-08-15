"""Tests for the graphical queue: widgets, signals and the concurrency limit.

These run under ``QT_QPA_PLATFORM=offscreen`` and never start a real download;
the worker's engine call is replaced with a double.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMessageBox
from pytestqt.qtbot import QtBot

from conftest import SAMPLE_PAYLOAD
from fetchlark.core.errors import DownloadFailed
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


# --- Closing the window -----------------------------------------------------


def _window(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Build a main window whose settings never touch the user's own."""
    from fetchlark.config.settings import Settings
    from fetchlark.gui.main_window import MainWindow

    monkeypatch.setattr("fetchlark.gui.main_window.find_ffmpeg", lambda: "/usr/bin/ffmpeg")
    return MainWindow(Settings(destination=tmp_path, concurrency=1))


def test_closing_with_no_running_tasks_just_closes(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    asked: list[str] = []
    monkeypatch.setattr(
        "fetchlark.gui.main_window.QMessageBox.question",
        lambda *args, **kwargs: asked.append("asked"),
    )
    window = _window(monkeypatch, tmp_path)
    qtbot.addWidget(window)

    event = QCloseEvent()
    window.closeEvent(event)

    assert event.isAccepted()
    assert asked == [], "there was nothing to confirm"


def test_declining_the_confirmation_keeps_the_window_open(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, task: DownloadTask
) -> None:
    monkeypatch.setattr(
        "fetchlark.gui.main_window.QMessageBox.question",
        lambda *args, **kwargs: QMessageBox.StandardButton.No,
    )
    window = _window(monkeypatch, tmp_path)
    qtbot.addWidget(window)
    window.queue._tasks[task.task_id] = task
    window.queue._cancels[task.task_id] = threading.Event()

    event = QCloseEvent()
    window.closeEvent(event)

    assert not event.isAccepted(), "the window must stay open"
    assert task.state is DownloadState.QUEUED, "nothing may be cancelled"
    assert not window.queue._cancels[task.task_id].is_set()


def test_confirming_cancels_drains_and_removes_partial_files(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, task: DownloadTask
) -> None:
    monkeypatch.setattr(
        "fetchlark.gui.main_window.QMessageBox.question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    part = tmp_path / "sample.mp4.part"
    part.write_text("partial", encoding="utf-8")

    window = _window(monkeypatch, tmp_path)
    qtbot.addWidget(window)
    window.queue._tasks[task.task_id] = task
    window.queue._cancels[task.task_id] = threading.Event()
    window.queue._on_worker_progress(
        ProgressUpdate(
            task_id=task.task_id,
            state=DownloadState.DOWNLOADING,
            downloaded_bytes=1,
            total_bytes=100,
            filename=str(part),
        )
    )

    event = QCloseEvent()
    window.closeEvent(event)

    assert event.isAccepted()
    assert window.queue._cancels[task.task_id].is_set(), "the queue must be cancelled"
    assert task.state is DownloadState.CANCELLED
    assert not part.exists(), "partial files are removed on close"


# --- Queue behaviour under load ---------------------------------------------


def _tasks(tmp_path: Path, count: int) -> list[DownloadTask]:
    """Build several distinct tasks pointing at one destination."""
    return [
        DownloadTask(
            url=f"{PLACEHOLDER_URL}&n={index}",
            destination=tmp_path,
            format_id="137",
            output_template="%(title)s.%(ext)s",
            title=f"Sample {index}",
        )
        for index in range(count)
    ]


def test_no_more_than_the_limit_run_at_once(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    limit = 2
    # A barrier of exactly `limit` proves two things at once: it cannot be
    # crossed unless `limit` workers are inside it together, and it cannot be
    # crossed by more, because the count is exact.
    barrier = threading.Barrier(limit, timeout=10)
    lock = threading.Lock()
    active = 0
    peak = 0

    def fake_run(run_task: DownloadTask, **_kwargs: Any) -> DownloadTask:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        barrier.wait()
        with lock:
            active -= 1
        run_task.state = DownloadState.COMPLETED
        return run_task

    monkeypatch.setattr("fetchlark.gui.workers.run_download", fake_run)

    queue = DownloadQueue(concurrency=limit)
    tasks = _tasks(tmp_path, 4)
    finished: list[str] = []
    queue.task_finished.connect(finished.append)

    for task in tasks:
        queue.submit(task, format_spec="137", audio_only=False)

    assert queue.wait_for_done(10_000), "the pool did not drain"
    qtbot.waitUntil(lambda: len(finished) == len(tasks), timeout=5000)

    assert peak == limit, f"expected exactly {limit} concurrent downloads, saw {peak}"
    assert all(task.state is DownloadState.COMPLETED for task in tasks)


def test_cancelling_an_in_flight_task_stops_it_and_leaves_no_untracked_partial(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    part = tmp_path / "Sample 0.mp4.part"
    part.write_text("partial", encoding="utf-8")
    running = threading.Event()

    def fake_run(run_task: DownloadTask, **kwargs: Any) -> DownloadTask:
        cancel_event: threading.Event = kwargs["cancel_event"]
        on_progress = kwargs["on_progress"]
        on_progress(
            ProgressUpdate(
                task_id=run_task.task_id,
                state=DownloadState.DOWNLOADING,
                downloaded_bytes=10,
                total_bytes=100,
                filename=str(part),
            )
        )
        running.set()
        # Stand in for the real progress hook, which checks between samples.
        assert cancel_event.wait(timeout=10), "cancellation never arrived"
        run_task.state = DownloadState.CANCELLED
        return run_task

    monkeypatch.setattr("fetchlark.gui.workers.run_download", fake_run)

    queue = DownloadQueue(concurrency=1)
    task = _tasks(tmp_path, 1)[0]
    with qtbot.waitSignal(queue.task_finished, timeout=10_000):
        queue.submit(task, format_spec="137", audio_only=False)
        assert running.wait(timeout=5), "the download never started"
        queue.cancel(task.task_id)

    assert task.state is DownloadState.CANCELLED
    # The partial file is deliberately kept so the task can be resumed, but it
    # is tracked, so nothing is left behind once the queue is torn down.
    assert part.exists()
    assert queue.remove_partial_files() == [part]
    assert not part.exists()


def test_one_failing_task_does_not_stall_the_rest(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(run_task: DownloadTask, **_kwargs: Any) -> DownloadTask:
        if run_task.title == "Sample 1":
            run_task.state = DownloadState.FAILED
            raise DownloadFailed
        run_task.state = DownloadState.COMPLETED
        return run_task

    monkeypatch.setattr("fetchlark.gui.workers.run_download", fake_run)

    queue = DownloadQueue(concurrency=1)
    tasks = _tasks(tmp_path, 3)
    finished: list[str] = []
    failed: list[tuple[str, str]] = []
    queue.task_finished.connect(finished.append)
    queue.task_failed.connect(lambda task_id, message: failed.append((task_id, message)))

    for task in tasks:
        queue.submit(task, format_spec="137", audio_only=False)

    assert queue.wait_for_done(10_000)
    qtbot.waitUntil(lambda: len(finished) + len(failed) == len(tasks), timeout=5000)

    assert [task.state for task in tasks] == [
        DownloadState.COMPLETED,
        DownloadState.FAILED,
        DownloadState.COMPLETED,
    ]
    assert len(failed) == 1
    assert failed[0][0] == tasks[1].task_id


def test_progress_for_one_task_never_regresses(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    steps = [0, 25, 25, 60, 100]

    def fake_run(run_task: DownloadTask, **kwargs: Any) -> DownloadTask:
        on_progress = kwargs["on_progress"]
        for downloaded in steps:
            update = ProgressUpdate(
                task_id=run_task.task_id,
                state=DownloadState.DOWNLOADING,
                downloaded_bytes=downloaded,
                total_bytes=100,
            )
            run_task.apply(update)
            on_progress(update)
        run_task.state = DownloadState.COMPLETED
        return run_task

    monkeypatch.setattr("fetchlark.gui.workers.run_download", fake_run)

    queue = DownloadQueue(concurrency=1)
    task = _tasks(tmp_path, 1)[0]
    seen: list[ProgressUpdate] = []
    queue.progress.connect(seen.append)

    with qtbot.waitSignal(queue.task_finished, timeout=10_000):
        queue.submit(task, format_spec="137", audio_only=False)

    qtbot.waitUntil(lambda: len(seen) == len(steps), timeout=5000)

    assert [update.task_id for update in seen] == [task.task_id] * len(steps)
    byte_counts = [update.downloaded_bytes for update in seen]
    assert byte_counts == sorted(byte_counts), f"progress went backwards: {byte_counts}"
    percentages = [update.percent for update in seen]
    assert percentages == sorted(percentages, key=lambda value: value or 0.0)


def test_cancel_all_leaves_every_task_in_a_terminal_state(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = threading.Semaphore(0)

    def fake_run(run_task: DownloadTask, **kwargs: Any) -> DownloadTask:
        cancel_event: threading.Event = kwargs["cancel_event"]
        started.release()
        assert cancel_event.wait(timeout=10), "cancellation never arrived"
        run_task.state = DownloadState.CANCELLED
        return run_task

    monkeypatch.setattr("fetchlark.gui.workers.run_download", fake_run)

    queue = DownloadQueue(concurrency=2)
    tasks = _tasks(tmp_path, 4)
    for task in tasks:
        queue.submit(task, format_spec="137", audio_only=False)

    # Wait for the two that fit the limit; the rest are still queued.
    assert started.acquire(timeout=5)
    assert started.acquire(timeout=5)

    queue.cancel_all()
    assert queue.wait_for_done(10_000), "the pool did not drain after cancel_all"

    assert all(task.state.is_terminal for task in tasks), [t.state for t in tasks]
    assert queue.running_tasks() == []
