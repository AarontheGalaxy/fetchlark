"""Settings dialog: destination folder, file-name template and concurrency."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from fetchlark import strings
from fetchlark.config.settings import Settings
from fetchlark.core.constants import MAX_CONCURRENCY, MIN_CONCURRENCY
from fetchlark.core.downloader import validate_output_template


class SettingsDialog(QDialog):
    """Edits a :class:`Settings` value.

    The dialog validates the file-name template with yt-dlp's own parser before
    it will close, so an unusable template can never reach the queue.
    """

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        """Build the form and fill it from the current settings.

        Args:
            settings: The settings to edit. Left unchanged; call
                :meth:`result_settings` to read the edited values.
            parent: Optional Qt parent.
        """
        super().__init__(parent)
        self.setWindowTitle(strings.DIALOG_SETTINGS_TITLE)
        self._settings = settings

        self._destination = QLineEdit(str(settings.destination), self)
        browse = QPushButton(strings.BUTTON_CHOOSE_FOLDER, self)
        browse.clicked.connect(self.choose_destination)
        destination_row = QHBoxLayout()
        destination_row.addWidget(self._destination, stretch=1)
        destination_row.addWidget(browse)

        self._template = QLineEdit(settings.output_template, self)
        self._concurrency = QSpinBox(self)
        self._concurrency.setRange(MIN_CONCURRENCY, MAX_CONCURRENCY)
        self._concurrency.setValue(settings.concurrency)
        self._verbose = QCheckBox(strings.LABEL_VERBOSE_LOGGING, self)
        self._verbose.setChecked(settings.verbose_logging)

        form = QFormLayout()
        form.addRow(strings.LABEL_DESTINATION, destination_row)
        form.addRow(strings.LABEL_TEMPLATE, self._template)
        form.addRow(strings.LABEL_CONCURRENCY, self._concurrency)
        form.addRow("", self._verbose)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def choose_destination(self) -> None:
        """Open a folder picker and write the choice into the field."""
        chosen = QFileDialog.getExistingDirectory(
            self,
            strings.DIALOG_CHOOSE_FOLDER_TITLE,
            self._destination.text(),
        )
        if chosen:
            self._destination.setText(chosen)

    def result_settings(self) -> Settings:
        """Return the edited settings.

        Returns:
            A new settings object; the one passed to the constructor is
            unchanged.
        """
        return Settings(
            destination=Path(self._destination.text()).expanduser(),
            output_template=self._template.text(),
            concurrency=self._concurrency.value(),
            verbose_logging=self._verbose.isChecked(),
        )

    def accept(self) -> None:
        """Validate the template, then close the dialog if it is usable."""
        problem = validate_output_template(self._template.text())
        if problem is not None:
            QMessageBox.warning(self, strings.DIALOG_SETTINGS_TITLE, problem)
            return
        super().accept()
