"""Modbus RTU link to the inverter, with retries and link statistics."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from dataclasses import dataclass, field

from pymodbus.client import AsyncModbusSerialClient
from pymodbus.exceptions import ModbusException

from .registers import FORBIDDEN, Block, encode_setting

_LOGGER = logging.getLogger(__name__)

# Pause between two requests on the bus, so the inverter keeps up.
INTER_REQUEST_DELAY = 0.05


class MustLinkError(Exception):
    """The inverter did not answer a request, even after retries."""


@dataclass
class LinkStats:
    """Counters shown as diagnostic entities."""

    requests: int = 0
    failures: int = 0
    last_success: float | None = None  # time.time()
    recent: deque = field(default_factory=lambda: deque(maxlen=100))  # True/False

    def record(self, ok: bool) -> None:
        self.requests += 1
        self.recent.append(ok)
        if ok:
            self.last_success = time.time()
        else:
            self.failures += 1

    @property
    def success_rate(self) -> float | None:
        if not self.recent:
            return None
        return round(100 * sum(self.recent) / len(self.recent), 1)


class MustClient:
    """One inverter on one serial port."""

    def __init__(
        self,
        port: str,
        *,
        baudrate: int = 19200,
        device_id: int = 4,
        timeout: float = 2.0,
        retries: int = 3,
    ) -> None:
        self._device_id = device_id
        self._client = AsyncModbusSerialClient(
            port,
            baudrate=baudrate,
            bytesize=8,
            parity="N",
            stopbits=1,
            timeout=timeout,
            retries=retries,
            reconnect_delay=0.3,
            reconnect_delay_max=5,
        )
        self._lock = asyncio.Lock()
        self.stats = LinkStats()

    async def connect(self) -> bool:
        if self._client.connected:
            return True
        return await self._client.connect()

    def close(self) -> None:
        self._client.close()

    async def read_block(self, block: Block) -> list[int]:
        """Read one block of holding registers. Raises MustLinkError."""
        for lo, hi in FORBIDDEN:
            if block.start <= lo and block.end >= hi:
                raise ValueError(f"block {block.key} covers forbidden range {lo}-{hi}")

        async with self._lock:
            try:
                if not await self.connect():
                    raise MustLinkError("serial port is not open")
                response = await self._client.read_holding_registers(
                    block.start, count=block.count, device_id=self._device_id
                )
                if response.isError():
                    raise MustLinkError(f"inverter answered with an error: {response}")
                registers = list(response.registers)
                if len(registers) != block.count:
                    raise MustLinkError(f"expected {block.count} registers, got {len(registers)}")
            except (ModbusException, MustLinkError, OSError) as err:
                self.stats.record(False)
                raise MustLinkError(f"{block.key} ({block.start}): {err}") from err
            finally:
                await asyncio.sleep(INTER_REQUEST_DELAY)

        self.stats.record(True)
        return registers

    async def write_setting(self, key: str, value: float) -> None:
        """Write one allowed setting (function 06). Raises ValueError or MustLinkError.

        The address and the range come from the WRITABLE table, so nothing
        outside it can reach the inverter.
        """
        fld, raw = encode_setting(key, value)

        async with self._lock:
            try:
                if not await self.connect():
                    raise MustLinkError("serial port is not open")
                response = await self._client.write_register(fld.address, raw, device_id=self._device_id)
                if response.isError():
                    raise MustLinkError(f"inverter answered with an error: {response}")
            except (ModbusException, MustLinkError, OSError) as err:
                self.stats.record(False)
                raise MustLinkError(f"write {key} ({fld.address}): {err}") from err
            finally:
                await asyncio.sleep(INTER_REQUEST_DELAY)

        self.stats.record(True)
