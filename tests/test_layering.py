"""Guard the architectural rule that the headless layers stay toolkit-free.

Ruff enforces this statically via a banned-import rule; this test enforces it
at run time, which also catches an indirect import through a helper module.

The check runs in a subprocess: importing under a patched ``__import__`` in
this process would rebind module-level classes and break identity comparisons
in the rest of the suite.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

HEADLESS_PACKAGES = ("fetchlark.core", "fetchlark.config", "fetchlark.storage")

_PROBE = """
import builtins, importlib, pkgutil, sys

package_name = sys.argv[1]
real_import = builtins.__import__


def guarded(name, *args, **kwargs):
    if name.split(".")[0] == "PySide6":
        raise SystemExit(f"{package_name} imported PySide6 via {name}")
    return real_import(name, *args, **kwargs)


package = importlib.import_module(package_name)
names = [package_name] + [
    info.name for info in pkgutil.walk_packages(package.__path__, prefix=package_name + ".")
]
for name in names:
    sys.modules.pop(name, None)

builtins.__import__ = guarded
for name in names:
    importlib.import_module(name)
"""


@pytest.mark.parametrize("package_name", HEADLESS_PACKAGES)
def test_headless_layer_does_not_import_qt(package_name: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", _PROBE, package_name],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
