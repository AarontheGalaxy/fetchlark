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


SAMPLE_PAYLOAD: dict[str, Any] = {
    "id": "PLACEHOLDER",
    "title": "Openly Licensed Sample",
    "uploader": "Example Publisher",
    "duration": 125.0,
    "thumbnail": "https://example.com/thumb.jpg",
    "extractor_key": "Generic",
    "formats": [
        {
            "format_id": "sb0",
            "ext": "mhtml",
            "vcodec": "none",
            "acodec": "none",
            "height": 90,
        },
        {
            "format_id": "140",
            "ext": "m4a",
            "vcodec": "none",
            "acodec": "mp4a.40.2",
            "filesize": 2_000_000,
        },
        {
            "format_id": "137",
            "ext": "mp4",
            "vcodec": "avc1.640028",
            "acodec": "none",
            "height": 1080,
            "fps": 30,
            "filesize": 50_000_000,
        },
        {
            "format_id": "136",
            "ext": "mp4",
            "vcodec": "avc1.4d401f",
            "acodec": "none",
            "height": 720,
            "fps": 30,
            "filesize_approx": 25_000_000,
        },
    ],
}


class FakeYoutubeDL:
    """Stand-in for ``yt_dlp.YoutubeDL`` used as a context manager.

    Instances record the options they were built with and the calls they
    received, so tests can assert on what the core layer asked yt-dlp to do.
    """

    instances: list[FakeYoutubeDL] = []

    payload: dict[str, Any] | None = SAMPLE_PAYLOAD
    error: Exception | None = None

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        self.options: dict[str, Any] = options or {}
        self.extract_calls: list[tuple[str, bool]] = []
        type(self).instances.append(self)

    def __enter__(self) -> FakeYoutubeDL:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def extract_info(self, url: str, download: bool = True) -> dict[str, Any] | None:
        self.extract_calls.append((url, download))
        error = type(self).error
        if error is not None:
            raise error
        return type(self).payload


@pytest.fixture
def fake_ydl(monkeypatch: pytest.MonkeyPatch) -> Iterator[type[FakeYoutubeDL]]:
    """Replace ``YoutubeDL`` inside the extractor with a recording double."""

    class Double(FakeYoutubeDL):
        instances: list[FakeYoutubeDL] = []
        payload: dict[str, Any] | None = SAMPLE_PAYLOAD
        error: Exception | None = None

    monkeypatch.setattr("fetchlark.core.extractor.YoutubeDL", Double)
    yield Double


class FakeDownloadYoutubeDL(FakeYoutubeDL):
    """Double that replays a scripted progress sequence through the hooks.

    ``events`` are passed to every registered progress hook in order, so tests
    can drive the real hook code, including its cancellation check.
    """

    events: list[dict[str, Any]] = []
    result: dict[str, Any] | None = None
    filter_payload: dict[str, Any] | None = None
    filename_override: str | None = None

    def prepare_filename(self, payload: dict[str, Any]) -> str:
        """Mimic yt-dlp's own expansion closely enough to exercise the checks."""
        override = type(self).filename_override
        if override is not None:
            return override
        home = self.options.get("paths", {}).get("home", ".")
        title = str(payload.get("title", "item"))
        extension = str(payload.get("ext", "mp4"))
        return str(Path(home) / f"{title}.{extension}")

    def extract_info(self, url: str, download: bool = True) -> dict[str, Any] | None:
        self.extract_calls.append((url, download))
        error = type(self).error

        # yt-dlp calls the match filter with the payload it is about to
        # download, before writing anything. A rejection skips the item.
        match_filter = self.options.get("match_filter")
        payload = type(self).filter_payload
        if (
            match_filter is not None
            and payload is not None
            and match_filter(payload, incomplete=False) is not None
        ):
            return None

        for event in type(self).events:
            for hook in self.options.get("progress_hooks", []):
                hook(event)
        if error is not None:
            raise error
        return type(self).result


@pytest.fixture
def fake_download_ydl(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[type[FakeDownloadYoutubeDL]]:
    """Replace ``YoutubeDL`` inside the downloader with a scriptable double."""

    class Double(FakeDownloadYoutubeDL):
        instances: list[FakeYoutubeDL] = []
        events: list[dict[str, Any]] = []
        error: Exception | None = None
        result: dict[str, Any] | None = None
        filter_payload: dict[str, Any] | None = None
        filename_override: str | None = None

    monkeypatch.setattr("fetchlark.core.downloader.YoutubeDL", Double)
    yield Double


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
