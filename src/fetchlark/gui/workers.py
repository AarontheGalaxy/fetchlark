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

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from fetchlark.core.downloader import run_download
from fetchlark.core.errors import FetchlarkError
from fetchlark.core.extractor import fetch_media_info
from fetchlark.core.models import DownloadState, DownloadTask, MediaInfo, ProgressUpdate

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

        worker = DownloadWorker(
            task,
            format_spec=format_spec,
            audio_only=audio_only,
            cancel_event=cancel_event,
        )
        worker.signals.progress.connect(self.progress)
        worker.signals.finished.connect(self.task_finished)
        worker.signals.failed.connect(self.task_failed)
        self._pool.start(worker)
        logger.info("Queued task %s (%s)", task.task_id, task.url)

    def cancel(self, task_id: str) -> None:
        """Ask a running or queued task to stop.

        A task that has not started yet is marked cancelled immediately; a
        running one stops at its next progress sample.

        Args:
            task_id: Identifier of the task to stop.
        """
        event = self._cancels.get(task_id)
        if event is None:
            return
        event.set()
        task = self._tasks.get(task_id)
        if task is not None and task.state is DownloadState.QUEUED:
            task.state = DownloadState.CANCELLED
        logger.info("Cancellation requested for task %s", task_id)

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
