"""Shared pytest setup.

Pure tests (tests/*.py) run with plain pytest. Tests under tests/ha/ need pytest-homeassistant-custom-component, which
imports Home Assistant (POSIX only: it needs `fcntl`); they are skipped at collection when it cannot be imported.
"""

from __future__ import annotations

import importlib.util


def _ha_plugin_usable() -> bool:
    if importlib.util.find_spec("pytest_homeassistant_custom_component") is None:
        return False
    try:
        import homeassistant.runner  # noqa: F401
    except Exception:
        return False
    return True


collect_ignore_glob = [] if _ha_plugin_usable() else ["ha/*"]
