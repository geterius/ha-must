"""Register map of MUST PH1800/PV1800 inverters (protocol v1.04.15), 24 V models.

Pure Python, no Home Assistant imports: decoded and tested on its own.

Only documented registers are read, in small blocks. Never read the ranges
10009-10100 and 20016-20100 as a whole: doing so is known to shut the
inverter down.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Kind(StrEnum):
    """How a field is decoded from its registers."""

    U16 = "u16"
    S16 = "s16"
    ENERGY = "energy"  # two registers: high * 1000 kWh + low * 0.1 kWh
    SERIAL = "serial"  # two registers: high << 16 | low
    VERSION = "version"  # 10203 -> "1.2.3"
    MODEL = "model"  # two ASCII chars + number, e.g. "PH" + 1800
    ENUM = "enum"  # u16 mapped through options
    BIT = "bit"  # one bit of a u16
    ERRORS = "errors"  # bit field(s) mapped through a list of messages


@dataclass(frozen=True)
class Block:
    """A run of registers read in one request."""

    key: str
    start: int
    count: int

    @property
    def end(self) -> int:
        return self.start + self.count - 1


# How often each block is read, in coordinator ticks (one tick = scan interval).
INFO = Block("info", 20000, 6)  # model, serial, versions; read at start-up
LIVE = Block("live", 25201, 79)  # 25201-25279: power, voltages, relays, energy
CHARGER = Block("charger", 15201, 16)  # 15201-15216: charge state, charger errors
CHARGER_SETTINGS = Block("charger_settings", 10101, 11)  # 10101-10111
INVERTER_SETTINGS = Block("inverter_settings", 20101, 43)  # 20101-20143

BLOCKS = (INFO, LIVE, CHARGER, CHARGER_SETTINGS, INVERTER_SETTINGS)

# Forbidden ranges: a block must never cover them whole.
FORBIDDEN = ((10009, 10100), (20017, 20100))


@dataclass(frozen=True)
class Field:
    """One decoded value."""

    key: str
    block: Block
    address: int
    kind: Kind = Kind.U16
    scale: float = 1
    options: tuple[str | None, ...] = ()  # ENUM: index = raw value
    bit: int = 0  # BIT
    invert: bool = False  # BIT: register bit 1 means "off"
    messages: tuple[tuple[str, ...], ...] = field(default_factory=tuple)  # ERRORS

    @property
    def length(self) -> int:
        if self.kind in (Kind.ENERGY, Kind.SERIAL, Kind.MODEL):
            return 2
        if self.kind is Kind.ERRORS:
            return len(self.messages)
        return 1


# --- Error and warning texts (Russian), from the protocol's alarm tables ---

INVERTER_ERRORS_1 = (
    "Вентилятор заблокирован (инвертор выключен)",
    "Перегрев трансформатора",
    "Слишком высокое напряжение батареи",
    "Слишком низкое напряжение батареи",
    "Короткое замыкание на выходе",
    "Высокое выходное напряжение",
    "Перегрузка дольше допустимого",
    "Слишком высокое напряжение шины",
    "Не удался плавный пуск шины",
    "Отказ главного реле",
    "Ошибка датчика выходного напряжения",
    "Ошибка датчика напряжения сети",
    "Ошибка датчика выходного тока",
    "Ошибка датчика тока сети",
    "Ошибка датчика тока нагрузки",
    "Перегрузка по току сети",
)
INVERTER_ERRORS_2 = (
    "Перегрев радиатора инвертора",
    "Неверный класс напряжения батареи (зарядное)",
    "Ошибка датчика тока зарядного",
    "Ток зарядного не управляется",
    "Низкое напряжение сети",
    "Высокое напряжение сети",
    "Частота сети ниже нормы",
    "Частота сети выше нормы",
    "Защита инвертора по току",
    "Слишком низкое напряжение шины",
    "Не удался плавный пуск инвертора",
    "Постоянная составляющая на выходе",
    "Обрыв цепи батареи",
    "Ошибка датчика управляющего тока",
    "Слишком низкое выходное напряжение",
    "",
)
INVERTER_ERRORS_3 = ("",) * 16  # not described in the protocol
INVERTER_WARNINGS_1 = (
    "Вентилятор заблокирован",
    "Вентилятор 2 заблокирован",
    "Батарея перезаряжена",
    "Низкий заряд батареи",
    "Перегрузка",
    "Снижение выходной мощности",
    "Зарядное остановлено: низкий заряд батареи",
    "Зарядное остановлено: высокое напряжение PV",
    "Зарядное остановлено: перегрузка",
    "Перегрев зарядного",
    "Нет связи с зарядным",
) + ("",) * 5
INVERTER_WARNINGS_2 = ("",) * 16
CHARGER_ERRORS = (
    "Аппаратная защита",
    "Перегрузка по току",
    "Ошибка датчика тока",
    "Перегрев",
    "Слишком высокое напряжение PV",
    "Слишком низкое напряжение PV",
    "Слишком высокое напряжение батареи",
    "Слишком низкое напряжение батареи",
    "Ток не управляется",
    "Ошибка параметров",
) + ("",) * 6
CHARGER_WARNINGS = ("Ошибка вентилятора",) + ("",) * 15

NO_ERRORS = "Нет"

# --- Enum options: index = raw value, None = not used ---

WORK_STATE = ("poweron", "selftest", "offgrid", "grid_tie", "bypass", "stop", "grid_charging")
CHARGING_STATE = ("stop", "absorb", "float", "equalization")
BATTERY_TYPE = (None, "user_defined", "lithium", "sealed_lead", "agm", "gel", "flooded")
ENERGY_USE_MODE = (None, "sbu", "sub", "uti", "sol")
GRID_PROTECT_STANDARD = ("vde4105", "ups", "apl", "gen")
CHARGER_SOURCE_PRIORITY = ("solar_first", None, "solar_and_utility", "only_solar")


def _f(key, block, address, kind=Kind.U16, scale=1, **kw) -> Field:
    return Field(key, block, address, kind, scale, **kw)


S16, U16, EN, ENUM, BIT = Kind.S16, Kind.U16, Kind.ENERGY, Kind.ENUM, Kind.BIT

FIELDS: tuple[Field, ...] = (
    # Passport
    _f("model", INFO, 20000, Kind.MODEL),
    _f("serial", INFO, 20002, Kind.SERIAL),
    _f("hw_version", INFO, 20004, Kind.VERSION),
    _f("sw_version", INFO, 20005, Kind.VERSION),
    # Charger settings
    _f("charger", CHARGER_SETTINGS, 10101, BIT, bit=0),
    _f("float_voltage", CHARGER_SETTINGS, 10103, S16, 0.1),
    _f("absorption_voltage", CHARGER_SETTINGS, 10104, S16, 0.1),
    _f("battery_low_voltage", CHARGER_SETTINGS, 10105, S16, 0.1),
    _f("battery_high_voltage", CHARGER_SETTINGS, 10107, S16, 0.1),
    _f("max_charger_current", CHARGER_SETTINGS, 10108, S16, 0.1),
    _f("battery_type", CHARGER_SETTINGS, 10110, ENUM, options=BATTERY_TYPE),
    _f("battery_capacity_ah", CHARGER_SETTINGS, 10111, U16),
    # Charger state
    _f("charging_state", CHARGER, 15203, ENUM, options=CHARGING_STATE),
    _f("battery_voltage", CHARGER, 15206, S16, 0.1),
    _f("relay_battery", CHARGER, 15211, BIT, bit=0),
    _f("error_message_charger", CHARGER, 15213, Kind.ERRORS, messages=(CHARGER_ERRORS,)),
    _f("warning_message_charger", CHARGER, 15214, Kind.ERRORS, messages=(CHARGER_WARNINGS,)),
    _f("battery_voltage_grade", CHARGER, 15215, U16),
    _f("rated_current", CHARGER, 15216, U16, 0.1),
    # Inverter settings
    _f("offgrid_work", INVERTER_SETTINGS, 20101, BIT, bit=0),
    _f("output_voltage", INVERTER_SETTINGS, 20102, U16, 0.1),
    _f("output_frequency", INVERTER_SETTINGS, 20103, U16, 0.01),
    _f("power_saving_mode", INVERTER_SETTINGS, 20104, BIT, bit=0),
    _f("energy_use_mode", INVERTER_SETTINGS, 20109, ENUM, options=ENERGY_USE_MODE),
    _f("grid_protect_standard", INVERTER_SETTINGS, 20111, ENUM, options=GRID_PROTECT_STANDARD),
    _f("max_discharger_current", INVERTER_SETTINGS, 20113, U16, 0.1),
    _f("battery_stop_discharging_voltage", INVERTER_SETTINGS, 20118, U16, 0.1),
    _f("battery_stop_charging_voltage", INVERTER_SETTINGS, 20119, U16, 0.1),
    _f("grid_max_charger_current", INVERTER_SETTINGS, 20125, U16, 0.1),
    _f("battery_low_voltage_inverter", INVERTER_SETTINGS, 20127, U16, 0.1),
    _f("battery_high_voltage_inverter", INVERTER_SETTINGS, 20128, U16, 0.1),
    _f("max_combine_charger_current", INVERTER_SETTINGS, 20132, U16, 0.1),
    # 20142 "System setting": bits 0-3 and 5, 7 are "...Forbid" (1 = off)
    _f("overload_restart", INVERTER_SETTINGS, 20142, BIT, bit=0, invert=True),
    _f("over_temperature_restart", INVERTER_SETTINGS, 20142, BIT, bit=1, invert=True),
    _f("overload_bypass", INVERTER_SETTINGS, 20142, BIT, bit=2, invert=True),
    _f("auto_turn_page", INVERTER_SETTINGS, 20142, BIT, bit=3, invert=True),
    _f("grid_buzz", INVERTER_SETTINGS, 20142, BIT, bit=4),
    _f("buzz", INVERTER_SETTINGS, 20142, BIT, bit=5, invert=True),
    _f("lcd_light", INVERTER_SETTINGS, 20142, BIT, bit=6),
    _f("record_fault", INVERTER_SETTINGS, 20142, BIT, bit=7, invert=True),
    _f("charger_source_priority", INVERTER_SETTINGS, 20143, ENUM, options=CHARGER_SOURCE_PRIORITY),
    # Live data
    _f("work_state", LIVE, 25201, ENUM, options=WORK_STATE),
    _f("ac_voltage_grade", LIVE, 25202, U16),
    _f("rated_power", LIVE, 25203, U16),
    _f("battery_voltage_inverter", LIVE, 25205, S16, 0.1),
    _f("inverter_voltage", LIVE, 25206, S16, 0.1),
    _f("grid_voltage", LIVE, 25207, S16, 0.1),
    _f("bus_voltage", LIVE, 25208, S16, 0.1),
    _f("control_current", LIVE, 25209, S16, 0.1),
    _f("inverter_current", LIVE, 25210, S16, 0.1),
    _f("grid_current", LIVE, 25211, S16, 0.1),
    _f("load_current", LIVE, 25212, S16, 0.1),
    _f("p_inverter", LIVE, 25213, S16),
    _f("p_grid", LIVE, 25214, S16),
    _f("p_load", LIVE, 25215, S16),
    _f("load_percent", LIVE, 25216, S16),
    _f("s_inverter", LIVE, 25217, S16),
    _f("s_grid", LIVE, 25218, S16),
    _f("s_load", LIVE, 25219, S16),
    _f("inverter_frequency", LIVE, 25225, S16, 0.01),
    _f("grid_frequency", LIVE, 25226, S16, 0.01),
    _f("ac_radiator_temperature", LIVE, 25233, S16),
    _f("transformer_temperature", LIVE, 25234, S16),
    _f("dc_radiator_temperature", LIVE, 25235, S16),
    _f("relay_inverter", LIVE, 25237, BIT, bit=0),
    _f("relay_grid", LIVE, 25238, BIT, bit=0),
    _f("relay_load", LIVE, 25239, BIT, bit=0),
    _f("relay_n_line", LIVE, 25240, BIT, bit=0),
    _f("relay_dc", LIVE, 25241, BIT, bit=0),
    _f("relay_earth", LIVE, 25242, BIT, bit=0),
    _f("accumulated_charger_energy", LIVE, 25245, EN),
    _f("accumulated_discharger_energy", LIVE, 25247, EN),
    _f("accumulated_buy_energy", LIVE, 25249, EN),
    _f("accumulated_sell_energy", LIVE, 25251, EN),
    _f("accumulated_load_energy", LIVE, 25253, EN),
    _f("accumulated_self_use_energy", LIVE, 25255, EN),
    _f("accumulated_grid_charger_energy", LIVE, 25259, EN),
    _f(
        "error_message_inverter",
        LIVE,
        25261,
        Kind.ERRORS,
        messages=(INVERTER_ERRORS_1, INVERTER_ERRORS_2, INVERTER_ERRORS_3),
    ),
    _f(
        "warning_message_inverter",
        LIVE,
        25265,
        Kind.ERRORS,
        messages=(INVERTER_WARNINGS_1, INVERTER_WARNINGS_2),
    ),
    _f("serial_live", LIVE, 25269, Kind.SERIAL),
    _f("battery_power", LIVE, 25273, S16),
    _f("battery_current", LIVE, 25274, S16),
    _f("rated_power_watts", LIVE, 25277, U16),
)

FIELDS_BY_KEY = {f.key: f for f in FIELDS}


def _s16(value: int) -> int:
    return value - 0x10000 if value & 0x8000 else value


def _scaled(value: int, scale: float) -> int | float:
    if scale == 1:
        return value
    return round(value * scale, {0.1: 1, 0.01: 2}.get(scale, 3))


def _errors(regs: list[int], messages: tuple[tuple[str, ...], ...]) -> str:
    found = []
    for reg_index, texts in enumerate(messages):
        value = regs[reg_index]
        for bit in range(16):
            if value & (1 << bit):
                text = texts[bit] if bit < len(texts) else ""
                found.append(text or f"Неизвестный код {reg_index + 1}.{bit}")
    return ", ".join(found) if found else NO_ERRORS


def decode_field(fld: Field, regs: list[int]):
    """Decode one field from the registers that start at its address."""
    raw = regs[0]
    match fld.kind:
        case Kind.U16:
            return _scaled(raw, fld.scale)
        case Kind.S16:
            return _scaled(_s16(raw), fld.scale)
        case Kind.ENERGY:
            return round(regs[0] * 1000 + regs[1] * 0.1, 1)
        case Kind.SERIAL:
            return regs[0] << 16 | regs[1]
        case Kind.VERSION:
            return f"{raw // 10000}.{(raw // 100) % 100}.{raw % 100}"
        case Kind.MODEL:
            text = "".join(chr(c) for c in (raw >> 8 & 0xFF, raw & 0xFF) if 32 <= c < 127)
            return f"{text}{regs[1]}"
        case Kind.ENUM:
            return fld.options[raw] if raw < len(fld.options) else None
        case Kind.BIT:
            value = bool(raw & (1 << fld.bit))
            return not value if fld.invert else value
        case Kind.ERRORS:
            return _errors(regs, fld.messages)
    raise ValueError(f"unknown kind {fld.kind}")


def decode_block(block: Block, regs: list[int]) -> dict:
    """Decode every field of a block from its registers."""
    if len(regs) != block.count:
        raise ValueError(f"block {block.key}: expected {block.count} registers, got {len(regs)}")
    out = {}
    for fld in FIELDS:
        if fld.block is not block:
            continue
        offset = fld.address - block.start
        out[fld.key] = decode_field(fld, regs[offset : offset + fld.length])
    return out


@dataclass(frozen=True)
class Writable:
    """A setting that may be written, with its safe range in real units."""

    key: str
    minimum: float
    maximum: float


# The only settings the integration may write. Add them one by one.
WRITABLE: dict[str, Writable] = {
    # 24 V LiFePO4, 8 cells: 3.31-3.56 V per cell
    "float_voltage": Writable("float_voltage", 26.5, 28.5),
}
FIELD_BY_KEY: dict[str, Field] = {fld.key: fld for fld in FIELDS}


def encode_setting(key: str, value: float) -> tuple[Field, int]:
    """Return the field and its raw register value. Raises ValueError if not allowed."""
    limits = WRITABLE.get(key)
    if limits is None:
        raise ValueError(f"{key} is read-only")
    if not limits.minimum <= value <= limits.maximum:
        raise ValueError(f"{key}: {value} is outside {limits.minimum}-{limits.maximum}")
    fld = FIELD_BY_KEY[key]
    return fld, round(value / fld.scale) & 0xFFFF


def encode_bit(current: int, bit: int, on: bool, invert: bool = False) -> int:
    """Return a register value with one bit changed (used by writes later)."""
    set_bit = on != invert
    return current | (1 << bit) if set_bit else current & ~(1 << bit)
