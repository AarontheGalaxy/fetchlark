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
import os
import sys
import threading
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import asdict
from pathlib import Path
from typing import Any, TextIO

from fetchlark import __version__, strings
from fetchlark.config.settings import Settings, resolve_settings
from fetchlark.core.constants import (
    EXIT_EXTRACTION_FAILED,
    EXIT_FAILURE,
    EXIT_FFMPEG_MISSING,
    EXIT_INTERRUPTED,
    EXIT_NETWORK_ERROR,
    EXIT_SUCCESS,
    INTERRUPT_DRAIN_TIMEOUT_SECONDS,
    MAX_CONCURRENCY,
    MIN_CONCURRENCY,
    PROGRESS_STEP_PERCENT,
)
from fetchlark.core.downloader import run_download, validate_output_template
from fetchlark.core.errors import (
    ExtractionFailed,
    FetchlarkError,
    FFmpegMissing,
    NetworkError,
    UnsupportedURL,
)
from fetchlark.core.extractor import build_format_spec, fetch_media_info, select_format
from fetchlark.core.models import (
    DownloadState,
    DownloadTask,
    MediaInfo,
    ProgressUpdate,
    format_size,
)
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


def _emit_human(message: str, *, json_mode: bool) -> None:
    """Write a message meant for a person, keeping it out of parsed output.

    Args:
        message: The line to write, without a trailing newline.
        json_mode: When true the line goes to standard error, so that standard
            output carries nothing but the JSON document.
    """
    _emit_error(message) if json_mode else _emit(message)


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
    """Renders progress samples, adapting to whether output is a terminal.

    On a terminal the line is redrawn in place with a carriage return, so a
    download occupies one line however long it runs. When output is redirected
    — a pipe, a file, a continuous integration log — each sample is written as
    an ordinary complete line instead, because a redrawing line becomes an
    unreadable smear of control characters in a captured log.

    In both modes a sample is skipped unless the completed percentage has
    advanced by at least
    :data:`~fetchlark.core.constants.PROGRESS_STEP_PERCENT`, so a fast download
    does not flood the output.
    """

    def __init__(self, title: str, stream: TextIO | None = None) -> None:
        """Create the printer.

        Args:
            title: Title shown alongside each update.
            stream: Destination stream. Defaults to standard error, so that
                progress never contaminates parsed standard output.
        """
        self.title = title
        self._stream = stream if stream is not None else sys.stderr
        self._interactive = bool(getattr(self._stream, "isatty", lambda: False)())
        # Start one step back so that the first sample always prints.
        self._last_percent = -PROGRESS_STEP_PERCENT
        self._lock = threading.Lock()

    @property
    def interactive(self) -> bool:
        """Return whether the destination stream is a terminal."""
        return self._interactive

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
            self._write(line)

    def _write(self, line: str) -> None:
        """Write one rendered line in whichever style the stream calls for."""
        if self._interactive:
            self._stream.write(f"\r{line}\x1b[K")
        else:
            self._stream.write(f"{line}\n")
        self._stream.flush()

    def finish(self) -> None:
        """Close the redrawn line so later output starts on a fresh row."""
        if self._interactive:
            self._stream.write("\n")
            self._stream.flush()


def exit_code_for(error: FetchlarkError) -> int:
    """Map a domain error onto the process exit code that reports it.

    Args:
        error: The error raised by the headless core.

    Returns:
        The exit code documented in ``docs/cli.md``. Errors with no more
        specific code report the generic failure code.
    """
    if isinstance(error, NetworkError):
        return EXIT_NETWORK_ERROR
    if isinstance(error, ExtractionFailed | UnsupportedURL):
        return EXIT_EXTRACTION_FAILED
    if isinstance(error, FFmpegMissing):
        return EXIT_FFMPEG_MISSING
    return EXIT_FAILURE


class PartialFileTracker:
    """Remembers the files a run is writing, so they can be cleaned up.

    yt-dlp writes to ``<name>.part`` while transferring and keeps a
    ``<name>.ytdl`` resume record beside it. When the user interrupts a run
    those two are meaningless on their own, so they are removed. A finished
    file is never touched: only the two partial suffixes are deleted.
    """

    PARTIAL_SUFFIXES = (".part", ".ytdl")

    def __init__(self) -> None:
        """Create an empty tracker."""
        self._paths: set[Path] = set()
        self._lock = threading.Lock()

    def record(self, filename: str | None) -> None:
        """Note a file yt-dlp reported as the current target.

        Args:
            filename: The path from a progress sample, if any.
        """
        if not filename:
            return
        with self._lock:
            self._paths.add(Path(filename))

    def cleanup(self) -> list[Path]:
        """Delete every partial file recorded so far.

        Returns:
            The paths that were removed, for logging and for tests.
        """
        with self._lock:
            candidates = set(self._paths)
        removed: list[Path] = []
        for path in sorted(candidates):
            for candidate in self._partials_for(path):
                try:
                    candidate.unlink()
                except FileNotFoundError:
                    continue
                except OSError:
                    logger.exception("Could not remove the partial file %s", candidate)
                    continue
                removed.append(candidate)
                logger.info("Removed partial file %s", candidate)
        return removed

    @classmethod
    def _partials_for(cls, path: Path) -> list[Path]:
        """Return the partial files that belong to one reported path."""
        base = path
        for suffix in cls.PARTIAL_SUFFIXES:
            if base.name.endswith(suffix):
                base = base.with_name(base.name[: -len(suffix)])
        return [base.with_name(base.name + suffix) for suffix in cls.PARTIAL_SUFFIXES]


def download_one(
    url: str,
    settings: Settings,
    args: argparse.Namespace,
    *,
    quiet: bool = False,
    cancel_event: threading.Event | None = None,
    tracker: PartialFileTracker | None = None,
) -> int:
    """Extract, select a format and download one address.

    Args:
        url: The address to download.
        settings: Effective settings supplying destination and template.
        args: Parsed arguments supplying the format criteria.
        quiet: Suppress progress and summary output.
        cancel_event: Shared event that stops the download when set.
        tracker: Records partial files so an interrupted run can remove them.

    Returns:
        An exit code: ``0`` on success, otherwise the code for the failure.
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
        return exit_code_for(exc)

    if not quiet:
        _emit_human(format_media_summary(info), json_mode=args.json)
        _emit_human(strings.CLI_CHOSEN_FORMAT.format(label=option.label), json_mode=args.json)

    task = DownloadTask(
        url=url,
        destination=settings.destination,
        format_id=option.format_id,
        output_template=settings.output_template,
        title=info.title,
    )
    printer = None if quiet else _ProgressPrinter(info.title)

    def on_progress(update: ProgressUpdate) -> None:
        if tracker is not None:
            tracker.record(update.filename)
        if printer is not None:
            printer(update)

    try:
        run_download(
            task,
            format_spec=build_format_spec(option),
            audio_only=option.is_audio_only,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )
    except FetchlarkError as exc:
        _emit_error(strings.CLI_ERROR.format(url=url, message=exc.user_message))
        return exit_code_for(exc)
    finally:
        if printer is not None:
            printer.finish()

    if task.state is DownloadState.CANCELLED:
        return EXIT_INTERRUPTED
    if not quiet:
        _emit_human(
            strings.CLI_COMPLETED.format(path=task.output_path or settings.destination),
            json_mode=args.json,
        )
    return EXIT_SUCCESS


def report_one(url: str, *, as_json: bool) -> int:
    """Print metadata for one address without downloading it.

    With ``as_json`` the JSON document is the only thing written to standard
    output; every human-readable message goes to standard error, so a caller
    can parse the stream without filtering it.

    Args:
        url: The address to inspect.
        as_json: Render a JSON document instead of the format table.

    Returns:
        An exit code: ``0`` when the metadata was read, otherwise the code for
        the failure.
    """
    try:
        info = fetch_media_info(url)
    except FetchlarkError as exc:
        _emit_error(strings.CLI_ERROR.format(url=url, message=exc.user_message))
        return exit_code_for(exc)

    if as_json:
        _emit(media_info_as_json(info))
    else:
        _emit(format_media_summary(info))
        for line in format_format_table(info):
            _emit(line)
    return EXIT_SUCCESS


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Argument vector to parse. Defaults to :data:`sys.argv` minus the
            program name.

    Returns:
        An exit code. See ``docs/cli.md`` for the full table: ``0`` success,
        ``1`` generic failure, ``3`` extraction failed, ``4`` network error,
        ``5`` FFmpeg missing, ``130`` interrupted.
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
    if find_ffmpeg() is None:
        # Reporting reads metadata only, so it runs without FFmpeg -- but the
        # warning still belongs on standard error, never in the JSON document.
        if not reporting_only:
            _emit_error(strings.ERR_FFMPEG_MISSING)
            return EXIT_FFMPEG_MISSING
        _emit_error(strings.CLI_WARN_FFMPEG_MISSING)

    if reporting_only:
        codes = [report_one(url, as_json=args.json) for url in args.urls]
        return _combine(codes)

    cancel_event = threading.Event()
    tracker = PartialFileTracker()
    concurrency = max(MIN_CONCURRENCY, min(MAX_CONCURRENCY, settings.concurrency))

    def run(url: str) -> int:
        return download_one(
            url,
            settings,
            args,
            quiet=args.quiet,
            cancel_event=cancel_event,
            tracker=tracker,
        )

    pool = ThreadPoolExecutor(max_workers=concurrency)
    futures = [pool.submit(run, url) for url in args.urls]
    try:
        wait(futures)
        codes = [future.result() for future in futures]
    except KeyboardInterrupt:
        return _interrupt(cancel_event, tracker, futures, pool, quiet=args.quiet)
    pool.shutdown(wait=True)

    failures = sum(1 for code in codes if code != EXIT_SUCCESS)
    if failures and not args.quiet:
        _emit_error(strings.CLI_SUMMARY_FAILURES.format(count=failures))
    return _combine(codes)


def _force_exit(code: int) -> None:
    """Leave the process immediately, without waiting for any thread.

    A stalled worker cannot be killed, and the executor's threads are not
    daemons, so a normal return would hang in the interpreter's own shutdown
    join. Buffers are flushed first, because :func:`os._exit` runs no cleanup.

    Args:
        code: The exit status to report.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    logging.shutdown()
    # The only exit a stalled non-daemon thread cannot block.
    os._exit(code)


def _interrupt(
    cancel_event: threading.Event,
    tracker: PartialFileTracker,
    futures: Sequence[Future[int]],
    pool: ThreadPoolExecutor,
    *,
    quiet: bool,
) -> int:
    """Stop every running download, clean up, and report the interrupt.

    Cancellation is cooperative: a download stops at its next progress sample,
    and a stalled transfer may never reach one. The drain is therefore bounded
    by :data:`~fetchlark.core.constants.INTERRUPT_DRAIN_TIMEOUT_SECONDS`, and a
    second interrupt during the drain skips the wait entirely. In both of those
    cases the partial files are still removed, and the process leaves through
    :func:`_force_exit` because a stalled non-daemon thread would otherwise
    block interpreter shutdown.

    Args:
        cancel_event: The shared event every download is watching.
        tracker: Records of the partial files this run created.
        futures: The submitted downloads, used to tell stopped from stalled.
        pool: The executor, shut down without waiting.
        quiet: Suppress the notices printed to standard error.

    Returns:
        :data:`~fetchlark.core.constants.EXIT_INTERRUPTED`, when the drain
        completed and a normal return is safe.
    """
    cancel_event.set()
    logger.info("Interrupted by the user; cancelling downloads")
    pool.shutdown(wait=False, cancel_futures=True)

    try:
        _, pending = wait(futures, timeout=INTERRUPT_DRAIN_TIMEOUT_SECONDS)
    except KeyboardInterrupt:
        pending = {future for future in futures if not future.done()}
        logger.warning("Interrupted again during the drain; exiting without waiting")
    else:
        if pending:
            logger.warning(
                "%d download(s) did not stop within %.1f seconds; exiting anyway",
                len(pending),
                INTERRUPT_DRAIN_TIMEOUT_SECONDS,
            )

    removed = tracker.cleanup()
    if not quiet:
        _emit_error(strings.CLI_INTERRUPTED.format(count=len(removed)))
        if pending:
            _emit_error(strings.CLI_INTERRUPT_STALLED)

    if pending:
        _force_exit(EXIT_INTERRUPTED)
    return EXIT_INTERRUPTED


def _combine(codes: Sequence[int]) -> int:
    """Reduce per-address exit codes to one code for the process.

    Args:
        codes: One code per address, in the order they were given.

    Returns:
        ``0`` when every address succeeded, otherwise the first specific
        failure code, so that the most informative outcome survives.
    """
    failures = [code for code in codes if code != EXIT_SUCCESS]
    if not failures:
        return EXIT_SUCCESS
    return failures[0]


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
