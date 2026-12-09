"""Decoding of the MUST register map. Runs without Home Assistant."""

import importlib.util
import pathlib
import sys

import pytest

_PATH = pathlib.Path(__file__).parents[1] / "custom_components" / "must" / "registers.py"
_spec = importlib.util.spec_from_file_location("must_registers", _PATH)
r = importlib.util.module_from_spec(_spec)
sys.modules["must_registers"] = r
_spec.loader.exec_module(r)


def regs(block, values: dict[int, int]) -> list[int]:
    """A block of zeros with the given registers set."""
    out = [0] * block.count
    for address, value in values.items():
        out[address - block.start] = value & 0xFFFF
    return out


def test_blocks_avoid_forbidden_ranges():
    for block in r.BLOCKS:
        for lo, hi in r.FORBIDDEN:
            assert not (block.start <= hi and block.end >= lo), block.key


def test_fields_fit_their_blocks():
    for fld in r.FIELDS:
        assert fld.block.start <= fld.address
        assert fld.address + fld.length - 1 <= fld.block.end, fld.key


def test_keys_unique():
    keys = [f.key for f in r.FIELDS]
    assert len(keys) == len(set(keys))


def test_live_block():
    data = r.decode_block(
        r.LIVE,
        regs(
            r.LIVE,
            {
                25201: 3,  # grid_tie
                25205: 272,  # 27.2 V
                25207: 2386,  # 238.6 V
                25214: -99,
                25226: 5001,  # 50.01 Hz
                25233: 30,
                25238: 1,  # grid relay on
                25249: 1,  # 1000 kWh ...
                25250: 1968,  # ... + 196.8 kWh
                25261: 0b1000,  # battery voltage too low
                25262: 0b1_0000_0000_0000,  # battery open
                25263: 0b10,  # undocumented register 3, bit 1
                25269: 0x0001,
                25270: 0x86A0,  # serial 100000
                25273: -68,
                25274: -2,
            },
        ),
    )
    assert data["work_state"] == "grid_tie"
    assert data["battery_voltage_inverter"] == 27.2
    assert data["grid_voltage"] == 238.6
    assert data["p_grid"] == -99
    assert data["grid_frequency"] == 50.01
    assert data["ac_radiator_temperature"] == 30
    assert data["relay_grid"] is True
    assert data["relay_load"] is False
    assert data["accumulated_buy_energy"] == 1196.8
    assert data["serial_live"] == 100000
    assert data["battery_power"] == -68
    assert data["battery_current"] == -2
    assert data["error_message_inverter"] == (
        "Слишком низкое напряжение батареи, Обрыв цепи батареи, Неизвестный код 3.1"
    )
    assert data["warning_message_inverter"] == r.NO_ERRORS


def test_info_block():
    model = (ord("P") << 8) | ord("H")
    data = r.decode_block(r.INFO, regs(r.INFO, {20000: model, 20001: 1800, 20002: 0, 20003: 12345, 20005: 10203}))
    assert data["model"] == "PH1800"
    assert data["serial"] == 12345
    assert data["sw_version"] == "1.2.3"


def test_settings_blocks():
    chg = r.decode_block(
        r.CHARGER_SETTINGS,
        regs(r.CHARGER_SETTINGS, {10101: 1, 10103: 272, 10104: 285, 10110: 1, 10111: 280}),
    )
    assert chg["charger"] is True
    assert chg["float_voltage"] == 27.2
    assert chg["absorption_voltage"] == 28.5
    assert chg["battery_type"] == "user_defined"
    assert chg["battery_capacity_ah"] == 280

    inv = r.decode_block(
        r.INVERTER_SETTINGS,
        regs(
            r.INVERTER_SETTINGS,
            {
                20101: 1,
                20103: 5000,
                20109: 3,
                20111: 2,
                20118: 240,
                20142: 0b1000_0000,  # record fault FORBIDDEN, everything else allowed
                20143: 2,
            },
        ),
    )
    assert inv["offgrid_work"] is True
    assert inv["output_frequency"] == 50.0
    assert inv["energy_use_mode"] == "uti"
    assert inv["grid_protect_standard"] == "apl"
    assert inv["battery_stop_discharging_voltage"] == 24.0
    assert inv["record_fault"] is False
    assert inv["overload_restart"] is True
    assert inv["lcd_light"] is False
    assert inv["charger_source_priority"] == "solar_and_utility"


def test_unknown_enum_value_is_none():
    data = r.decode_block(r.INVERTER_SETTINGS, regs(r.INVERTER_SETTINGS, {20109: 9}))
    assert data["energy_use_mode"] is None


def test_wrong_length_rejected():
    with pytest.raises(ValueError):
        r.decode_block(r.LIVE, [0] * 10)


@pytest.mark.parametrize(
    ("current", "bit", "on", "invert", "expected"),
    [
        (0b0000, 2, True, False, 0b0100),
        (0b0100, 2, False, False, 0b0000),
        (0b0000, 7, True, True, 0b0000),  # "forbid" bit: on = cleared
        (0b0000, 7, False, True, 0b1000_0000),
    ],
)
def test_encode_bit(current, bit, on, invert, expected):
    assert r.encode_bit(current, bit, on, invert) == expected
