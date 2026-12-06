# -*- coding: utf-8 -*-
"""Root Pytest configuration enforcing CWD-independent basetemp resolution."""

from __future__ import annotations

from pathlib import Path


def pytest_configure(config) -> None:
    """Resolve default temporary test directory against config.rootpath regardless of CWD."""
    if getattr(config.option, "basetemp", None) is None:
        config.option.basetemp = str(Path(config.rootpath) / ".pytest_temp")
