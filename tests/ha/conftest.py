"""Fixtures for the Home Assistant integration tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
import sample_data as sd

from custom_components.rucher_boreal import models


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load custom_components/rucher_boreal."""


@pytest.fixture
def mock_client() -> Generator[dict[str, object]]:
    """Patch the network methods of the client with the sample payloads."""
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    api = "custom_components.rucher_boreal.api.RucherBorealClient"
    mission_rows = models.parse_missions_page(sd.missions_page(now)).missions
    with (
        patch(f"{api}.async_initialize") as init,
        patch(f"{api}.async_list_tools", return_value=["list_apiaries"]) as tools,
        patch(f"{api}.async_list_apiaries", return_value=models.parse_apiaries(sd.APIARIES)) as apiaries,
        patch(f"{api}.async_list_devices", return_value=models.parse_devices(sd.devices(now))) as devices,
        patch(f"{api}.async_list_missions", return_value=mission_rows) as missions,
    ):
        yield {"init": init, "tools": tools, "apiaries": apiaries, "devices": devices, "missions": missions}
