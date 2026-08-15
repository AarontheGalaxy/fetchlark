"""Output path safety: component sanitising and destination containment.

Two independent guarantees live here.

**Containment.** A template is allowed to create subdirectories —
``%(uploader)s/%(title)s.%(ext)s`` is a normal thing to want — so the rule
cannot be "no separators". Instead the resolved output path is compared against
the resolved destination before anything is written. Both sides are resolved
through symlinks, so a symlinked destination does not raise a false alarm and a
symlink planted inside it cannot be used to escape.

**Component sanitising.** yt-dlp already replaces path separators inside field
values, so a hostile title cannot escape on its own. It does not rewrite
Windows device names, strip trailing dots and spaces, or bound the length of a
component. Those are handled here, on every platform, so that a file written on
one system stays valid when it is copied to another.
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

from fetchlark.core.constants import (
    FALLBACK_COMPONENT,
    MAX_COMPONENT_BYTES,
    RESERVED_DEVICE_NAMES,
    RESERVED_NAME_SUFFIX,
)
from fetchlark.core.errors import UnsafeOutputPath

logger = logging.getLogger(__name__)

_TRAILING = " ."
"""Characters Windows silently drops from the end of a name."""

_CONTROL = {chr(code) for code in range(32)} | {chr(127)}
"""Control characters, including NUL, which no file system accepts in a name."""

_SEPARATORS = {"/", "\\"}
"""Path separators. A component that contains one is no longer one component."""

_SURROGATES = ("\ud800", "\udfff")
"""The surrogate range. A lone surrogate is not valid text and is never stored.

POSIX rejects one outright, because ``os.fsencode`` uses ``surrogateescape``
and only the ``\udc80``-``\udcff`` band maps back to real bytes. Windows
accepts the lot, because its ``fsencode`` uses ``surrogatepass``. The range is
therefore rejected here so that both platforms answer the same way.
"""

_MAX_SANITISE_PASSES = 3
"""Sanitising is applied until it stops changing the value, within this bound."""


def _strip_trailing(component: str) -> str:
    """Remove the trailing dots and spaces Windows would drop silently."""
    return component.rstrip(_TRAILING)


def _strip_unusable(component: str) -> str:
    """Remove characters that must never appear inside a single component.

    Control characters are rejected by every file system, and a NUL in
    particular makes the path unusable by the system calls underneath
    :meth:`Path.resolve`. Separators are removed too: yt-dlp normally replaces
    them inside field values, but this function is the guarantee, so it does
    not rely on that happening upstream.
    """
    unusable = _CONTROL | _SEPARATORS
    return "".join(character for character in component if character not in unusable)


def _is_reserved(component: str) -> bool:
    """Return whether a component matches a Windows device name.

    The check ignores case and any extension, because ``NUL.mp4`` resolves to
    the device just as ``NUL`` does.
    """
    stem = component.split(".", 1)[0]
    return stem.upper() in RESERVED_DEVICE_NAMES


def _truncate(component: str, limit: int = MAX_COMPONENT_BYTES) -> str:
    """Shorten a component to a byte budget without splitting a character.

    The extension is preserved when there is room for it, because it decides
    how the file is opened.

    Args:
        component: The component to shorten.
        limit: Budget in UTF-8 bytes.

    Returns:
        A component whose UTF-8 encoding is at most ``limit`` bytes.
    """
    if len(component.encode("utf-8")) <= limit:
        return component

    stem, dot, extension = component.rpartition(".")
    suffix = f"{dot}{extension}" if dot and len(extension.encode("utf-8")) < limit // 2 else ""
    head = stem if suffix else component

    budget = limit - len(suffix.encode("utf-8"))
    # Decoding with 'ignore' drops a trailing partial sequence rather than
    # emitting a broken character, which is exactly the behaviour wanted here.
    truncated = head.encode("utf-8")[:budget].decode("utf-8", errors="ignore")
    return f"{truncated}{suffix}"


def sanitize_component(component: str) -> str:
    """Make one path component safe on every supported platform.

    Trailing dots and spaces are removed, Windows device names gain a suffix,
    and the result is bounded in length. A component that sanitises away to
    nothing becomes :data:`~fetchlark.core.constants.FALLBACK_COMPONENT`.

    Args:
        component: One path component. A separator inside it is removed
            rather than honoured, so the result is always a single component.

    Returns:
        The sanitised component. Applying this function again changes nothing.
    """
    result = component
    for _ in range(_MAX_SANITISE_PASSES):
        candidate = _strip_trailing(_strip_unusable(result))
        if _is_reserved(candidate):
            stem, dot, extension = candidate.partition(".")
            candidate = f"{stem}{RESERVED_NAME_SUFFIX}{dot}{extension}"
        candidate = _strip_trailing(_truncate(candidate))
        if candidate == result:
            break
        result = candidate
    return result or FALLBACK_COMPONENT


def _is_structural(part: str) -> bool:
    r"""Return whether a path part carries structure rather than a name.

    Roots (``/``, ``//``, ``C:\\``), ``.`` and ``..`` all say where to look
    rather than what to call something, so they are dropped instead of being
    rewritten into a file name.
    """
    return part in {"", ".", ".."} or not part.strip("/\\") or part.endswith(":\\")


def is_representable(path: Path) -> bool:
    """Return whether the file system could hold a path at all.

    A path carrying a NUL byte, another control character, or a lone surrogate
    is not a name that can be stored portably. Every one of those is reported
    differently by platform, which is exactly why the check lives here rather
    than being left to whichever exception a platform happens to raise:

    - A NUL makes POSIX raise ``ValueError`` from the ``lstat`` underneath
      :meth:`Path.resolve`, while Windows swallows it (CPython gh-106242) and
      hands back the string with the NUL still in it, so containment reduces to
      a string comparison that answers "inside".
    - A lone surrogate fails ``os.fsencode`` on POSIX, where the codec is
      ``surrogateescape``, but passes on Windows, where it is
      ``surrogatepass``.

    Rejecting the surrogate range also refuses a POSIX path whose name holds
    undecodable bytes. That is deliberate: such a path cannot be represented
    portably, and refusing to write into it is the safe answer.

    Args:
        path: The path to inspect.

    Returns:
        Whether every character in the path can be stored in a file name.
    """
    text = str(path)
    if any(character in _CONTROL for character in text):
        return False
    if any(_SURROGATES[0] <= character <= _SURROGATES[1] for character in text):
        return False
    try:
        os.fsencode(text)
    except (UnicodeEncodeError, ValueError):
        return False
    return True


def is_within(destination: Path, candidate: Path) -> bool:
    """Return whether a path resolves to somewhere inside a directory.

    Both paths are resolved first, so symlinks on either side are followed
    before the comparison. A candidate equal to the destination itself counts
    as inside.

    Args:
        destination: The directory downloads are confined to.
        candidate: The path that would be written.

    Returns:
        Whether ``candidate`` is the destination or lies beneath it. A path the
        file system cannot represent, or that the system cannot resolve, counts
        as outside on every platform: it can never be a safe place to write.
    """
    if not is_representable(candidate) or not is_representable(destination):
        logger.warning(
            "Refusing %s: the file system cannot represent that path", candidate.as_posix()
        )
        return False
    try:
        return resolve_strictly(candidate).is_relative_to(resolve_strictly(destination))
    except (ValueError, OSError):
        logger.warning("Could not resolve %s; treating it as outside the destination", candidate)
        return False


def resolve_strictly(path: Path) -> Path:
    """Resolve a path as far as it exists, following symlinks.

    :meth:`Path.resolve` already tolerates missing components, which matters
    here because the output file does not exist yet while its parent directory
    usually does.

    Args:
        path: The path to resolve.

    Returns:
        An absolute path with symlinks followed and ``..`` segments removed.
    """
    return Path(path).expanduser().resolve()


def ensure_within(destination: Path, candidate: Path) -> Path:
    """Confirm a path stays inside the destination, or refuse it.

    Args:
        destination: The directory downloads are confined to.
        candidate: The path that would be written.

    Returns:
        The resolved candidate path.

    Raises:
        UnsafeOutputPath: The candidate resolves outside the destination.
    """
    if not is_within(destination, candidate):
        logger.error("Refusing to write %s: outside the destination %s", candidate, destination)
        raise UnsafeOutputPath
    return resolve_strictly(candidate)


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
