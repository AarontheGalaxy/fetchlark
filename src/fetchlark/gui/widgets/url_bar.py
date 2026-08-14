"""Address entry: a text field and the button that starts metadata extraction."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget

from fetchlark import strings


class UrlBar(QWidget):
    """A single-line address field with a fetch button.

    Signals:
        submitted: Emitted with the trimmed address when the user presses the
            button or the Return key. Never emitted for an empty field.
    """

    submitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the field and the button.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._field = QLineEdit(self)
        self._field.setPlaceholderText(strings.URL_PLACEHOLDER)
        self._field.setClearButtonEnabled(True)
        self._button = QPushButton(strings.BUTTON_FETCH, self)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._field, stretch=1)
        layout.addWidget(self._button)

        self._button.clicked.connect(self._emit_submitted)
        self._field.returnPressed.connect(self._emit_submitted)

    def url(self) -> str:
        """Return the current address with surrounding whitespace removed."""
        return self._field.text().strip()

    def set_busy(self, busy: bool) -> None:
        """Disable the controls while an extraction is in flight.

        Args:
            busy: Whether an extraction is currently running.
        """
        self._button.setEnabled(not busy)
        self._field.setEnabled(not busy)

    def _emit_submitted(self) -> None:
        """Emit :attr:`submitted` unless the field is empty."""
        url = self.url()
        if url:
            self.submitted.emit(url)
