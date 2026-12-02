"""The pellet store level: a datapoint the heater's lookups do not list, read with the slow ones."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.windhager.client import SLOW_VALUES_POLLS, WindhagerHttpClient
from tests.test_entity_names import MODULES

STORE_OID = "/1/60/0/43/78/0"


async def set_up(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock, value: str
) -> tuple[WindhagerHttpClient, State]:
    """The heater and the store level sensor's state once the entry is set up with the heater reporting `value`."""
    heater = WindhagerHttpClient("192.0.2.1", "secret")
    heater.fetch = AsyncMock(
        side_effect=lambda url: MODULES if url == "/1" else {"value": value if url == STORE_OID else "1"}
    )
    client.fetch_all.return_value = await heater.fetch_all()
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return heater, hass.states.get("sensor.biowin_pellet_store_level")


# 2026-11-29: 83 %, the level the heater's mobile app showed as "Befüllgrad Lagerraum"
async def test_the_pellet_store_level_is_a_percentage_with_statistics(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> None:
    _, state = await set_up(hass, entry, client, "83")

    assert state.state == "83.0"
    assert state.name == "BioWIN Pellet store level"
    assert state.attributes["unit_of_measurement"] == "%"
    assert state.attributes["state_class"] == "measurement"
    assert er.async_get(hass).async_get("sensor.biowin_pellet_store_level").unique_id.endswith("-1-60-0-43-78-0")


async def test_a_pellet_store_level_that_is_not_a_number_is_unknown(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> None:
    _, state = await set_up(hass, entry, client, "-.-")

    assert state.state == "unknown"


async def test_the_pellet_store_level_is_read_every_ten_polls(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> None:
    heater, _ = await set_up(hass, entry, client, "83")

    for _ in range(SLOW_VALUES_POLLS):
        await heater.fetch_all()
    reads = [call.args[0] for call in heater.fetch.await_args_list].count(STORE_OID)

    # Once at the first poll, once more ten polls later
    assert reads == 2


@pytest.mark.parametrize(
    ("language", "name"),
    [("en", "Pellet store level"), ("fr", "Niveau du silo à pellets"), ("de", "Befüllgrad Lagerraum")],
)
async def test_the_pellet_store_level_is_translated(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock, language: str, name: str
) -> None:
    await set_up(hass, entry, client, "83")

    translations = await async_get_translations(hass, language, "entity", ["windhager"])

    assert translations["component.windhager.entity.sensor.pellet_store_level.name"] == name
