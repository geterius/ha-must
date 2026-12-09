"""Sensors of the MUST inverter."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfApparentPower,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MustCoordinator
from .entity import MustEntity
from .registers import CHARGING_STATE, WORK_STATE

V, A, W, VA, HZ, C, KWH = (
    UnitOfElectricPotential.VOLT,
    UnitOfElectricCurrent.AMPERE,
    UnitOfPower.WATT,
    UnitOfApparentPower.VOLT_AMPERE,
    UnitOfFrequency.HERTZ,
    UnitOfTemperature.CELSIUS,
    UnitOfEnergy.KILO_WATT_HOUR,
)
MEAS = SensorStateClass.MEASUREMENT


def _m(key, unit, device_class, precision=None, enabled=True) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        native_unit_of_measurement=unit,
        device_class=device_class,
        state_class=MEAS,
        suggested_display_precision=precision,
        entity_registry_enabled_default=enabled,
    )


def _energy(key) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        native_unit_of_measurement=KWH,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
    )


SENSORS: tuple[SensorEntityDescription, ...] = (
    # Live
    SensorEntityDescription(key="work_state", device_class=SensorDeviceClass.ENUM, options=list(WORK_STATE)),
    _m("battery_voltage_inverter", V, SensorDeviceClass.VOLTAGE, 1),
    _m("inverter_voltage", V, SensorDeviceClass.VOLTAGE, 1),
    _m("grid_voltage", V, SensorDeviceClass.VOLTAGE, 1),
    _m("bus_voltage", V, SensorDeviceClass.VOLTAGE, 1),
    _m("control_current", A, SensorDeviceClass.CURRENT, 1),
    _m("inverter_current", A, SensorDeviceClass.CURRENT, 1),
    _m("grid_current", A, SensorDeviceClass.CURRENT, 1),
    _m("load_current", A, SensorDeviceClass.CURRENT, 1),
    _m("p_inverter", W, SensorDeviceClass.POWER, 0),
    _m("p_grid", W, SensorDeviceClass.POWER, 0),
    _m("p_load", W, SensorDeviceClass.POWER, 0),
    _m("load_percent", PERCENTAGE, None, 0),
    _m("s_inverter", VA, SensorDeviceClass.APPARENT_POWER, 0),
    _m("s_grid", VA, SensorDeviceClass.APPARENT_POWER, 0),
    _m("s_load", VA, SensorDeviceClass.APPARENT_POWER, 0),
    _m("inverter_frequency", HZ, SensorDeviceClass.FREQUENCY, 2),
    _m("grid_frequency", HZ, SensorDeviceClass.FREQUENCY, 2),
    _m("ac_radiator_temperature", C, SensorDeviceClass.TEMPERATURE, 0),
    _m("transformer_temperature", C, SensorDeviceClass.TEMPERATURE, 0),
    _m("dc_radiator_temperature", C, SensorDeviceClass.TEMPERATURE, 0),
    _m("battery_power", W, SensorDeviceClass.POWER, 0),
    _m("battery_current", A, SensorDeviceClass.CURRENT, 0),
    _energy("accumulated_charger_energy"),
    _energy("accumulated_discharger_energy"),
    _energy("accumulated_buy_energy"),
    _energy("accumulated_sell_energy"),
    _energy("accumulated_load_energy"),
    _energy("accumulated_self_use_energy"),
    _energy("accumulated_grid_charger_energy"),
    SensorEntityDescription(key="error_message_inverter"),
    SensorEntityDescription(key="warning_message_inverter"),
    # Charger
    SensorEntityDescription(key="charging_state", device_class=SensorDeviceClass.ENUM, options=list(CHARGING_STATE)),
    _m("battery_voltage", V, SensorDeviceClass.VOLTAGE, 1),
    SensorEntityDescription(key="error_message_charger"),
    SensorEntityDescription(key="warning_message_charger"),
    # Read-only settings
    _m("battery_high_voltage", V, SensorDeviceClass.VOLTAGE, 1),
    _m("battery_high_voltage_inverter", V, SensorDeviceClass.VOLTAGE, 1),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: MustCoordinator = entry.runtime_data
    entities: list[SensorEntity] = [MustSensor(coordinator, d) for d in SENSORS]
    entities += [
        MustLinkRateSensor(coordinator),
        MustLinkFailuresSensor(coordinator),
        MustLastSuccessSensor(coordinator),
    ]
    async_add_entities(entities)


class MustSensor(MustEntity, SensorEntity):
    def __init__(self, coordinator: MustCoordinator, description: SensorEntityDescription) -> None:
        super().__init__(coordinator, description, "sensor")

    @property
    def native_value(self):
        return self._value


# --- Link diagnostics: always available, they describe the link itself ---


class _LinkSensor(MustEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: MustCoordinator, description: SensorEntityDescription) -> None:
        super().__init__(coordinator, description, "sensor")

    @property
    def available(self) -> bool:
        return True


class MustLinkRateSensor(_LinkSensor):
    def __init__(self, coordinator: MustCoordinator) -> None:
        super().__init__(
            coordinator,
            SensorEntityDescription(
                key="link_success_rate",
                native_unit_of_measurement=PERCENTAGE,
                state_class=MEAS,
                suggested_display_precision=1,
            ),
        )

    @property
    def native_value(self):
        return self.coordinator.client.stats.success_rate


class MustLinkFailuresSensor(_LinkSensor):
    def __init__(self, coordinator: MustCoordinator) -> None:
        super().__init__(
            coordinator,
            SensorEntityDescription(key="link_failures", state_class=SensorStateClass.TOTAL_INCREASING),
        )

    @property
    def native_value(self):
        return self.coordinator.client.stats.failures


class MustLastSuccessSensor(_LinkSensor):
    def __init__(self, coordinator: MustCoordinator) -> None:
        super().__init__(
            coordinator,
            SensorEntityDescription(key="link_last_success", device_class=SensorDeviceClass.TIMESTAMP),
        )

    @property
    def native_value(self):
        ts = self.coordinator.client.stats.last_success
        return datetime.fromtimestamp(ts, UTC) if ts else None
