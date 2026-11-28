"""Diagnostics must carry no secret, no id and no user text (need pytest-homeassistant-custom-component)."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
import sample_data as sd

from custom_components.rucher_boreal.const import CONF_API_KEY, CONF_APIARY_IDS, DOMAIN
from custom_components.rucher_boreal.diagnostics import async_get_config_entry_diagnostics

SAMPLE_IDS = (
    sd.APIARY_ID,
    sd.GATEWAY_ID,
    sd.NODE_A,
    sd.NODE_B,
    sd.NODE_OUT,
    sd.NODE_UNUSED,
    sd.TP_NODE,
    sd.HIVE_1,
    sd.HIVE_2,
    sd.MISSION_1,
)
SAMPLE_TEXTS = ("Rucher du lac", "Passerelle", "Sonde", "Ruche 1", "Ruche 2", "Visite de printemps", "Tiers", "Acme")


async def test_diagnostics_contain_no_secret_id_or_name(hass: HomeAssistant, mock_client) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="account-fingerprint-0123456789abcdef",
        # `base_url` is a legacy value an old entry may still carry: it must not leak either.
        data={CONF_API_KEY: sd.API_KEY, CONF_APIARY_IDS: [sd.APIARY_ID], "base_url": "https://legacy.example.org"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    dump = json.dumps(diagnostics, default=str)

    assert sd.API_KEY not in dump
    assert "rb_live_" not in dump
    assert "Bearer" not in dump
    assert entry.entry_id not in dump
    assert "account-fingerprint" not in dump
    assert "legacy.example.org" not in dump
    for value in SAMPLE_IDS:
        assert value not in dump
    for text in SAMPLE_TEXTS:
        assert text not in dump
    assert diagnostics["endpoint"] == "https://rucherboreal.com/api/mcp"
    assert diagnostics["apiaries"][0]["index"] == 0
