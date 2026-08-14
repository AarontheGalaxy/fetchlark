"""Tests for loading, validating, saving and resolving user settings."""

from __future__ import annotations

import json
from pathlib import Path

from fetchlark.config.settings import (
    Settings,
    load_settings,
    resolve_settings,
    save_settings,
    settings_from_mapping,
    with_destination,
)
from fetchlark.core.constants import (
    DEFAULT_CONCURRENCY,
    DEFAULT_OUTPUT_TEMPLATE,
    MAX_CONCURRENCY,
    MIN_CONCURRENCY,
)


def test_defaults_are_self_consistent() -> None:
    settings = Settings.defaults()
    assert settings.output_template == DEFAULT_OUTPUT_TEMPLATE
    assert settings.concurrency == DEFAULT_CONCURRENCY
    assert settings.verbose_logging is False


def test_missing_file_yields_defaults(tmp_path: Path) -> None:
    assert load_settings(tmp_path / "absent.json") == Settings.defaults()


def test_malformed_json_yields_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_settings(path) == Settings.defaults()


def test_non_object_document_yields_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_settings(path) == Settings.defaults()


def test_round_trip(tmp_path: Path) -> None:
    original = Settings(
        destination=tmp_path / "out",
        output_template="%(id)s.%(ext)s",
        concurrency=4,
        verbose_logging=True,
    )
    path = save_settings(original, tmp_path / "nested" / "settings.json")
    assert load_settings(path) == original


def test_unknown_keys_are_ignored() -> None:
    settings = settings_from_mapping({"destination": "/tmp/x", "nonsense": 1})
    assert settings.destination == Path("/tmp/x")
    assert settings.concurrency == DEFAULT_CONCURRENCY


def test_invalid_types_fall_back_to_the_base_value() -> None:
    base = Settings(destination=Path("/base"), output_template="t", concurrency=3)
    settings = settings_from_mapping(
        {"destination": 42, "output_template": "   ", "verbose_logging": "yes"}, base
    )
    assert settings.destination == Path("/base")
    assert settings.output_template == "t"
    assert settings.verbose_logging is False


def test_concurrency_is_clamped() -> None:
    assert settings_from_mapping({"concurrency": 0}).concurrency == MIN_CONCURRENCY
    assert settings_from_mapping({"concurrency": 99}).concurrency == MAX_CONCURRENCY
    assert settings_from_mapping({"concurrency": "two"}).concurrency == DEFAULT_CONCURRENCY
    assert settings_from_mapping({"concurrency": True}).concurrency == DEFAULT_CONCURRENCY


def test_destination_expands_the_home_marker() -> None:
    settings = settings_from_mapping({"destination": "~/media"})
    assert "~" not in str(settings.destination)


def test_environment_overrides_the_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"concurrency": 2, "destination": str(tmp_path)}), encoding="utf-8")

    settings = resolve_settings(
        path=path,
        environ={"FETCHLARK_CONCURRENCY": "5", "FETCHLARK_OUTPUT_TEMPLATE": "%(id)s.%(ext)s"},
    )
    assert settings.concurrency == 5
    assert settings.output_template == "%(id)s.%(ext)s"
    assert settings.destination == tmp_path


def test_command_line_overrides_the_environment(tmp_path: Path) -> None:
    settings = resolve_settings(
        {"concurrency": 1},
        path=tmp_path / "absent.json",
        environ={"FETCHLARK_CONCURRENCY": "5"},
    )
    assert settings.concurrency == 1


def test_none_overrides_are_treated_as_absent(tmp_path: Path) -> None:
    settings = resolve_settings(
        {"concurrency": None},
        path=tmp_path / "absent.json",
        environ={"FETCHLARK_CONCURRENCY": "5"},
    )
    assert settings.concurrency == 5


def test_non_numeric_environment_concurrency_is_ignored(tmp_path: Path) -> None:
    settings = resolve_settings(
        path=tmp_path / "absent.json",
        environ={"FETCHLARK_CONCURRENCY": "many"},
    )
    assert settings.concurrency == DEFAULT_CONCURRENCY


def test_with_destination_returns_a_copy(tmp_path: Path) -> None:
    original = Settings.defaults()
    updated = with_destination(original, tmp_path)
    assert updated.destination == tmp_path
    assert original.destination != tmp_path
