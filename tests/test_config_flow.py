"""Config and options flow."""

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.must.client import MustLinkError
from custom_components.must.const import DOMAIN

USER = {"port": " /dev/serial/by-id/usb-FTDI ", "baudrate": 19200, "device_id": 4}


async def test_user_flow(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with (
        patch("custom_components.must.config_flow._probe", return_value="12345"),
        patch("custom_components.must.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "MUST"
    assert result["data"]["port"] == "/dev/serial/by-id/usb-FTDI"
    assert result["result"].unique_id == "12345"


async def test_user_flow_no_answer(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    with patch("custom_components.must.config_flow._probe", side_effect=MustLinkError("x")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], USER)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
