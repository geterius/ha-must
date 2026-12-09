"""MUST PH18 inverter over RS-485 (Modbus RTU)."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .client import MustClient
from .const import (
    CONF_BAUDRATE,
    CONF_DEVICE_ID,
    CONF_PORT,
    CONF_RETRIES,
    CONF_SCAN_INTERVAL,
    CONF_TIMEOUT,
    DEFAULT_BAUDRATE,
    DEFAULT_DEVICE_ID,
    DEFAULT_RETRIES,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
)
from .coordinator import MustCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT, Platform.SWITCH]

type MustConfigEntry = ConfigEntry[MustCoordinator]


def _opt(entry: ConfigEntry, key: str, default):
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(hass: HomeAssistant, entry: MustConfigEntry) -> bool:
    client = MustClient(
        entry.data[CONF_PORT],
        baudrate=entry.data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE),
        device_id=entry.data.get(CONF_DEVICE_ID, DEFAULT_DEVICE_ID),
        timeout=_opt(entry, CONF_TIMEOUT, DEFAULT_TIMEOUT),
        retries=_opt(entry, CONF_RETRIES, DEFAULT_RETRIES),
    )
    coordinator = MustCoordinator(hass, entry, client, _opt(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))

    await coordinator.async_read_info()
    if coordinator.serial is None:
        client.close()
        raise ConfigEntryNotReady("the inverter did not report its serial number")

    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryNotReady:
        client.close()
        raise

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MustConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data.client.close()
    return unloaded


async def _async_options_updated(hass: HomeAssistant, entry: MustConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
