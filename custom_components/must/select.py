"""Mode settings of the MUST inverter. Read-only until stage 4."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MustCoordinator
from .entity import MustEntity
from .number import READ_ONLY
from .registers import BATTERY_TYPE, CHARGER_SOURCE_PRIORITY, ENERGY_USE_MODE, GRID_PROTECT_STANDARD


def _s(key, options) -> SelectEntityDescription:
    return SelectEntityDescription(
        key=key,
        options=[o for o in options if o],
        entity_category=EntityCategory.CONFIG,
    )


SELECTS = (
    _s("battery_type", BATTERY_TYPE),
    _s("energy_use_mode", ENERGY_USE_MODE),
    _s("grid_protect_standard", GRID_PROTECT_STANDARD),
    _s("charger_source_priority", CHARGER_SOURCE_PRIORITY),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: MustCoordinator = entry.runtime_data
    async_add_entities(MustSelect(coordinator, d) for d in SELECTS)


class MustSelect(MustEntity, SelectEntity):
    def __init__(self, coordinator: MustCoordinator, description: SelectEntityDescription) -> None:
        super().__init__(coordinator, description, "select")

    @property
    def current_option(self) -> str | None:
        return self._value

    async def async_select_option(self, option: str) -> None:
        raise HomeAssistantError(READ_ONLY)
