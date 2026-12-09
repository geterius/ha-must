"""Base entity for the MUST inverter."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEVICE_NAME, DOMAIN, MANUFACTURER
from .coordinator import MustCoordinator


class MustEntity(CoordinatorEntity[MustCoordinator]):
    """An entity backed by one decoded field of the inverter."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MustCoordinator, description: EntityDescription, platform: str) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        serial = coordinator.serial
        self._attr_unique_id = f"{serial}_{description.key}"
        self._attr_translation_key = description.translation_key or description.key
        # Stable, English entity ids whatever the HA language: sensor.must_<key>
        self.entity_id = f"{platform}.{DEVICE_NAME.lower()}_{description.key}"
        data = coordinator.data or {}
        # Constants of the inverter go into the device card, not into entities.
        model = " · ".join(
            part
            for part in (
                data.get("model"),
                f"{data['rated_power_watts']} W" if data.get("rated_power_watts") else None,
                f"{data['battery_voltage_grade']} V" if data.get("battery_voltage_grade") else None,
                f"{data['ac_voltage_grade']} V AC" if data.get("ac_voltage_grade") else None,
            )
            if part
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=DEVICE_NAME,
            manufacturer=MANUFACTURER,
            model=model or None,
            hw_version=data.get("hw_version"),
            sw_version=data.get("sw_version"),
            serial_number=serial,
        )

    @property
    def _value(self):
        return (self.coordinator.data or {}).get(self.entity_description.key)

    @property
    def available(self) -> bool:
        return super().available and self._value is not None
