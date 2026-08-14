"""Headless command-line interface.

The command line uses the same headless core as the graphical interface. It
owns its own concurrency (a :class:`~concurrent.futures.ThreadPoolExecutor`)
and its own progress rendering; the engine in :mod:`fetchlark.core` is unaware
of either.

All output goes through :func:`_emit` and :func:`_emit_error` so that there is
one place to change when the interface is translated or redirected.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any, TextIO

from fetchlark import __version__, strings
from fetchlark.config.settings import Settings, resolve_settings
from fetchlark.core.constants import (
    EXIT_FAILURE,
    EXIT_FFMPEG_MISSING,
    EXIT_SUCCESS,
    MAX_CONCURRENCY,
    MIN_CONCURRENCY,
    PROGRESS_STEP_PERCENT,
)
from fetchlark.core.downloader import run_download, validate_output_template
from fetchlark.core.errors import FetchlarkError
from fetchlark.core.extractor import build_format_spec, fetch_media_info, select_format
from fetchlark.core.models import DownloadTask, MediaInfo, ProgressUpdate, format_size
from fetchlark.core.postprocess import find_ffmpeg
from fetchlark.logging_setup import configure_logging

logger = logging.getLogger(__name__)


def _emit(message: str, stream: TextIO | None = None) -> None:
    """Write a line of ordinary output.

    Args:
        message: The line to write, without a trailing newline.
        stream: Destination stream. Defaults to standard output.
    """
    (stream or sys.stdout).write(f"{message}\n")


def _emit_error(message: str) -> None:
    """Write a line of error output to standard error.

    Args:
        message: The line to write, without a trailing newline.
    """
    sys.stderr.write(f"{message}\n")


def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser for the command-line interface.

    Returns:
        A parser covering every supported flag.
    """
    parser = argparse.ArgumentParser(
        prog="fetchlark",
        description=strings.APP_TAGLINE,
        epilog=strings.CLI_EPILOG,
    )
    parser.add_argument("urls", nargs="*", metavar="URL", help=strings.CLI_HELP_URLS)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    selection = parser.add_argument_group(strings.CLI_GROUP_SELECTION)
    selection.add_argument("-f", "--format", dest="format_id", help=strings.CLI_HELP_FORMAT)
    selection.add_argument(
        "-a", "--audio-only", action="store_true", help=strings.CLI_HELP_AUDIO_ONLY
    )
    selection.add_argument(
        "--max-height", type=int, metavar="PIXELS", help=strings.CLI_HELP_MAX_HEIGHT
    )

    output = parser.add_argument_group(strings.CLI_GROUP_OUTPUT)
    output.add_argument("-d", "--dest", type=Path, metavar="PATH", help=strings.CLI_HELP_DEST)
    output.add_argument("-t", "--template", metavar="TEMPLATE", help=strings.CLI_HELP_TEMPLATE)
    output.add_argument(
        "-c", "--concurrency", type=int, metavar="N", help=strings.CLI_HELP_CONCURRENCY
    )

    reporting = parser.add_argument_group(strings.CLI_GROUP_REPORTING)
    reporting.add_argument(
        "-F", "--list-formats", action="store_true", help=strings.CLI_HELP_LIST_FORMATS
    )
    reporting.add_argument("--json", action="store_true", help=strings.CLI_HELP_JSON)
    reporting.add_argument("-q", "--quiet", action="store_true", help=strings.CLI_HELP_QUIET)
    reporting.add_argument("-v", "--verbose", action="store_true", help=strings.CLI_HELP_VERBOSE)
    return parser


def _settings_overrides(args: argparse.Namespace) -> dict[str, Any]:
    """Collect the settings a command-line flag overrides.

    Args:
        args: The parsed arguments.

    Returns:
        A mapping suitable for
        :func:`~fetchlark.config.settings.resolve_settings`. Flags the user did
        not pass are absent, so the lower-precedence sources still apply.
    """
    return {
        "destination": str(args.dest) if args.dest else None,
        "output_template": args.template,
        "concurrency": args.concurrency,
        "verbose_logging": True if args.verbose else None,
    }


def format_media_summary(info: MediaInfo) -> str:
    """Render the one-line summary shown before a download starts.

    Args:
        info: The metadata to summarise.

    Returns:
        A line naming the title, publisher and duration.
    """
    return strings.LABEL_MEDIA_SUMMARY.format(
        title=info.title,
        uploader=info.uploader or strings.UPLOADER_UNKNOWN,
        duration=info.duration_display,
    )


def format_format_table(info: MediaInfo) -> list[str]:
    """Render the format list shown by ``--list-formats``.

    Args:
        info: The metadata whose formats should be listed.

    Returns:
        One line per format, with a header row first.
    """
    lines = [strings.CLI_FORMAT_TABLE_HEADER]
    for option in info.formats:
        lines.append(
            strings.CLI_FORMAT_TABLE_ROW.format(
                format_id=option.format_id,
                extension=option.extension or "-",
                label=option.label,
                note=option.note or "-",
            )
        )
    return lines


def media_info_as_json(info: MediaInfo) -> str:
    """Render metadata as a JSON document.

    Args:
        info: The metadata to serialise.

    Returns:
        An indented JSON document describing the item and its formats.
    """
    payload = asdict(info)
    payload["formats"] = [asdict(option) for option in info.formats]
    return json.dumps(payload, indent=2, sort_keys=True)


class _ProgressPrinter:
    """Renders progress samples as periodic one-line updates.

    A sample is printed only when the completed percentage has advanced by at
    least :data:`~fetchlark.core.constants.PROGRESS_STEP_PERCENT`, so a fast
    download does not flood the terminal.
    """

    def __init__(self, title: str) -> None:
        """Create the printer.

        Args:
            title: Title shown alongside each update.
        """
        self.title = title
        # Start one step back so that the first sample always prints.
        self._last_percent = -PROGRESS_STEP_PERCENT
        self._lock = threading.Lock()

    def __call__(self, update: ProgressUpdate) -> None:
        """Print a sample when it represents visible progress.

        Args:
            update: The sample emitted by the engine.
        """
        percent = update.percent
        with self._lock:
            if percent is None:
                line = strings.CLI_PROGRESS_UNKNOWN.format(
                    title=self.title,
                    downloaded=format_size(update.downloaded_bytes),
                    rate=update.speed_display,
                )
            else:
                if percent < self._last_percent + PROGRESS_STEP_PERCENT:
                    return
                self._last_percent = percent
                line = strings.CLI_PROGRESS.format(
                    title=self.title,
                    percent=percent,
                    downloaded=format_size(update.downloaded_bytes),
                    total=format_size(update.total_bytes),
                    rate=update.speed_display,
                    eta=update.eta_display,
                )
        _emit(line, sys.stderr)


def download_one(
    url: str,
    settings: Settings,
    args: argparse.Namespace,
    *,
    quiet: bool = False,
) -> bool:
    """Extract, select a format and download one address.

    Args:
        url: The address to download.
        settings: Effective settings supplying destination and template.
        args: Parsed arguments supplying the format criteria.
        quiet: Suppress progress and summary output.

    Returns:
        Whether the download completed successfully.
    """
    try:
        info = fetch_media_info(url)
        option = select_format(
            info.formats,
            format_id=args.format_id,
            max_height=args.max_height,
            audio_only=args.audio_only,
        )
    except FetchlarkError as exc:
        _emit_error(strings.CLI_ERROR.format(url=url, message=exc.user_message))
        return False

    if not quiet:
        _emit(format_media_summary(info))
        _emit(strings.CLI_CHOSEN_FORMAT.format(label=option.label))

    task = DownloadTask(
        url=url,
        destination=settings.destination,
        format_id=option.format_id,
        output_template=settings.output_template,
        title=info.title,
    )
    on_progress = None if quiet else _ProgressPrinter(info.title)

    try:
        run_download(
            task,
            format_spec=build_format_spec(option),
            audio_only=option.is_audio_only,
            on_progress=on_progress,
        )
    except FetchlarkError as exc:
        _emit_error(strings.CLI_ERROR.format(url=url, message=exc.user_message))
        return False

    if not quiet:
        _emit(strings.CLI_COMPLETED.format(path=task.output_path or settings.destination))
    return True


def report_one(url: str, *, as_json: bool) -> bool:
    """Print metadata for one address without downloading it.

    Args:
        url: The address to inspect.
        as_json: Render a JSON document instead of the format table.

    Returns:
        Whether the metadata could be read.
    """
    try:
        info = fetch_media_info(url)
    except FetchlarkError as exc:
        _emit_error(strings.CLI_ERROR.format(url=url, message=exc.user_message))
        return False

    if as_json:
        _emit(media_info_as_json(info))
    else:
        _emit(format_media_summary(info))
        for line in format_format_table(info):
            _emit(line)
    return True


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Argument vector to parse. Defaults to :data:`sys.argv` minus the
            program name.

    Returns:
        ``0`` when every address succeeded, ``1`` when any failed, ``3`` when
        FFmpeg is required but missing.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    settings = resolve_settings(_settings_overrides(args))
    configure_logging(verbose=settings.verbose_logging)

    if not args.urls:
        parser.print_help()
        return EXIT_SUCCESS

    problem = validate_output_template(settings.output_template)
    if problem is not None:
        _emit_error(problem)
        return EXIT_FAILURE

    reporting_only = args.list_formats or args.json
    if not reporting_only and find_ffmpeg() is None:
        _emit_error(strings.ERR_FFMPEG_MISSING)
        return EXIT_FFMPEG_MISSING

    if reporting_only:
        results = [report_one(url, as_json=args.json) for url in args.urls]
        return EXIT_SUCCESS if all(results) else EXIT_FAILURE

    concurrency = max(MIN_CONCURRENCY, min(MAX_CONCURRENCY, settings.concurrency))
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        outcomes = list(
            pool.map(
                lambda url: download_one(url, settings, args, quiet=args.quiet),
                args.urls,
            )
        )

    failures = outcomes.count(False)
    if failures and not args.quiet:
        _emit_error(strings.CLI_SUMMARY_FAILURES.format(count=failures))
    return EXIT_SUCCESS if not failures else EXIT_FAILURE


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
