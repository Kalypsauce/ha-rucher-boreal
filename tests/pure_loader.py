"""Load the HA-independent modules of the integration without executing its `__init__.py` (no Home Assistant needed)."""

from __future__ import annotations

import importlib
from pathlib import Path
import sys
import types

PKG_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "rucher_boreal"
_STUB = "rb_pure"


def load(name: str) -> types.ModuleType:
    """Import `custom_components/rucher_boreal/<name>.py` as `rb_pure.<name>` (relative imports keep working)."""
    if _STUB not in sys.modules:
        stub = types.ModuleType(_STUB)
        stub.__path__ = [str(PKG_DIR)]
        sys.modules[_STUB] = stub
    return importlib.import_module(f"{_STUB}.{name}")
