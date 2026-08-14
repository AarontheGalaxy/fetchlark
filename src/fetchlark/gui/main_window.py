"""Main application window and the graphical entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget

from fetchlark import strings
from fetchlark.logging_setup import configure_logging

WINDOW_MIN_WIDTH = 900
WINDOW_MIN_HEIGHT = 560


class MainWindow(QMainWindow):
    """Top-level window hosting the URL bar, queue and status area."""

    def __init__(self) -> None:
        """Build the window and its child widgets."""
        super().__init__()
        self.setWindowTitle(strings.APP_NAME)
        self.setMinimumSize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)

        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.addWidget(QLabel(strings.APP_TAGLINE, central))
        self.setCentralWidget(central)


def main() -> int:
    """Run the graphical interface.

    Returns:
        The Qt application exit code.
    """
    configure_logging()
    app = QApplication(sys.argv)
    app.setApplicationName(strings.APP_NAME)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
