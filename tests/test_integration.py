"""Set-up, entities and read-only behaviour, with a fake inverter."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pymodbus.exceptions import ModbusIOException
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.must import registers as r
from custom_components.must.client import MustLinkError
from custom_components.must.const import DOMAIN

FLOAT = "number.must_float_voltage"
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
        self.regs = dict(FAKE)
        self.writes = []
        self.ignore_writes = False  # inverter confirms but keeps the old value
        self.lose_answer = False  # inverter takes the value, the answer is lost
        self.down_after_write = False

    async def read_block(self, block):
        if self.down:
            raise MustLinkError("timeout")
        return [self.regs.get(block.start + i, 0) for i in range(block.count)]

    async def write_register(self, address, value, *, device_id):
        self.writes.append((address, value, device_id))
        if not self.ignore_writes:
            self.regs[address] = value
        if self.down_after_write:
            self.down = True
        if self.lose_answer:
            raise ModbusIOException("no response")
        return SimpleNamespace(isError=lambda: False)


@pytest.fixture
def inverter():
    fake = FakeInverter()
    with (
        patch("custom_components.must.client.MustClient.read_block", side_effect=fake.read_block),
        patch("custom_components.must.client.MustClient.close"),
        patch("custom_components.must.client.MustClient.connect", return_value=True),
        patch("pymodbus.client.AsyncModbusSerialClient.write_register", side_effect=fake.write_register),
        patch("custom_components.must.coordinator.VERIFY_DELAY", 0),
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
            "number", "set_value", {"entity_id": "number.must_absorption_voltage", "value": 28.0}, blocking=True
        )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.must_energy_use_mode", "option": "sbu"}, blocking=True
        )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.must_buzz"}, blocking=True)
    assert inverter.writes == []


async def _set_float(hass: HomeAssistant, value: float) -> None:
    await hass.services.async_call("number", "set_value", {"entity_id": FLOAT, "value": value}, blocking=True)


@pytest.mark.parametrize(("value", "raw"), [(26.5, 265), (27.4, 274), (27.6, 276), (28.5, 285)])
async def test_float_written_and_verified(hass: HomeAssistant, inverter, value, raw):
    await _setup(hass)
    await _set_float(hass, value)
    assert inverter.writes == [(10103, raw, 4)]
    assert hass.states.get(FLOAT).state == str(value)


async def test_float_every_step_is_exact(hass: HomeAssistant, inverter):
    await _setup(hass)
    for raw in range(265, 286):
        await _set_float(hass, raw / 10)
        assert hass.states.get(FLOAT).state == str(raw / 10)
        assert inverter.regs[10103] == raw


@pytest.mark.parametrize("value", [24.0, 26.4, 28.6, 29.2, 275])
async def test_float_out_of_range(hass: HomeAssistant, inverter, value):
    entry = await _setup(hass)
    with pytest.raises(ServiceValidationError):
        await _set_float(hass, value)
    # and past the entity: the lower layers refuse too
    with pytest.raises(ServiceValidationError):
        await entry.runtime_data.async_write_setting("float_voltage", value)
    with pytest.raises(ValueError):
        await entry.runtime_data.client.write_setting("float_voltage", value)
    assert inverter.writes == []


async def test_only_float_is_writable(hass: HomeAssistant, inverter):
    entry = await _setup(hass)
    assert set(r.WRITABLE) == {"float_voltage"}
    for fld in r.FIELDS:
        if fld.key != "float_voltage":
            with pytest.raises(ValueError):
                await entry.runtime_data.client.write_setting(fld.key, 27)
    assert inverter.writes == []


async def test_same_value_not_written(hass: HomeAssistant, inverter):
    await _setup(hass)
    await _set_float(hass, 27.2)
    assert inverter.writes == []


async def test_value_changed_on_display_is_noticed(hass: HomeAssistant, inverter):
    await _setup(hass)
    inverter.regs[10103] = 275  # changed on the display, HA still shows 27.2
    await _set_float(hass, 27.2)
    assert inverter.writes == [(10103, 272, 4)]


async def test_inverter_ignores_write(hass: HomeAssistant, inverter):
    await _setup(hass)
    inverter.ignore_writes = True
    with pytest.raises(HomeAssistantError, match="не принял"):
        await _set_float(hass, 27.5)
    assert hass.states.get(FLOAT).state == "27.2"


async def test_lost_answer_but_value_taken(hass: HomeAssistant, inverter):
    await _setup(hass)
    inverter.lose_answer = True
    await _set_float(hass, 27.5)
    assert hass.states.get(FLOAT).state == "27.5"


async def test_no_link_nothing_written(hass: HomeAssistant, inverter):
    await _setup(hass)
    inverter.down = True
    with pytest.raises(HomeAssistantError, match="не записывалось"):
        await _set_float(hass, 27.5)
    assert inverter.writes == []


async def test_link_lost_after_write(hass: HomeAssistant, inverter):
    await _setup(hass)
    inverter.down_after_write = True
    with pytest.raises(HomeAssistantError, match="проверить"):
        await _set_float(hass, 27.5)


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
