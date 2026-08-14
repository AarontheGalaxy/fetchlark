"""Tests for the settings dialog and the template validator."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from fetchlark.config.settings import Settings
from fetchlark.core.downloader import validate_output_template
from fetchlark.gui.widgets.settings_dialog import SettingsDialog


@pytest.mark.parametrize(
    "template",
    ["%(title)s.%(ext)s", "%(uploader)s/%(title)s [%(id)s].%(ext)s", "%(upload_date>%Y)s.%(ext)s"],
)
def test_valid_templates_are_accepted(template: str) -> None:
    assert validate_output_template(template) is None


@pytest.mark.parametrize("template", ["", "   ", "%(title)"])
def test_invalid_templates_are_rejected(template: str) -> None:
    assert validate_output_template(template) is not None


def test_dialog_reports_the_edited_values(qtbot: QtBot, tmp_path: Path) -> None:
    dialog = SettingsDialog(Settings.defaults())
    qtbot.addWidget(dialog)

    dialog._destination.setText(str(tmp_path))
    dialog._template.setText("%(id)s.%(ext)s")
    dialog._concurrency.setValue(4)
    dialog._verbose.setChecked(True)

    result = dialog.result_settings()
    assert result.destination == tmp_path
    assert result.output_template == "%(id)s.%(ext)s"
    assert result.concurrency == 4
    assert result.verbose_logging is True


def test_dialog_refuses_to_close_with_an_unusable_template(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    warnings: list[str] = []
    monkeypatch.setattr(
        "fetchlark.gui.widgets.settings_dialog.QMessageBox.warning",
        lambda _parent, _title, message: warnings.append(message),
    )

    dialog = SettingsDialog(Settings.defaults())
    qtbot.addWidget(dialog)
    dialog._template.setText("%(title)")
    dialog.accept()

    assert warnings
    assert not dialog.isVisible() or dialog.result() == 0


def test_folder_picker_writes_the_choice_into_the_field(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "fetchlark.gui.widgets.settings_dialog.QFileDialog.getExistingDirectory",
        lambda *_args, **_kwargs: str(tmp_path),
    )
    dialog = SettingsDialog(Settings.defaults())
    qtbot.addWidget(dialog)
    dialog.choose_destination()
    assert dialog._destination.text() == str(tmp_path)
