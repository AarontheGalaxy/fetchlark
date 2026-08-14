"""Format selection: a summary of the loaded item and a list of its formats."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from fetchlark import strings
from fetchlark.core.models import FormatOption, MediaInfo


class FormatSelector(QWidget):
    """Shows the loaded item and lets the user pick one of its formats."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the summary label and the format list.

        Args:
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self._summary = QLabel(strings.LABEL_NO_MEDIA, self)
        self._summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._combo = QComboBox(self)
        self._combo.setEnabled(False)
        self._options: list[FormatOption] = []

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel(strings.LABEL_FORMAT, self))
        row.addWidget(self._combo, stretch=1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._summary)
        layout.addLayout(row)

    def clear(self) -> None:
        """Return to the empty state, with no item loaded."""
        self._options = []
        self._combo.clear()
        self._combo.setEnabled(False)
        self._summary.setText(strings.LABEL_NO_MEDIA)

    def load(self, info: MediaInfo) -> None:
        """Display an extracted item and its formats.

        Args:
            info: The metadata to display. The best format is preselected.
        """
        self._options = list(info.formats)
        self._combo.clear()
        self._combo.addItems([option.label for option in self._options])
        self._combo.setEnabled(bool(self._options))
        self._summary.setText(
            strings.LABEL_MEDIA_SUMMARY.format(
                title=info.title,
                uploader=info.uploader or strings.UPLOADER_UNKNOWN,
                duration=info.duration_display,
            )
        )

    def selected_format(self) -> FormatOption | None:
        """Return the currently selected option, or ``None`` when empty."""
        index = self._combo.currentIndex()
        if index < 0 or index >= len(self._options):
            return None
        return self._options[index]
