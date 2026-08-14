"""Domain exceptions.

Library-specific exceptions from yt-dlp are caught at the boundary of
:mod:`fetchlark.core` and re-raised as one of these. Each carries a short
message suitable for display; the original exception is kept as the cause so
that the full technical detail reaches the log file.
"""

from __future__ import annotations

from fetchlark import strings


class FetchlarkError(Exception):
    """Base class for every error this application raises deliberately."""

    default_message = strings.ERR_UNEXPECTED

    def __init__(self, message: str | None = None) -> None:
        """Create the error.

        Args:
            message: Display message. Falls back to the class default, which is
                a translated string from :mod:`fetchlark.strings`.
        """
        super().__init__(message or self.default_message)

    @property
    def user_message(self) -> str:
        """Return the short, human-readable message for display.

        Returns:
            The message passed to the constructor, or the class default.
        """
        return str(self)


class UnsupportedURL(FetchlarkError):
    """The address is not a media page, or no extractor handles it."""

    default_message = strings.ERR_UNSUPPORTED_URL


class ExtractionFailed(FetchlarkError):
    """Metadata could not be read, though the address looked supported."""

    default_message = strings.ERR_EXTRACTION_FAILED


class DownloadFailed(FetchlarkError):
    """The transfer failed for a reason that is not covered more precisely."""

    default_message = strings.ERR_DOWNLOAD_FAILED


class NetworkError(FetchlarkError):
    """A transport-level failure: timeout, refused connection, DNS failure."""

    default_message = strings.ERR_NETWORK


class UnsafeOutputPath(FetchlarkError):
    """The resolved output path lies outside the destination directory."""

    default_message = strings.ERR_UNSAFE_OUTPUT_PATH


class DiskFull(FetchlarkError):
    """The destination volume ran out of space."""

    default_message = strings.ERR_DISK_FULL


class FFmpegMissing(FetchlarkError):
    """FFmpeg was not found on ``PATH``."""

    default_message = strings.ERR_FFMPEG_MISSING
