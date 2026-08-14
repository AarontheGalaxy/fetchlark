"""Guard the architectural rule that the headless layers stay toolkit-free.

Ruff enforces this statically via a banned-import rule; this test enforces it
at run time, which also catches indirect imports through a helper module.
"""

from __future__ import annotations

import builtins
import importlib
import pkgutil
from collections.abc import Iterator, Mapping, Sequence
from types import ModuleType

import pytest

HEADLESS_PACKAGES = ("fetchlark.core", "fetchlark.config", "fetchlark.storage")


def _module_names(package_name: str) -> Iterator[str]:
    package = importlib.import_module(package_name)
    yield package_name
    for info in pkgutil.walk_packages(package.__path__, prefix=f"{package_name}."):
        yield info.name


@pytest.mark.parametrize("package_name", HEADLESS_PACKAGES)
def test_headless_layer_does_not_import_qt(package_name: str) -> None:
    real_import = builtins.__import__

    def guarded_import(
        name: str,
        globals: Mapping[str, object] | None = None,
        locals: Mapping[str, object] | None = None,
        fromlist: Sequence[str] | None = (),
        level: int = 0,
    ) -> ModuleType:
        if name.split(".")[0] == "PySide6":
            raise AssertionError(f"{package_name} must not import PySide6")
        return real_import(name, globals, locals, fromlist, level)

    modules = list(_module_names(package_name))
    builtins.__import__ = guarded_import
    try:
        for module_name in modules:
            importlib.reload(importlib.import_module(module_name))
    finally:
        builtins.__import__ = real_import
