"""Shared fixtures.

The suite never touches the network. An autouse fixture replaces
:class:`socket.socket` with a stub that raises, so an accidental real request
fails loudly instead of silently reaching a remote host.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest


class _BlockedSocket:
    """Stand-in for :class:`socket.socket` that refuses to be constructed."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError("The test suite must not open network connections.")


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any test that attempts to open a socket."""
    monkeypatch.setattr(socket, "socket", _BlockedSocket)
    monkeypatch.setattr(socket, "create_connection", _BlockedSocket)


@pytest.fixture
def tmp_log_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Redirect the application log directory into a temporary path."""
    directory = tmp_path / "logs"
    directory.mkdir()
    monkeypatch.setattr(
        "fetchlark.logging_setup.user_log_path",
        lambda **_kwargs: directory,
    )
    yield directory
