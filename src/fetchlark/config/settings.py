"""User settings: a small JSON document in the platform configuration directory.

Values are validated on load. An unreadable file, an unknown key, or a value of
the wrong type never stops the application: the offending entry is replaced by
its default and the problem is written to the log file.

Precedence, highest first: command-line flag, ``FETCHLARK_*`` environment
variable, configuration file, built-in default. The first two are applied by
:func:`resolve_settings`; the caller supplies the flag values.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Final

from platformdirs import user_config_path, user_downloads_path

from fetchlark.core.constants import (
    DEFAULT_CONCURRENCY,
    DEFAULT_OUTPUT_TEMPLATE,
    MAX_CONCURRENCY,
    MIN_CONCURRENCY,
)

logger = logging.getLogger(__name__)

APP_DIR_NAME: Final = "fetchlark"
CONFIG_FILE_NAME: Final = "settings.json"
ENV_PREFIX: Final = "FETCHLARK_"


def default_destination() -> Path:
    """Return the directory downloads are written to when nothing is configured.

    Returns:
        The user's downloads directory, with an application subdirectory.
    """
    return user_downloads_path() / APP_DIR_NAME


def settings_path() -> Path:
    """Return the absolute path of the settings file for this platform.

    Returns:
        For example ``~/.config/fetchlark/settings.json`` on Linux.
    """
    return user_config_path(appname=APP_DIR_NAME, appauthor=False) / CONFIG_FILE_NAME


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated user settings.

    Attributes:
        destination: Directory finished files are written to.
        output_template: yt-dlp output template for file names.
        concurrency: How many downloads may run at the same time.
        verbose_logging: Whether the log file records debug-level detail.
    """

    destination: Path
    output_template: str = DEFAULT_OUTPUT_TEMPLATE
    concurrency: int = DEFAULT_CONCURRENCY
    verbose_logging: bool = False

    @classmethod
    def defaults(cls) -> Settings:
        """Return the built-in defaults.

        Returns:
            A settings object with no user customisation applied.
        """
        return cls(destination=default_destination())

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation.

        Returns:
            A mapping with the destination rendered as a string.
        """
        data = asdict(self)
        data["destination"] = str(self.destination)
        return data


def _coerce_concurrency(value: object, fallback: int) -> int:
    """Clamp a concurrency value into the supported range, or fall back."""
    if isinstance(value, bool) or not isinstance(value, int):
        logger.warning("Ignoring non-integer concurrency value %r", value)
        return fallback
    clamped = max(MIN_CONCURRENCY, min(MAX_CONCURRENCY, value))
    if clamped != value:
        logger.warning(
            "Clamped concurrency %d into [%d, %d]", value, MIN_CONCURRENCY, MAX_CONCURRENCY
        )
    return clamped


def settings_from_mapping(data: dict[str, Any], base: Settings | None = None) -> Settings:
    """Build settings from an untrusted mapping.

    Unknown keys are ignored and values of the wrong type are replaced by the
    corresponding value from ``base``.

    Args:
        data: Parsed JSON document, or any mapping of candidate values.
        base: Settings to fall back to. Defaults to the built-in defaults.

    Returns:
        A fully validated settings object.
    """
    current = base or Settings.defaults()

    destination = current.destination
    raw_destination = data.get("destination")
    if isinstance(raw_destination, str) and raw_destination:
        destination = Path(raw_destination).expanduser()
    elif raw_destination is not None:
        logger.warning("Ignoring invalid destination value %r", raw_destination)

    template = current.output_template
    raw_template = data.get("output_template")
    if isinstance(raw_template, str) and raw_template.strip():
        template = raw_template
    elif raw_template is not None:
        logger.warning("Ignoring invalid output template %r", raw_template)

    concurrency = current.concurrency
    if "concurrency" in data:
        concurrency = _coerce_concurrency(data["concurrency"], current.concurrency)

    verbose = current.verbose_logging
    raw_verbose = data.get("verbose_logging")
    if isinstance(raw_verbose, bool):
        verbose = raw_verbose
    elif raw_verbose is not None:
        logger.warning("Ignoring invalid verbose_logging value %r", raw_verbose)

    unknown = set(data) - {"destination", "output_template", "concurrency", "verbose_logging"}
    if unknown:
        logger.warning("Ignoring unknown settings keys: %s", ", ".join(sorted(unknown)))

    return Settings(
        destination=destination,
        output_template=template,
        concurrency=concurrency,
        verbose_logging=verbose,
    )


def load_settings(path: Path | None = None) -> Settings:
    """Read the settings file, falling back to defaults on any problem.

    Args:
        path: File to read. Defaults to :func:`settings_path`.

    Returns:
        The validated settings. A missing or malformed file yields the
        built-in defaults.
    """
    target = path or settings_path()
    try:
        raw = target.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.info("No settings file at %s; using defaults", target)
        return Settings.defaults()
    except OSError:
        logger.exception("Could not read settings from %s; using defaults", target)
        return Settings.defaults()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.exception("Settings file %s is not valid JSON; using defaults", target)
        return Settings.defaults()

    if not isinstance(data, dict):
        logger.error("Settings file %s does not contain an object; using defaults", target)
        return Settings.defaults()

    return settings_from_mapping(data)


def save_settings(settings: Settings, path: Path | None = None) -> Path:
    """Write settings to disk, creating the configuration directory if needed.

    Args:
        settings: The settings to persist.
        path: File to write. Defaults to :func:`settings_path`.

    Returns:
        The path that was written.
    """
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(settings.to_dict(), indent=2) + "\n", encoding="utf-8")
    logger.info("Wrote settings to %s", target)
    return target


def _from_environment(environ: dict[str, str]) -> dict[str, Any]:
    """Extract recognised ``FETCHLARK_*`` variables as a settings mapping."""
    mapping: dict[str, Any] = {}
    if destination := environ.get(f"{ENV_PREFIX}DESTINATION"):
        mapping["destination"] = destination
    if template := environ.get(f"{ENV_PREFIX}OUTPUT_TEMPLATE"):
        mapping["output_template"] = template
    if raw_concurrency := environ.get(f"{ENV_PREFIX}CONCURRENCY"):
        try:
            mapping["concurrency"] = int(raw_concurrency)
        except ValueError:
            logger.warning("Ignoring non-numeric %sCONCURRENCY=%r", ENV_PREFIX, raw_concurrency)
    return mapping


def resolve_settings(
    overrides: dict[str, Any] | None = None,
    *,
    path: Path | None = None,
    environ: dict[str, str] | None = None,
) -> Settings:
    """Combine every source of configuration in precedence order.

    Command-line overrides win over environment variables, which win over the
    configuration file, which wins over the built-in defaults.

    Args:
        overrides: Values supplied on the command line. Entries whose value is
            ``None`` are treated as absent.
        path: Settings file to read. Defaults to :func:`settings_path`.
        environ: Environment to inspect. Defaults to :data:`os.environ`.

    Returns:
        The effective settings.
    """
    settings = load_settings(path)
    settings = settings_from_mapping(_from_environment(dict(environ or os.environ)), settings)
    supplied = {key: value for key, value in (overrides or {}).items() if value is not None}
    return settings_from_mapping(supplied, settings)


def with_destination(settings: Settings, destination: Path) -> Settings:
    """Return a copy of ``settings`` pointing at a different directory.

    Args:
        settings: The settings to copy.
        destination: The new destination directory.

    Returns:
        A new settings object; the original is unchanged.
    """
    return replace(settings, destination=destination)
