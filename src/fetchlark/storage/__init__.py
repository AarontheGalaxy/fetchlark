"""Persistent local state: the SQLite-backed download history.

This package is deliberately empty until the history feature lands. It exists
now so that the layering rule -- no GUI toolkit imports beneath this point --
is enforced against it from the start by ``tests/test_layering.py``. It is
excluded from the coverage scope in ``pyproject.toml`` until it has code worth
measuring.
"""
