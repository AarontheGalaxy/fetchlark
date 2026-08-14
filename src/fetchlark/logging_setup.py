"""Application-wide logging configuration.

Both entry points (the graphical interface and the command line) call
:func:`configure_logging` exactly once at start-up. Technical detail always
goes to the rotating log file; the interfaces show short human-readable
messages taken from :mod:`fetchlark.strings`.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

from platformdirs import user_log_path

from fetchlark import __version__, strings

LOG_FILE_NAME = "fetchlark.log"
LOG_MAX_BYTES = 2 * 1024 * 1024
LOG_BACKUP_COUNT = 3
LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


def log_file_path() -> Path:
    """Return the absolute path of the rotating log file for this platform.

    Returns:
        The log file path inside the user's platform-specific log directory.
    """
    directory = user_log_path(appname="fetchlark", appauthor=False, ensure_exists=True)
    return directory / LOG_FILE_NAME


def configure_logging(*, verbose: bool = False) -> Path:
    """Attach the rotating file handler to the root logger.

    Calling this more than once is safe: existing handlers are replaced rather
    than duplicated.

    Args:
        verbose: When true, also emit ``DEBUG`` records to the log file.

    Returns:
        The path of the log file that was configured.
    """
    path = log_file_path()
    handler = RotatingFileHandler(
        path,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter(LOG_FORMAT))

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
        existing.close()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if verbose else logging.INFO)

    sys.excepthook = _log_unhandled_exception

    logging.getLogger(__name__).info(strings.LOG_STARTUP, strings.APP_NAME, __version__)
    return path


def _log_unhandled_exception(
    exc_type: type[BaseException],
    exc: BaseException,
    traceback: TracebackType | None,
) -> None:
    """Write an otherwise-unhandled exception to the log file with its traceback.

    Args:
        exc_type: The exception class.
        exc: The exception instance.
        traceback: The traceback, when one is available.
    """
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, traceback)
        return
    logging.getLogger(__name__).critical("Unhandled exception", exc_info=(exc_type, exc, traceback))
