"""Binary sensors of the MUST inverter: relays and the link."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MustCoordinator
from .entity import MustEntity

RELAYS = ("relay_inverter", "relay_grid", "relay_load", "relay_n_line", "relay_dc", "relay_earth", "relay_battery")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: MustCoordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [
        MustBinarySensor(
            coordinator,
            BinarySensorEntityDescription(key=key, device_class=BinarySensorDeviceClass.POWER),
        )
        for key in RELAYS
    ]
    entities.append(MustLinkSensor(coordinator))
    async_add_entities(entities)


class MustBinarySensor(MustEntity, BinarySensorEntity):
    def __init__(self, coordinator: MustCoordinator, description: BinarySensorEntityDescription) -> None:
        super().__init__(coordinator, description, "binary_sensor")

    @property
    def is_on(self) -> bool | None:
        return self._value


class MustLinkSensor(MustEntity, BinarySensorEntity):
    """On while the live block answers; never unavailable itself."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: MustCoordinator) -> None:
        super().__init__(
            coordinator,
            BinarySensorEntityDescription(key="link", device_class=BinarySensorDeviceClass.CONNECTIVITY),
            "binary_sensor",
        )

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success
