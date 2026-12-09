"""On/off settings of the MUST inverter. Read-only until stage 4."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MustCoordinator
from .entity import MustEntity
from .number import READ_ONLY

SWITCHES = tuple(
    SwitchEntityDescription(key=key, entity_category=EntityCategory.CONFIG)
    for key in (
        "charger",
        "offgrid_work",
        "power_saving_mode",
        "overload_restart",
        "over_temperature_restart",
        "overload_bypass",
        "auto_turn_page",
        "grid_buzz",
        "buzz",
        "lcd_light",
        "record_fault",
    )
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: MustCoordinator = entry.runtime_data
    async_add_entities(MustSwitch(coordinator, d) for d in SWITCHES)


class MustSwitch(MustEntity, SwitchEntity):
    def __init__(self, coordinator: MustCoordinator, description: SwitchEntityDescription) -> None:
        super().__init__(coordinator, description, "switch")

    @property
    def is_on(self) -> bool | None:
        return self._value

    async def async_turn_on(self, **kwargs) -> None:
        raise HomeAssistantError(READ_ONLY)

    async def async_turn_off(self, **kwargs) -> None:
        raise HomeAssistantError(READ_ONLY)
