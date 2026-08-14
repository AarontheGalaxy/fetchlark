"""Headless command-line interface."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from fetchlark import __version__, strings
from fetchlark.logging_setup import configure_logging


def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser for the command-line interface.

    Returns:
        A parser covering every supported flag.
    """
    parser = argparse.ArgumentParser(
        prog="fetchlark",
        description=strings.APP_TAGLINE,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Write debug-level detail to the log file.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface.

    Args:
        argv: Argument vector to parse. Defaults to :data:`sys.argv` minus the
            program name.

    Returns:
        A process exit code: ``0`` on success.
    """
    args = build_parser().parse_args(argv)
    configure_logging(verbose=args.verbose)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
