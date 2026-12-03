"""The charging pump of a buffer a log boiler charges, on a device of its own."""

from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.windhager.client import WindhagerHttpClient

HEATER_ID = "0a0000000060"
# A WFBPK module whose heat distribution function is unlocked, and another whose is locked,
# beside a BioWIN 2 and a LogWIN, as /1 listed them on 2026-11-29 (fake Neuron IDs)
MODULES = [
    {
        "nodeId": 15,
        "name": "WFBPK",
        "neuronId": "0a0000000015",
        "functions": [
            {"fctId": 0, "fctType": 15, "lock": True, "name": "WVF"},
            {"fctId": 1, "fctType": 16, "lock": False, "name": "PUFFER PELLETS B-PLM"},
        ],
    },
    {
        "nodeId": 17,
        "name": "WFBPK",
        "neuronId": "0a0000000017",
        "functions": [
            {"fctId": 0, "fctType": 15, "lock": False, "name": "PUFFER HOLZ WVF"},
            {"fctId": 1, "fctType": 16, "lock": True, "name": "B-PLM"},
        ],
    },
    {
        "nodeId": 60,
        "name": "BioWIN 2",
        "neuronId": HEATER_ID,
        "functions": [{"fctId": 0, "fctType": 9, "lock": False, "name": "BioWIN"}],
    },
]
# The pump at 25 % of its speed while the log boiler heated, on 2026-11-29
READINGS = {"/1/17/0/22/50/0": "25"}
PUMP = "sensor.puffer_holz_wvf_buffer_charging_pump"


async def set_up(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock, readings: dict[str, str] = READINGS
) -> WindhagerHttpClient:
    heater = WindhagerHttpClient("192.0.2.1", "secret")
    heater.fetch = AsyncMock(side_effect=lambda url: MODULES if url == "/1" else {"value": readings.get(url, "0")})
    client.fetch_all.return_value = await heater.fetch_all()
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return heater


async def test_the_buffer_charging_pump_shows_its_speed(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> None:
    await set_up(hass, entry, client)

    pump = hass.states.get(PUMP)

    assert pump.state == "25.0"
    assert pump.attributes["unit_of_measurement"] == "%"
    assert pump.attributes["state_class"] == "measurement"
    assert er.async_get(hass).async_get(PUMP).unique_id == f"{HEATER_ID}-1-17-0-22-50-0"


async def test_a_pump_speed_that_is_not_a_number_is_unknown(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> None:
    await set_up(hass, entry, client, {"/1/17/0/22/50/0": "-.-"})

    assert hass.states.get(PUMP).state == "unknown"


async def test_the_heat_distribution_is_a_device_of_its_own(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> None:
    await set_up(hass, entry, client)
    entities = er.async_get(hass)

    device = dr.async_get(hass).async_get(entities.async_get(PUMP).device_id)
    heater = dr.async_get(hass).async_get(entities.async_get("sensor.biowin_heater_temperature").device_id)

    assert (device.name, device.model) == ("PUFFER HOLZ WVF", "WFBPK")
    assert device.id != heater.id


async def test_a_locked_heat_distribution_is_not_read(
    hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock
) -> None:
    heater = await set_up(hass, entry, client)

    requested = {call.args[0] for call in heater.fetch.await_args_list}

    assert "/1/17/0/22/50/0" in requested
    assert not any(url.startswith("/1/15/0/") for url in requested)
