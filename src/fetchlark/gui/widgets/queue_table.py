"""The download queue, rendered as a table with one row per task."""

from __future__ import annotations

from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from fetchlark import strings
from fetchlark.core.models import DownloadTask, format_duration, format_size

COLUMN_TITLE: Final = 0
COLUMN_FORMAT: Final = 1
COLUMN_STATE: Final = 2
COLUMN_PROGRESS: Final = 3
COLUMN_RATE: Final = 4
COLUMN_ETA: Final = 5
COLUMN_SIZE: Final = 6
COLUMN_COUNT: Final = 7

PROGRESS_SCALE: Final = 100


class QueueTable(QTableWidget):
    """A read-only table showing every queued, running and finished task."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the table and its headers.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(0, COLUMN_COUNT, parent)
        self.setHorizontalHeaderLabels(
            [
                strings.COLUMN_TITLE,
                strings.COLUMN_FORMAT,
                strings.COLUMN_STATE,
                strings.COLUMN_PROGRESS,
                strings.COLUMN_RATE,
                strings.COLUMN_ETA,
                strings.COLUMN_SIZE,
            ]
        )
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        header.setSectionResizeMode(COLUMN_TITLE, QHeaderView.ResizeMode.Stretch)

        self._rows: dict[str, int] = {}
        self._bars: dict[str, QProgressBar] = {}

    def add_task(self, task: DownloadTask, format_label: str) -> None:
        """Append a row for a newly queued task.

        Args:
            task: The task to display.
            format_label: Human-readable description of the chosen format.
        """
        row = self.rowCount()
        self.insertRow(row)
        self._rows[task.task_id] = row

        self.setItem(row, COLUMN_TITLE, QTableWidgetItem(task.title))
        self.setItem(row, COLUMN_FORMAT, QTableWidgetItem(format_label))
        for column in (COLUMN_STATE, COLUMN_RATE, COLUMN_ETA, COLUMN_SIZE):
            self.setItem(row, column, QTableWidgetItem(""))

        bar = QProgressBar(self)
        bar.setRange(0, PROGRESS_SCALE)
        bar.setValue(0)
        bar.setTextVisible(True)
        self.setCellWidget(row, COLUMN_PROGRESS, bar)
        self._bars[task.task_id] = bar

        self.update_task(task)

    def selected_task_id(self) -> str | None:
        """Return the identifier of the selected row, or ``None``."""
        row = self.currentRow()
        for task_id, index in self._rows.items():
            if index == row:
                return task_id
        return None

    def update_task(self, task: DownloadTask) -> None:
        """Refresh the row of a task from its current state.

        Args:
            task: The task whose row should be redrawn. Unknown tasks are
                ignored, so a late signal cannot create a stray row.
        """
        row = self._rows.get(task.task_id)
        if row is None:
            return

        self._set_text(row, COLUMN_TITLE, task.title)
        self._set_text(row, COLUMN_STATE, strings.STATE_LABELS[task.state.value])
        self._set_text(
            row,
            COLUMN_RATE,
            strings.RATE_TEMPLATE.format(size=format_size(int(task.speed_bytes_per_second)))
            if task.speed_bytes_per_second
            else strings.RATE_UNKNOWN,
        )
        self._set_text(row, COLUMN_ETA, self._eta_text(task))
        self._set_text(row, COLUMN_SIZE, format_size(task.total_bytes))
        self._set_row_tooltip(row, task.error_message or "")

        bar = self._bars.get(task.task_id)
        if bar is not None:
            percent = task.percent
            bar.setRange(0, PROGRESS_SCALE if percent is not None else 0)
            if percent is not None:
                bar.setValue(int(percent))

    def _set_row_tooltip(self, row: int, text: str) -> None:
        """Attach the failure message to every cell of a row.

        Only the short message is shown here; the full technical detail, with
        the traceback, is in the log file.

        Args:
            row: The row to annotate.
            text: The message, or an empty string to clear it.
        """
        for column in range(self.columnCount()):
            item = self.item(row, column)
            if item is not None:
                item.setToolTip(text)

    @staticmethod
    def _eta_text(task: DownloadTask) -> str:
        """Return the remaining-time cell text for a task."""
        if task.eta_seconds is None:
            return strings.ETA_UNKNOWN
        return format_duration(task.eta_seconds)

    def _set_text(self, row: int, column: int, text: str) -> None:
        """Write a cell, creating the item when the cell is still empty."""
        item = self.item(row, column)
        if item is None:
            item = QTableWidgetItem()
            self.setItem(row, column, item)
        item.setText(text)
        item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
