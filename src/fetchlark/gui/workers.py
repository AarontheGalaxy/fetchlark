"""Thread-pool workers and the download queue.

Everything expensive runs on a :class:`QThreadPool`; the Qt main thread only
receives signals. Workers never touch widgets — they emit immutable values
(:class:`~fetchlark.core.models.ProgressUpdate`, :class:`MediaInfo`) which Qt
marshals back to the main thread through queued connections.

Cancellation propagates the other way: the queue owns one
:class:`threading.Event` per running task, sets it when the user cancels, and
the worker's progress hook notices between samples.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from fetchlark import strings
from fetchlark.core.downloader import run_download
from fetchlark.core.errors import FetchlarkError
from fetchlark.core.extractor import fetch_media_info
from fetchlark.core.models import DownloadState, DownloadTask, MediaInfo, ProgressUpdate
from fetchlark.core.paths import PartialFileTracker

logger = logging.getLogger(__name__)


class ExtractionSignals(QObject):
    """Signals emitted by :class:`ExtractionWorker`."""

    finished = Signal(MediaInfo)
    failed = Signal(str)


class ExtractionWorker(QRunnable):
    """Read metadata for one address on a pool thread."""

    def __init__(self, url: str) -> None:
        """Create the worker.

        Args:
            url: The address to inspect.
        """
        super().__init__()
        self.url = url
        self.signals = ExtractionSignals()

    def run(self) -> None:
        """Extract metadata and emit either ``finished`` or ``failed``."""
        try:
            info = fetch_media_info(self.url)
        except FetchlarkError as exc:
            logger.warning("Extraction failed for %s: %s", self.url, exc)
            self.signals.failed.emit(exc.user_message)
            return
        except Exception:  # a worker must never crash the interface
            logger.exception("Unexpected error while extracting %s", self.url)
            self.signals.failed.emit(strings.ERR_UNEXPECTED)
            return
        self.signals.finished.emit(info)


class DownloadSignals(QObject):
    """Signals emitted by :class:`DownloadWorker`."""

    progress = Signal(ProgressUpdate)
    finished = Signal(str)
    failed = Signal(str, str)


class DownloadWorker(QRunnable):
    """Run one download on a pool thread."""

    def __init__(
        self,
        task: DownloadTask,
        *,
        format_spec: str,
        audio_only: bool,
        cancel_event: threading.Event,
    ) -> None:
        """Create the worker.

        Args:
            task: The task to run; mutated in place as progress arrives.
            format_spec: Format specification to request from yt-dlp.
            audio_only: Whether the result should contain audio alone.
            cancel_event: Shared event the queue sets to stop this download.
        """
        super().__init__()
        self.task = task
        self.format_spec = format_spec
        self.audio_only = audio_only
        self.cancel_event = cancel_event
        self.signals = DownloadSignals()

    def run(self) -> None:
        """Download the task and report the outcome through the signals."""
        try:
            run_download(
                self.task,
                format_spec=self.format_spec,
                audio_only=self.audio_only,
                on_progress=self.signals.progress.emit,
                cancel_event=self.cancel_event,
            )
        except FetchlarkError as exc:
            self.signals.failed.emit(self.task.task_id, exc.user_message)
            return
        except Exception:  # a worker must never crash the interface
            logger.exception("Unexpected error while downloading %s", self.task.url)
            self.task.state = DownloadState.FAILED
            self.task.error_message = strings.ERR_UNEXPECTED
            self.signals.failed.emit(self.task.task_id, strings.ERR_UNEXPECTED)
            return
        self.signals.finished.emit(self.task.task_id)


class DownloadQueue(QObject):
    """Owns the thread pool, the queued tasks and their cancellation events.

    The concurrency limit is the pool's maximum thread count: tasks submitted
    beyond it wait in the pool's own queue until a slot frees up.
    """

    progress = Signal(ProgressUpdate)
    task_finished = Signal(str)
    task_failed = Signal(str, str)

    def __init__(self, concurrency: int, parent: QObject | None = None) -> None:
        """Create the queue.

        Args:
            concurrency: How many downloads may run at the same time.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(concurrency)
        self._tasks: dict[str, DownloadTask] = {}
        self._cancels: dict[str, threading.Event] = {}
        self._specs: dict[str, tuple[str, bool]] = {}
        self._paused: set[str] = set()
        self._tracker = PartialFileTracker()

    @property
    def concurrency(self) -> int:
        """Return how many downloads may run at the same time."""
        return self._pool.maxThreadCount()

    def set_concurrency(self, concurrency: int) -> None:
        """Change the concurrency limit.

        Args:
            concurrency: The new limit. Downloads already running are not
                interrupted; the limit applies to what starts next.
        """
        self._pool.setMaxThreadCount(concurrency)
        logger.info("Concurrency limit set to %d", concurrency)

    def tasks(self) -> list[DownloadTask]:
        """Return every task the queue knows about, in insertion order."""
        return list(self._tasks.values())

    def task(self, task_id: str) -> DownloadTask | None:
        """Return one task by identifier, or ``None`` when it is unknown."""
        return self._tasks.get(task_id)

    def submit(self, task: DownloadTask, *, format_spec: str, audio_only: bool) -> None:
        """Queue a task for download.

        Args:
            task: The task to run.
            format_spec: Format specification to request.
            audio_only: Whether the result should contain audio alone.
        """
        cancel_event = threading.Event()
        self._tasks[task.task_id] = task
        self._cancels[task.task_id] = cancel_event
        self._specs[task.task_id] = (format_spec, audio_only)
        self._paused.discard(task.task_id)

        worker = DownloadWorker(
            task,
            format_spec=format_spec,
            audio_only=audio_only,
            cancel_event=cancel_event,
        )
        worker.signals.progress.connect(self._on_worker_progress)
        worker.signals.finished.connect(self._on_worker_finished)
        worker.signals.failed.connect(self.task_failed)
        self._pool.start(worker)
        logger.info("Queued task %s (%s)", task.task_id, task.url)

    def _on_worker_progress(self, update: ProgressUpdate) -> None:
        """Record the file being written, then pass the sample on.

        Args:
            update: The sample emitted by a download worker.
        """
        self._tracker.record(update.filename)
        self.progress.emit(update)

    def running_tasks(self) -> list[DownloadTask]:
        """Return the tasks that have not reached a final state.

        Returns:
            Every queued, running or paused task, in insertion order.
        """
        return [task for task in self._tasks.values() if not task.state.is_terminal]

    def remove_partial_files(self) -> list[Path]:
        """Delete the partial files this queue's downloads created.

        Returns:
            The paths that were removed.
        """
        return self._tracker.cleanup()

    def _on_worker_finished(self, task_id: str) -> None:
        """Settle a task's final state before re-emitting ``task_finished``.

        A worker that stopped because of a pause request reports the same
        cancelled outcome as a real cancellation; only the queue knows which
        of the two the user asked for.

        Args:
            task_id: Identifier of the task whose worker has returned.
        """
        task = self._tasks.get(task_id)
        if task is not None and task_id in self._paused:
            task.state = DownloadState.PAUSED
        self.task_finished.emit(task_id)

    def cancel(self, task_id: str) -> None:
        """Ask a running or queued task to stop for good.

        A task that has not started yet is marked cancelled immediately; a
        running one stops at its next progress sample.

        Args:
            task_id: Identifier of the task to stop.
        """
        event = self._cancels.get(task_id)
        if event is None:
            return
        self._paused.discard(task_id)
        event.set()
        task = self._tasks.get(task_id)
        if task is not None and not task.state.is_active:
            task.state = DownloadState.CANCELLED
        logger.info("Cancellation requested for task %s", task_id)

    def pause(self, task_id: str) -> None:
        """Stop a task but keep its partial file so it can be resumed.

        Args:
            task_id: Identifier of the task to pause. Tasks that have already
                finished are ignored.
        """
        task = self._tasks.get(task_id)
        event = self._cancels.get(task_id)
        if task is None or event is None or task.state.is_terminal:
            return
        self._paused.add(task_id)
        event.set()
        if not task.state.is_active:
            task.state = DownloadState.PAUSED
        logger.info("Pause requested for task %s", task_id)

    def resume(self, task_id: str) -> None:
        """Restart a paused or cancelled task from its partial file.

        yt-dlp continues an existing ``.part`` file rather than starting over,
        so a resumed task picks up close to where it stopped.

        Args:
            task_id: Identifier of the task to resume. Unknown tasks and tasks
                that are still running are ignored.
        """
        task = self._tasks.get(task_id)
        spec = self._specs.get(task_id)
        if task is None or spec is None or task.state.is_active:
            return
        format_spec, audio_only = spec
        logger.info("Resuming task %s", task_id)
        self.submit(task, format_spec=format_spec, audio_only=audio_only)

    def cancel_all(self) -> None:
        """Ask every known task to stop. Used when the window closes."""
        for task_id in list(self._cancels):
            self.cancel(task_id)

    def wait_for_done(self, timeout_ms: int = -1) -> bool:
        """Block until every pool thread has finished.

        Args:
            timeout_ms: Milliseconds to wait, or ``-1`` to wait indefinitely.

        Returns:
            Whether the pool drained within the timeout.
        """
        return self._pool.waitForDone(timeout_ms)
