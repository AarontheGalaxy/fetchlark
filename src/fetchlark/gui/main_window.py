"""Main application window and the graphical entry point.

The window owns the widgets and the queue. It never performs work itself: it
hands addresses to :class:`~fetchlark.gui.workers.ExtractionWorker` and tasks
to :class:`~fetchlark.gui.workers.DownloadQueue`, and updates the table when
their signals arrive on the main thread.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable
from typing import Final

from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fetchlark import strings
from fetchlark.config.settings import Settings, resolve_settings, save_settings
from fetchlark.core.constants import INTERRUPT_DRAIN_TIMEOUT_SECONDS, MILLISECONDS
from fetchlark.core.extractor import build_format_spec
from fetchlark.core.models import DownloadTask, MediaInfo, ProgressUpdate
from fetchlark.core.postprocess import find_ffmpeg
from fetchlark.gui.widgets.format_selector import FormatSelector
from fetchlark.gui.widgets.queue_table import QueueTable
from fetchlark.gui.widgets.settings_dialog import SettingsDialog
from fetchlark.gui.widgets.url_bar import UrlBar
from fetchlark.gui.workers import DownloadQueue, ExtractionWorker
from fetchlark.logging_setup import configure_logging

logger = logging.getLogger(__name__)

WINDOW_MIN_WIDTH: Final = 900
WINDOW_MIN_HEIGHT: Final = 560
LAYOUT_SPACING: Final = 8


class MainWindow(QMainWindow):
    """Top-level window hosting the address bar, format list and queue."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Build the window and connect the queue.

        Args:
            settings: Effective settings. Resolved from disk and the
                environment when omitted.
        """
        super().__init__()
        self.settings = settings or resolve_settings()
        self.setWindowTitle(strings.APP_NAME)
        self.setMinimumSize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)

        self.url_bar = UrlBar(self)
        self.format_selector = FormatSelector(self)
        self.queue_table = QueueTable(self)
        self.add_button = QPushButton(strings.BUTTON_ADD_TO_QUEUE, self)
        self.add_button.setEnabled(False)
        self.pause_button = QPushButton(strings.BUTTON_PAUSE, self)
        self.resume_button = QPushButton(strings.BUTTON_RESUME, self)
        self.cancel_button = QPushButton(strings.BUTTON_CANCEL, self)
        self.settings_button = QPushButton(strings.BUTTON_SETTINGS, self)

        buttons = QHBoxLayout()
        buttons.addWidget(self.pause_button)
        buttons.addWidget(self.resume_button)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        buttons.addWidget(self.settings_button)
        buttons.addWidget(self.add_button)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setSpacing(LAYOUT_SPACING)
        layout.addWidget(self.url_bar)
        layout.addWidget(self.format_selector)
        layout.addLayout(buttons)
        layout.addWidget(self.queue_table, stretch=1)
        self.setCentralWidget(central)

        self.queue = DownloadQueue(self.settings.concurrency, self)
        self._current_info: MediaInfo | None = None

        self.url_bar.submitted.connect(self.fetch_details)
        self.add_button.clicked.connect(self.add_selected_to_queue)
        self.pause_button.clicked.connect(self.pause_selected)
        self.resume_button.clicked.connect(self.resume_selected)
        self.cancel_button.clicked.connect(self.cancel_selected)
        self.settings_button.clicked.connect(self.edit_settings)
        self.queue.progress.connect(self.on_progress)
        self.queue.task_finished.connect(self.on_task_finished)
        self.queue.task_failed.connect(self.on_task_failed)

        self.statusBar().showMessage(strings.STATUS_READY)

    def fetch_details(self, url: str) -> None:
        """Start metadata extraction for an address on the thread pool.

        Args:
            url: The address the user submitted.
        """
        self.url_bar.set_busy(True)
        self.statusBar().showMessage(strings.STATUS_FETCHING.format(url=url))
        worker = ExtractionWorker(url)
        worker.signals.finished.connect(self.on_details_ready)
        worker.signals.failed.connect(self.on_details_failed)
        QThreadPool.globalInstance().start(worker)

    def on_details_ready(self, info: MediaInfo) -> None:
        """Display extracted metadata and enable queueing.

        Args:
            info: The metadata returned by the extraction worker.
        """
        self.url_bar.set_busy(False)
        self._current_info = info
        self.format_selector.load(info)
        self.add_button.setEnabled(bool(info.formats))
        self.statusBar().showMessage(strings.STATUS_READY)

    def on_details_failed(self, message: str) -> None:
        """Report a failed extraction to the user.

        Args:
            message: Short, human-readable message from the domain error.
        """
        self.url_bar.set_busy(False)
        self.format_selector.clear()
        self.add_button.setEnabled(False)
        self.statusBar().showMessage(strings.STATUS_READY)
        QMessageBox.warning(self, strings.APP_NAME, message)

    def add_selected_to_queue(self) -> None:
        """Queue the loaded item in the selected format."""
        info = self._current_info
        option = self.format_selector.selected_format()
        if info is None or option is None:
            return

        task = DownloadTask(
            url=info.url,
            destination=self.settings.destination,
            format_id=option.format_id,
            output_template=self.settings.output_template,
            title=info.title,
        )
        self.queue_table.add_task(task, option.label)
        self.queue.submit(
            task,
            format_spec=build_format_spec(option),
            audio_only=option.is_audio_only,
        )
        self.statusBar().showMessage(strings.STATUS_QUEUED.format(title=info.title))

    def edit_settings(self) -> None:
        """Open the settings dialog and apply the result.

        New settings are written to disk immediately. The concurrency limit
        takes effect for downloads that start after this point; the
        destination and template apply to tasks queued after this point.
        """
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.settings = dialog.result_settings()
        save_settings(self.settings)
        self.queue.set_concurrency(self.settings.concurrency)
        self.statusBar().showMessage(strings.STATUS_SETTINGS_SAVED)

    def pause_selected(self) -> None:
        """Pause the selected task, keeping its partial file for a resume."""
        self._act_on_selection(self.queue.pause)

    def resume_selected(self) -> None:
        """Resume the selected paused or cancelled task."""
        self._act_on_selection(self.queue.resume)

    def cancel_selected(self) -> None:
        """Cancel the selected task."""
        self._act_on_selection(self.queue.cancel)

    def _act_on_selection(self, action: Callable[[str], None]) -> None:
        """Apply a queue action to the selected row and redraw it.

        Args:
            action: A queue method taking a task identifier.
        """
        task_id = self.queue_table.selected_task_id()
        if task_id is None:
            return
        action(task_id)
        task = self.queue.task(task_id)
        if task is not None:
            self.queue_table.update_task(task)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt's own name
        """Stop unfinished downloads before the window closes.

        Closing with work in flight is confirmed first, because cancelling
        discards the partial files. On confirmation the queue is cancelled and
        drained with the same bounded wait the command line uses, so a stalled
        download cannot hold the window open.

        Args:
            event: The close event, accepted or ignored depending on the answer.
        """
        running = self.queue.running_tasks()
        if not running:
            event.accept()
            return

        answer = QMessageBox.question(
            self,
            strings.CONFIRM_CLOSE_TITLE,
            strings.CONFIRM_CLOSE.format(count=len(running)),
        )
        if answer != QMessageBox.StandardButton.Yes:
            event.ignore()
            return

        self.queue.cancel_all()
        drained = self.queue.wait_for_done(int(INTERRUPT_DRAIN_TIMEOUT_SECONDS * MILLISECONDS))
        if not drained:
            logger.warning(
                "Downloads did not stop within %.1f seconds; closing anyway",
                INTERRUPT_DRAIN_TIMEOUT_SECONDS,
            )
        removed = self.queue.remove_partial_files()
        logger.info(
            "Closing with %d task(s) cancelled, %d partial file(s) removed",
            len(running),
            len(removed),
        )
        event.accept()

    def on_progress(self, update: ProgressUpdate) -> None:
        """Redraw a row from a progress sample.

        Args:
            update: The sample emitted by a download worker.
        """
        task = self.queue.task(update.task_id)
        if task is not None:
            self.queue_table.update_task(task)

    def on_task_finished(self, task_id: str) -> None:
        """Redraw a row once its download has finished.

        Args:
            task_id: Identifier of the finished task.
        """
        task = self.queue.task(task_id)
        if task is not None:
            self.queue_table.update_task(task)

    def on_task_failed(self, task_id: str, message: str) -> None:
        """Redraw a failed row and show the short message.

        Args:
            task_id: Identifier of the failed task.
            message: Short, human-readable message from the domain error.
        """
        task = self.queue.task(task_id)
        if task is not None:
            task.error_message = message
            self.queue_table.update_task(task)
        QMessageBox.warning(self, strings.APP_NAME, message)


def main() -> int:
    """Run the graphical interface.

    Returns:
        The Qt application exit code.
    """
    settings = resolve_settings()
    configure_logging(verbose=settings.verbose_logging)

    app = QApplication(sys.argv)
    app.setApplicationName(strings.APP_NAME)

    if find_ffmpeg() is None:
        logger.error("FFmpeg was not found on PATH")
        QMessageBox.critical(None, strings.APP_NAME, strings.ERR_FFMPEG_MISSING)

    window = MainWindow(settings)
    window.show()
    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
