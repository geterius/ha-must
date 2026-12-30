"""Numeric settings of the MUST inverter (24 V). Only those in WRITABLE can be changed."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfFrequency,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MustCoordinator
from .entity import MustEntity
from .registers import WRITABLE

V, A, HZ = UnitOfElectricPotential.VOLT, UnitOfElectricCurrent.AMPERE, UnitOfFrequency.HERTZ


def _n(key, unit, device_class, lo, hi, step) -> NumberEntityDescription:
    return NumberEntityDescription(
        key=key,
        native_unit_of_measurement=unit,
        device_class=device_class,
        native_min_value=lo,
        native_max_value=hi,
        native_step=step,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
    )


VOLT, AMP = NumberDeviceClass.VOLTAGE, NumberDeviceClass.CURRENT

# Ranges for 24 V models (the protocol lists 48 V ranges; 24 V = half).
NUMBERS: tuple[NumberEntityDescription, ...] = (
    _n("float_voltage", V, VOLT, WRITABLE["float_voltage"].minimum, WRITABLE["float_voltage"].maximum, 0.1),
    _n("absorption_voltage", V, VOLT, 24.0, 29.2, 0.1),
    _n("battery_low_voltage", V, VOLT, 17.0, 22.0, 0.1),
    _n("max_charger_current", A, AMP, 0, 80, 1),
    _n("battery_capacity_ah", "Ah", None, 0, 900, 1),
    _n("output_voltage", V, VOLT, 220, 240, 1),
    _n("output_frequency", HZ, NumberDeviceClass.FREQUENCY, 50, 60, 10),
    _n("max_discharger_current", A, AMP, 0, 21.7, 0.1),
    _n("battery_stop_discharging_voltage", V, VOLT, 22.0, 29.0, 0.1),
    _n("battery_stop_charging_voltage", V, VOLT, 22.0, 29.0, 0.1),
    _n("grid_max_charger_current", A, AMP, 1, 80, 1),
    _n("battery_low_voltage_inverter", V, VOLT, 20.0, 24.0, 0.1),
    _n("max_combine_charger_current", A, AMP, 1, 140, 1),
)

READ_ONLY = "Эту настройку пока можно менять только на дисплее инвертора"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: MustCoordinator = entry.runtime_data
    async_add_entities(MustNumber(coordinator, d) for d in NUMBERS)


class MustNumber(MustEntity, NumberEntity):
    def __init__(self, coordinator: MustCoordinator, description: NumberEntityDescription) -> None:
        super().__init__(coordinator, description, "number")

    @property
    def native_value(self):
        return self._value

    async def async_set_native_value(self, value: float) -> None:
        key = self.entity_description.key
        if key not in WRITABLE:
            raise HomeAssistantError(READ_ONLY)
        await self.coordinator.async_write_setting(key, value)
