"""Tests for the command-line entry point."""

from __future__ import annotations

from pathlib import Path

import pytest

from fetchlark import __version__, cli


def test_version_flag_exits_zero_and_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["--version"])
    assert exc_info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_main_configures_logging(tmp_log_dir: Path) -> None:
    assert cli.main([]) == 0
    assert (tmp_log_dir / "fetchlark.log").exists()
