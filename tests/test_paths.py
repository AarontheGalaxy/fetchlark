"""Property-based tests for output path safety.

The sanitiser and the containment check are the two things standing between an
untrusted title and the file system, so they are tested against generated
input rather than a handful of examples.
"""

from __future__ import annotations

import tempfile
import unicodedata
from pathlib import Path

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from fetchlark.core.constants import (
    FALLBACK_COMPONENT,
    MAX_COMPONENT_BYTES,
    RESERVED_DEVICE_NAMES,
    RESERVED_NAME_SUFFIX,
)
from fetchlark.core.errors import UnsafeOutputPath
from fetchlark.core.paths import (
    ensure_within,
    is_representable,
    is_within,
    sanitize_component,
)

# Deliberately nasty ingredients: separators, traversal, device names, trailing
# characters, combining marks and astral-plane characters.
HOSTILE_PIECES = st.sampled_from(
    [
        "..",
        ".",
        "/",
        "\\",
        "../",
        "..\\",
        "CON",
        "NUL.mp4",
        "com1",
        "LPT9.txt",
        "trailing...",
        "trailing   ",
        "é",  # combining acute
        "é",
        "🎬",
        "日本語",
        "​",  # zero width space
        "a" * 300,
        "",
    ]
)

components = st.one_of(
    st.text(max_size=400),
    st.lists(HOSTILE_PIECES, max_size=6).map("".join),
)

SAFE_SETTINGS = settings(max_examples=200, suppress_health_check=[HealthCheck.too_slow])


# --- The sanitiser ----------------------------------------------------------


@given(components)
@SAFE_SETTINGS
def test_sanitised_components_are_never_empty(component: str) -> None:
    assert sanitize_component(component)


@given(components)
@SAFE_SETTINGS
def test_sanitised_components_have_no_trailing_dots_or_spaces(component: str) -> None:
    result = sanitize_component(component)
    assert result == result.rstrip(" .") or result == FALLBACK_COMPONENT


@given(components)
@SAFE_SETTINGS
def test_sanitised_components_are_never_reserved_device_names(component: str) -> None:
    stem = sanitize_component(component).split(".", 1)[0]
    assert stem.upper() not in RESERVED_DEVICE_NAMES


@given(components)
@SAFE_SETTINGS
def test_sanitised_components_fit_the_byte_budget(component: str) -> None:
    assert len(sanitize_component(component).encode("utf-8")) <= MAX_COMPONENT_BYTES


@given(components)
@SAFE_SETTINGS
def test_truncation_never_splits_a_character(component: str) -> None:
    result = sanitize_component(component)
    # A split multi-byte sequence would not survive a round trip.
    assert result.encode("utf-8").decode("utf-8") == result


@given(components)
@SAFE_SETTINGS
def test_sanitising_is_idempotent(component: str) -> None:
    once = sanitize_component(component)
    assert sanitize_component(once) == once


@given(st.text(min_size=1, max_size=60))
@SAFE_SETTINGS
def test_both_normalisation_forms_stay_safe(text: str) -> None:
    for form in ("NFC", "NFD", "NFKC", "NFKD"):
        result = sanitize_component(unicodedata.normalize(form, text))
        assert result
        assert len(result.encode("utf-8")) <= MAX_COMPONENT_BYTES
        assert result.split(".", 1)[0].upper() not in RESERVED_DEVICE_NAMES


@pytest.mark.parametrize(
    ("component", "expected"),
    [
        ("CON", f"CON{RESERVED_NAME_SUFFIX}"),
        ("nul.mp4", f"nul{RESERVED_NAME_SUFFIX}.mp4"),
        ("COM9.tar.gz", f"COM9{RESERVED_NAME_SUFFIX}.tar.gz"),
        ("LPT1", f"LPT1{RESERVED_NAME_SUFFIX}"),
        ("trailing...", "trailing"),
        ("trailing   ", "trailing"),
        ("ordinary title.mp4", "ordinary title.mp4"),
        ("...", FALLBACK_COMPONENT),
        ("", FALLBACK_COMPONENT),
    ],
)
def test_known_component_cases(component: str, expected: str) -> None:
    assert sanitize_component(component) == expected


@pytest.mark.parametrize(
    ("boundary", "suffix"),
    [(MAX_COMPONENT_BYTES - 1, ""), (MAX_COMPONENT_BYTES, ""), (MAX_COMPONENT_BYTES + 1, "")],
)
def test_truncation_boundaries(boundary: int, suffix: str) -> None:
    result = sanitize_component("a" * boundary + suffix)
    assert len(result.encode("utf-8")) == min(boundary, MAX_COMPONENT_BYTES)


def test_truncation_keeps_the_extension() -> None:
    result = sanitize_component("x" * 400 + ".mp4")
    assert result.endswith(".mp4")
    assert len(result.encode("utf-8")) <= MAX_COMPONENT_BYTES


def test_multi_byte_truncation_lands_on_a_character_boundary() -> None:
    result = sanitize_component("é" * 300)
    assert result.encode("utf-8").decode("utf-8") == result
    assert len(result.encode("utf-8")) <= MAX_COMPONENT_BYTES


# --- Containment ------------------------------------------------------------


PROPERTY_DESTINATION = Path(tempfile.mkdtemp(prefix="fetchlark-property-"))


@given(st.lists(components, min_size=1, max_size=4))
@SAFE_SETTINGS
def test_a_sanitised_path_always_stays_inside_the_destination(parts: list[str]) -> None:
    destination = PROPERTY_DESTINATION
    candidate = destination
    for part in parts:
        candidate = candidate / sanitize_component(part)
    assume(candidate != destination)
    assert is_within(destination, candidate)


@pytest.mark.parametrize(
    "relative",
    ["../escaped.mp4", "../../escaped.mp4", "sub/../../escaped.mp4", "/etc/passwd"],
)
def test_traversal_is_refused(tmp_path: Path, relative: str) -> None:
    destination = tmp_path / "dest"
    destination.mkdir()
    with pytest.raises(UnsafeOutputPath):
        ensure_within(
            destination, Path(relative) if relative.startswith("/") else destination / relative
        )


def test_a_path_inside_the_destination_is_accepted(tmp_path: Path) -> None:
    destination = tmp_path / "dest"
    destination.mkdir()
    accepted = ensure_within(destination, destination / "publisher" / "item.mp4")
    assert accepted.is_relative_to(destination.resolve())


def test_control_characters_are_removed() -> None:
    assert sanitize_component("a\x00b\x1fc") == "abc"
    assert sanitize_component("\x00") == FALLBACK_COMPONENT


def test_separators_never_survive_a_single_component() -> None:
    assert sanitize_component("a/b") == "ab"
    assert sanitize_component("a\\b") == "ab"
    # The leading dots are harmless once the separators are gone: the result is
    # one component, so it cannot traverse.
    assert sanitize_component("../../etc/passwd") == "....etcpasswd"
    assert sanitize_component("/") == FALLBACK_COMPONENT


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("with\x00null.mp4", "a NUL byte"),
        ("with\x1fcontrol.mp4", "a control character"),
        ("with\ud800surrogate.mp4", "an unpaired high surrogate"),
        ("with\udcffsurrogate.mp4", "a surrogate-escaped byte"),
    ],
)
def test_a_path_the_filesystem_cannot_represent_counts_as_outside(
    tmp_path: Path, name: str, why: str
) -> None:
    # The property, not the mechanism: POSIX reports this by raising out of
    # Path.resolve, while Windows swallows it and returns the string unchanged
    # (CPython gh-106242), so the name would compare as "inside". Neither
    # platform may accept it.
    candidate = tmp_path / name

    assert not is_representable(candidate), f"{why} is not storable in a file name"
    assert not is_within(tmp_path, candidate)
    with pytest.raises(UnsafeOutputPath):
        ensure_within(tmp_path, candidate)


def test_an_unrepresentable_destination_is_refused_too(tmp_path: Path) -> None:
    destination = tmp_path / "dest\x00"
    assert not is_within(destination, destination / "item.mp4")


def test_an_ordinary_path_is_representable(tmp_path: Path) -> None:
    assert is_representable(tmp_path / "Openly Licensed Sample [ID].mp4")
    assert is_representable(tmp_path / "日本語" / "🎬.mp4")


def test_a_symlinked_destination_is_not_a_false_positive(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)

    # The candidate is written through the symlink; the destination is the link.
    assert is_within(link, link / "item.mp4")
    # And the other way round: destination given as the real path.
    assert is_within(real, link / "item.mp4")


def test_a_symlink_inside_the_destination_is_not_a_false_negative(tmp_path: Path) -> None:
    destination = tmp_path / "dest"
    destination.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    escape = destination / "escape"
    escape.symlink_to(outside, target_is_directory=True)

    with pytest.raises(UnsafeOutputPath):
        ensure_within(destination, escape / "item.mp4")
