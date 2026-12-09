"""Config flow: serial port, speed and Modbus address; options for polling."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .client import MustClient, MustLinkError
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
    DEVICE_NAME,
    DOMAIN,
)
from .registers import INFO, LIVE, decode_block


def _box(lo: float, hi: float, step: float = 1) -> NumberSelector:
    return NumberSelector(NumberSelectorConfig(min=lo, max=hi, step=step, mode=NumberSelectorMode.BOX))


async def _probe(data: dict[str, Any]) -> str:
    """Read the serial number. Raises MustLinkError if the inverter does not answer."""
    client = MustClient(
        data[CONF_PORT],
        baudrate=int(data[CONF_BAUDRATE]),
        device_id=int(data[CONF_DEVICE_ID]),
    )
    try:
        try:
            values = decode_block(INFO, await client.read_block(INFO))
            serial = values["serial"]
        except MustLinkError:
            values = decode_block(LIVE, await client.read_block(LIVE))
            serial = values["serial_live"]
    finally:
        client.close()
    if serial in (0, 0xFFFFFFFF):
        raise MustLinkError("no serial number")
    return str(serial)


class MustConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = {
                CONF_PORT: user_input[CONF_PORT].strip(),
                CONF_BAUDRATE: int(user_input[CONF_BAUDRATE]),
                CONF_DEVICE_ID: int(user_input[CONF_DEVICE_ID]),
            }
            try:
                serial = await _probe(user_input)
            except (MustLinkError, OSError):
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(serial)
                self._abort_if_unique_id_configured(updates=user_input)
                return self.async_create_entry(title=DEVICE_NAME, data=user_input)

        schema = vol.Schema(
            {
                vol.Required(CONF_PORT): TextSelector(),
                vol.Required(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): _box(1200, 115200),
                vol.Required(CONF_DEVICE_ID, default=DEFAULT_DEVICE_ID): _box(1, 247),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MustOptionsFlow()


class MustOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_TIMEOUT: float(user_input[CONF_TIMEOUT]),
                    CONF_RETRIES: int(user_input[CONF_RETRIES]),
                }
            )
        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)): _box(
                    5, 120
                ),
                vol.Required(CONF_TIMEOUT, default=opts.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)): _box(0.5, 10, 0.5),
                vol.Required(CONF_RETRIES, default=opts.get(CONF_RETRIES, DEFAULT_RETRIES)): _box(0, 10),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
