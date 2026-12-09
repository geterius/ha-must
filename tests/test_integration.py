"""Set-up, entities and read-only behaviour, with a fake inverter."""

from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.must import registers as r
from custom_components.must.client import MustLinkError
from custom_components.must.const import DOMAIN

MODEL = (ord("P") << 8) | ord("H")
FAKE = {
    20000: MODEL,
    20001: 1800,
    20003: 12345,
    20005: 10203,
    25201: 3,
    25205: 272,
    25207: 2386,
    25238: 1,
    25273: -68 & 0xFFFF,
    15203: 2,
    15206: 272,
    15215: 24,
    10101: 1,
    10103: 272,
    10110: 1,
    10111: 280,
    20101: 1,
    20109: 3,
    20111: 2,
    20143: 2,
}


class FakeInverter:
    def __init__(self):
        self.down = False

    async def read_block(self, block):
        if self.down:
            raise MustLinkError("timeout")
        return [FAKE.get(block.start + i, 0) for i in range(block.count)]


@pytest.fixture
def inverter():
    fake = FakeInverter()
    with (
        patch("custom_components.must.client.MustClient.read_block", side_effect=fake.read_block),
        patch("custom_components.must.client.MustClient.close"),
    ):
        yield fake


async def _setup(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="12345",
        title="MUST",
        data={"port": "/dev/ttyUSB0", "baudrate": 19200, "device_id": 4},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities(hass: HomeAssistant, inverter):
    await _setup(hass)
    reg = er.async_get(hass)
    ids = {e.entity_id for e in reg.entities.values() if e.platform == DOMAIN}
    # 73 inverter entities + 4 link diagnostics
    assert len(ids) == 77, sorted(ids)
    assert hass.states.get("sensor.must_grid_voltage").state == "238.6"
    assert hass.states.get("sensor.must_battery_power").state == "-68"
    assert hass.states.get("sensor.must_work_state").state == "grid_tie"
    assert hass.states.get("sensor.must_charging_state").state == "float"
    assert hass.states.get("binary_sensor.must_relay_grid").state == "on"
    assert hass.states.get("number.must_float_voltage").state == "27.2"
    assert hass.states.get("select.must_energy_use_mode").state == "uti"
    assert hass.states.get("switch.must_offgrid_work").state == "on"
    assert hass.states.get("sensor.must_error_message_inverter").state == r.NO_ERRORS
    assert hass.states.get("binary_sensor.must_link").state == "on"


async def test_writes_refused(hass: HomeAssistant, inverter):
    await _setup(hass)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": "number.must_float_voltage", "value": 28.5}, blocking=True
        )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.must_buzz"}, blocking=True)


async def test_short_outage_keeps_values(hass: HomeAssistant, inverter):
    entry = await _setup(hass)
    inverter.down = True
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    # one missed poll: last values stay
    assert hass.states.get("sensor.must_grid_voltage").state == "238.6"


async def test_long_outage_unavailable(hass: HomeAssistant, inverter):
    entry = await _setup(hass)
    coordinator = entry.runtime_data
    inverter.down = True
    coordinator._block_ok["live"] -= 120  # last good read 2 minutes ago
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.must_grid_voltage").state == "unavailable"
    assert hass.states.get("binary_sensor.must_link").state == "off"


async def test_setup_retries_without_serial(hass: HomeAssistant, inverter):
    inverter.down = True
    entry = MockConfigEntry(domain=DOMAIN, unique_id="12345", data={"port": "/dev/ttyUSB0"})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state.name == "SETUP_RETRY"
