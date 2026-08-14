"""Metadata extraction: turn an address into a :class:`MediaInfo`.

yt-dlp is used as a library. Its exceptions never escape this module; they are
logged in full and re-raised as :mod:`fetchlark.core.errors` types carrying a
short display message.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, ExtractorError, UnsupportedError

from fetchlark import strings
from fetchlark.core.constants import (
    AUDIO_ONLY_FORMAT_ID,
    EXTRACTOR_RETRIES,
    NO_CODEC,
    SOCKET_TIMEOUT_SECONDS,
)
from fetchlark.core.errors import ExtractionFailed, NetworkError, UnsupportedURL
from fetchlark.core.models import FormatOption, MediaInfo

logger = logging.getLogger(__name__)

_NETWORK_HINTS = ("timed out", "connection", "temporary failure", "network", "unreachable")


def extraction_options() -> dict[str, Any]:
    """Return the yt-dlp options used for metadata-only requests.

    Returns:
        An options mapping that downloads nothing and stays quiet, so that
        yt-dlp writes no output of its own.
    """
    return {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "skip_download": True,
        "socket_timeout": SOCKET_TIMEOUT_SECONDS,
        "retries": EXTRACTOR_RETRIES,
        "logger": logger,
    }


def _to_int(value: object) -> int | None:
    """Coerce a yt-dlp numeric field to ``int``, tolerating ``None`` and floats."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    return None


def _to_float(value: object) -> float | None:
    """Coerce a yt-dlp numeric field to ``float``, tolerating ``None``."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _format_from_payload(payload: dict[str, Any]) -> FormatOption:
    """Build a :class:`FormatOption` from one entry of a yt-dlp ``formats`` list."""
    filesize = _to_int(payload.get("filesize")) or _to_int(payload.get("filesize_approx"))
    return FormatOption(
        format_id=str(payload.get("format_id", "")),
        extension=str(payload.get("ext", "")),
        height=_to_int(payload.get("height")),
        fps=_to_float(payload.get("fps")),
        filesize_bytes=filesize,
        vcodec=str(payload.get("vcodec") or NO_CODEC),
        acodec=str(payload.get("acodec") or NO_CODEC),
        note=str(payload.get("format_note") or ""),
    )


def enumerate_formats(payload: dict[str, Any]) -> tuple[FormatOption, ...]:
    """Enumerate the selectable formats of an extracted payload.

    Streams with neither a video nor an audio track (storyboards, for example)
    are dropped. Video streams are returned highest resolution first, followed
    by the synthetic audio-only entry.

    Args:
        payload: The mapping returned by ``YoutubeDL.extract_info``.

    Returns:
        Selectable formats, best first, ending with the audio-only entry when
        the media carries any audio at all.
    """
    options = [_format_from_payload(item) for item in payload.get("formats") or []]
    playable = [
        option for option in options if option.vcodec != NO_CODEC or option.acodec != NO_CODEC
    ]

    video = [option for option in playable if option.vcodec != NO_CODEC]
    video.sort(key=lambda option: (option.height or 0, option.fps or 0.0), reverse=True)

    audio = [option for option in playable if option.vcodec == NO_CODEC]
    if not audio and not any(option.acodec != NO_CODEC for option in video):
        return tuple(video)

    best_audio = max(audio, key=lambda option: option.filesize_bytes or 0, default=None)
    audio_only = FormatOption(
        format_id=AUDIO_ONLY_FORMAT_ID,
        extension=best_audio.extension if best_audio else "",
        filesize_bytes=best_audio.filesize_bytes if best_audio else None,
        acodec=best_audio.acodec if best_audio else "",
    )
    return (*video, audio_only)


def build_format_spec(option: FormatOption) -> str:
    """Translate a selected option into a yt-dlp format specification.

    A video-only stream is paired with the best available audio track so that
    the result has sound; yt-dlp merges the two with FFmpeg. A stream that
    already carries both tracks is requested on its own.

    Args:
        option: The option the user selected.

    Returns:
        A format specification string suitable for the ``format`` option.
    """
    if option.format_id == AUDIO_ONLY_FORMAT_ID:
        return "bestaudio/best"
    if option.vcodec != NO_CODEC and option.acodec == NO_CODEC:
        return f"{option.format_id}+bestaudio/{option.format_id}"
    return option.format_id


def select_format(
    formats: Sequence[FormatOption],
    *,
    format_id: str | None = None,
    max_height: int | None = None,
    audio_only: bool = False,
) -> FormatOption:
    """Choose one option from an enumerated list.

    Args:
        formats: The options offered for the media item, best first.
        format_id: Exact identifier to select. Takes precedence over the other
            criteria.
        max_height: Highest acceptable vertical resolution. The best option at
            or below this height is chosen.
        audio_only: Select the audio-only entry.

    Returns:
        The chosen option.

    Raises:
        ExtractionFailed: The list is empty, or nothing matches the criteria.
    """
    if not formats:
        raise ExtractionFailed

    if format_id is not None:
        for option in formats:
            if option.format_id == format_id:
                return option
        raise ExtractionFailed(strings.ERR_FORMAT_NOT_AVAILABLE.format(format_id=format_id))

    if audio_only:
        for option in formats:
            if option.is_audio_only:
                return option
        raise ExtractionFailed(strings.ERR_NO_AUDIO_ONLY_FORMAT)

    video = [option for option in formats if not option.is_audio_only]
    if not video:
        return formats[0]
    if max_height is None:
        return video[0]

    within_limit = [option for option in video if (option.height or 0) <= max_height]
    return within_limit[0] if within_limit else video[-1]


def media_info_from_payload(url: str, payload: dict[str, Any]) -> MediaInfo:
    """Convert a raw yt-dlp payload into a :class:`MediaInfo`.

    Args:
        url: The address the user submitted, kept verbatim.
        payload: The mapping returned by ``YoutubeDL.extract_info``.

    Returns:
        The metadata in the application's own vocabulary.
    """
    return MediaInfo(
        url=url,
        media_id=str(payload.get("id", "")),
        title=str(payload.get("title") or strings.TITLE_UNKNOWN),
        uploader=(str(payload["uploader"]) if payload.get("uploader") else None),
        duration_seconds=_to_float(payload.get("duration")),
        thumbnail_url=(str(payload["thumbnail"]) if payload.get("thumbnail") else None),
        formats=enumerate_formats(payload),
        extractor=str(payload.get("extractor_key") or payload.get("extractor") or ""),
    )


def _looks_like_network_failure(message: str) -> bool:
    """Return whether a yt-dlp message describes a transport-level failure."""
    lowered = message.lower()
    return any(hint in lowered for hint in _NETWORK_HINTS)


def fetch_media_info(url: str, *, options: dict[str, Any] | None = None) -> MediaInfo:
    """Read metadata for an address without downloading anything.

    Args:
        url: The address to inspect.
        options: Extra yt-dlp options merged over :func:`extraction_options`.
            Used by tests and by callers that need a custom logger.

    Returns:
        The extracted metadata, including the selectable formats.

    Raises:
        UnsupportedURL: No extractor handles the address.
        NetworkError: The request failed at the transport level.
        ExtractionFailed: The extractor ran but produced no usable metadata.
    """
    merged = extraction_options() | (options or {})
    logger.info("Extracting metadata for %s", url)
    try:
        with YoutubeDL(merged) as ydl:
            payload = ydl.extract_info(url, download=False)
    except UnsupportedError as exc:
        logger.warning("Unsupported address %s", url, exc_info=exc)
        raise UnsupportedURL from exc
    except (DownloadError, ExtractorError) as exc:
        logger.exception("Extraction failed for %s", url)
        if _looks_like_network_failure(str(exc)):
            raise NetworkError from exc
        raise ExtractionFailed from exc
    except OSError as exc:
        logger.exception("Transport failure while extracting %s", url)
        raise NetworkError from exc

    if not isinstance(payload, dict):
        logger.error("Extractor returned no metadata for %s", url)
        raise ExtractionFailed

    return media_info_from_payload(url, payload)
