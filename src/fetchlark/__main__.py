"""Module entry point: ``python -m fetchlark``.

With no arguments the graphical interface starts; with any argument the
command-line interface handles the invocation.
"""

from __future__ import annotations

import sys


def main() -> int:
    """Dispatch to the graphical or command-line interface.

    Returns:
        The exit code of whichever interface ran.
    """
    if len(sys.argv) > 1:
        from fetchlark.cli import main as cli_main

        return cli_main()

    from fetchlark.gui.main_window import main as gui_main

    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
