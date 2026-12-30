"""Polling of the inverter: one coordinator, blocks read at different rates."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import MustClient, MustLinkError
from .const import CHARGER_EVERY, DOMAIN, SETTINGS_EVERY, STALE_AFTER, VERIFY_ATTEMPTS, VERIFY_DELAY
from .registers import (
    CHARGER,
    CHARGER_SETTINGS,
    INFO,
    INVERTER_SETTINGS,
    LIVE,
    Block,
    decode_block,
    encode_setting,
)

_LOGGER = logging.getLogger(__name__)


class MustCoordinator(DataUpdateCoordinator[dict]):
    """Reads the inverter and keeps the last good value of every field."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: MustClient,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self._tick = 0
        self._values: dict = {}
        self._block_ok: dict[str, float] = {}  # block key -> time of last good read
        self._write_lock = asyncio.Lock()
        self._started = time.monotonic()

    @property
    def serial(self) -> str | None:
        value = self._values.get("serial") or self._values.get("serial_live")
        if value in (None, 0, 0xFFFFFFFF):
            return None
        return str(value)

    async def _read(self, block: Block) -> bool:
        try:
            registers = await self.client.read_block(block)
        except MustLinkError as err:
            _LOGGER.debug("no answer: %s", err)
            return False
        self._values.update(decode_block(block, registers))
        self._block_ok[block.key] = time.monotonic()
        return True

    async def async_read_info(self) -> None:
        """Read the passport; falls back to the serial number in the live block."""
        if not await self._read(INFO):
            await self._read(LIVE)

    async def _async_update_data(self) -> dict:
        tick = self._tick
        self._tick += 1

        await self._read(LIVE)
        if tick % CHARGER_EVERY == 0 or CHARGER.key not in self._block_ok:
            await self._read(CHARGER)
        if tick % SETTINGS_EVERY == 0 or CHARGER_SETTINGS.key not in self._block_ok:
            await self._read(CHARGER_SETTINGS)
        if tick % SETTINGS_EVERY == 0 or INVERTER_SETTINGS.key not in self._block_ok:
            await self._read(INVERTER_SETTINGS)
        if INFO.key not in self._block_ok and tick % SETTINGS_EVERY == 0:
            await self._read(INFO)

        last_live = self._block_ok.get(LIVE.key, self._started)
        if time.monotonic() - last_live > STALE_AFTER:
            raise UpdateFailed(f"no answer from the inverter for over {STALE_AFTER} s")

        return dict(self._values)

    async def async_write_setting(self, key: str, value: float) -> None:
        """Write one setting and make sure the inverter really took it."""
        try:
            fld, _ = encode_setting(key, value)
        except ValueError as err:
            raise ServiceValidationError(f"Недопустимое значение: {err}") from err
        value = round(value, 1)

        async with self._write_lock:
            # Fresh value first: no writing over a bad link, no needless wear
            # of the inverter's memory when nothing changes.
            if not await self._read(fld.block):
                raise HomeAssistantError("Инвертор не отвечает, значение не записывалось")
            before = self._values.get(key)
            if before == value:
                self._publish()
                return

            write_error: MustLinkError | None = None
            try:
                await self.client.write_setting(key, value)
            except MustLinkError as err:
                # The answer may be lost although the value was taken: read it back.
                write_error = err
                _LOGGER.warning("Запись %s = %s: %s", key, value, err)

            verified = False
            for _ in range(VERIFY_ATTEMPTS):
                await asyncio.sleep(VERIFY_DELAY)
                if await self._read(fld.block):
                    verified = True
                    if self._values.get(key) == value:
                        break
            self._publish()

        if not verified:
            raise HomeAssistantError(
                f"Значение {value} отправлено, но проверить его не удалось: инвертор не отвечает. "
                "Проверьте настройку на дисплее"
            )
        actual = self._values.get(key)
        if actual != value:
            reason = f" ({write_error})" if write_error else ""
            raise HomeAssistantError(f"Инвертор не принял значение {value}: сейчас {actual}{reason}")
        _LOGGER.info("%s: %s -> %s, проверено", key, before, value)

    def _publish(self) -> None:
        """Show the values just read without touching the polling schedule."""
        self.data = dict(self._values)
        self.async_update_listeners()

    def block_fresh(self, block: Block, max_age: float) -> bool:
        ok = self._block_ok.get(block.key)
        return ok is not None and time.monotonic() - ok <= max_age
