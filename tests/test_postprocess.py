"""Tests for FFmpeg detection and post-processing option building."""

from __future__ import annotations

import pytest

from fetchlark.core.errors import FFmpegMissing
from fetchlark.core.postprocess import (
    MERGE_CONTAINER,
    find_ffmpeg,
    postprocessor_options,
    require_ffmpeg,
)


def test_find_ffmpeg_uses_path_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fetchlark.core.postprocess.shutil.which", lambda _name: "/usr/bin/ffmpeg")
    assert find_ffmpeg() == "/usr/bin/ffmpeg"


def test_require_ffmpeg_returns_the_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fetchlark.core.postprocess.shutil.which", lambda _name: "/usr/bin/ffmpeg")
    assert require_ffmpeg() == "/usr/bin/ffmpeg"


def test_require_ffmpeg_raises_when_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fetchlark.core.postprocess.shutil.which", lambda _name: None)
    with pytest.raises(FFmpegMissing):
        require_ffmpeg()


def test_video_downloads_are_merged_into_one_container() -> None:
    options = postprocessor_options(audio_only=False)
    assert options["merge_output_format"] == MERGE_CONTAINER
    keys = {entry["key"] for entry in options["postprocessors"]}
    assert "FFmpegExtractAudio" not in keys


def test_audio_only_downloads_request_extraction_and_no_merge() -> None:
    options = postprocessor_options(audio_only=True)
    keys = {entry["key"] for entry in options["postprocessors"]}
    assert "FFmpegExtractAudio" in keys
    assert "merge_output_format" not in options


def test_metadata_embedding_can_be_disabled() -> None:
    options = postprocessor_options(audio_only=False, embed_metadata=False)
    assert options["postprocessors"] == []
    assert "writethumbnail" not in options
