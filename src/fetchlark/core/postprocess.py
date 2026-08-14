"""FFmpeg detection and post-processing options.

FFmpeg is assumed to be installed and on ``PATH``. It is detected once at
start-up so that a missing binary produces a clear message rather than a
failure halfway through a download. yt-dlp invokes it; this module only decides
which post-processors to request.
"""

from __future__ import annotations

import logging
import shutil
from typing import Any

from fetchlark import strings
from fetchlark.core.errors import FFmpegMissing

logger = logging.getLogger(__name__)

FFMPEG_EXECUTABLE = "ffmpeg"
MERGE_CONTAINER = "mp4"
"""Container used when a video stream and an audio stream must be merged."""


def find_ffmpeg() -> str | None:
    """Locate the FFmpeg executable.

    Returns:
        The absolute path of the executable, or ``None`` when it is not on
        ``PATH``.
    """
    return shutil.which(FFMPEG_EXECUTABLE)


def require_ffmpeg() -> str:
    """Locate FFmpeg, raising if it is unavailable.

    Returns:
        The absolute path of the executable.

    Raises:
        FFmpegMissing: FFmpeg is not on ``PATH``.
    """
    path = find_ffmpeg()
    if path is None:
        logger.error("FFmpeg was not found on PATH")
        raise FFmpegMissing
    logger.info(strings.LOG_FFMPEG_FOUND, path)
    return path


def postprocessor_options(*, audio_only: bool, embed_metadata: bool = True) -> dict[str, Any]:
    """Build the yt-dlp options controlling post-processing.

    Args:
        audio_only: Whether the selected format produces a file with no video
            track. Audio-only downloads are extracted into a standalone audio
            file; everything else is merged into a single container.
        embed_metadata: Whether to embed title and publisher metadata, and a
            thumbnail when one is available, into the finished file.

    Returns:
        An options mapping to merge into the download options.
    """
    postprocessors: list[dict[str, Any]] = []
    options: dict[str, Any] = {}

    if audio_only:
        postprocessors.append({"key": "FFmpegExtractAudio", "preferredquality": "0"})
    else:
        options["merge_output_format"] = MERGE_CONTAINER

    if embed_metadata:
        postprocessors.append({"key": "FFmpegMetadata", "add_metadata": True})
        postprocessors.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
        options["writethumbnail"] = True

    options["postprocessors"] = postprocessors
    return options
