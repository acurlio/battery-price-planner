"""The Growatt cloud, with the API token from the ShinePhone app. The token is never logged."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from typing import Any

from aiohttp import ClientError, ClientSession
from homeassistant.exceptions import HomeAssistantError

SERVERS = (
    "https://openapi.growatt.com",
    "https://openapi-us.growatt.com",
    "https://openapi-au.growatt.com",
    "https://openapi-cn.growatt.com",
)
BATTERY_TYPES = ("min", "sph", "spa", "wit")
PAUSE = 5.5  # Growatt accepts one read or change of a setting every 5 seconds.
SOC_KEYS = ("bmsSoc", "bdc1Soc", "soc", "soc1")


class GrowattError(HomeAssistantError):
    """Growatt refused the request."""


class NoConnection(GrowattError):
    pass


class InvalidToken(GrowattError):
    pass


class TooOften(GrowattError):
    pass


@dataclass(frozen=True, slots=True)
class Device:
    serial: str
    type: str


class GrowattCloud:
    def __init__(self, session: ClientSession, token: str, server: str, device: Device | None = None) -> None:
        self._session, self._token, self.server, self.device = session, token, server, device
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def _request(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            async with asyncio.timeout(20):
                url = f"{self.server}/v4/new-api/{endpoint}"
                async with self._session.post(url, params=params, headers={"token": self._token}) as answer:
                    return json.loads(await answer.text())
        except (ClientError, TimeoutError, ValueError) as err:
            # The original error can hold the address with the serial number.
            raise NoConnection(f"No usable answer from Growatt ({type(err).__name__})") from None

    async def _ask(self, endpoint: str, params: dict[str, Any]) -> Any:
        answer = await self._request(endpoint, params)
        if not isinstance(answer, dict):
            raise NoConnection("No usable answer from Growatt")
        code = answer.get("code", answer.get("error_code"))
        if code == 0:
            return answer.get("data")
        message = f"Growatt answered: {answer.get('message') or answer.get('error_msg')} ({code})"
        raise {2: InvalidToken, 100: TooOften, 102: TooOften}.get(code, GrowattError)(message)

    async def batteries(self) -> list[Device]:
        data = await self._ask("queryDeviceList", {"page": 1}) or {}
        return [Device(d["deviceSn"], d["deviceType"]) for d in data.get("data", []) if d.get("deviceType") in BATTERY_TYPES]

    def _params(self) -> dict[str, Any]:
        assert self.device
        return {"deviceSn": self.device.serial, "deviceType": self.device.type}

    async def details(self) -> dict[str, Any]:
        """Capacity and power, as far as Growatt knows them."""
        return await self._ask("queryDeviceInfoParam", self._params()) or {}

    async def state_of_charge(self) -> float | None:
        data = await self._ask("queryLastData", self._params()) or {}
        rows = data.get(self.device.type) or [{}]
        values = [float(v) for k in SOC_KEYS if (v := rows[0].get(k)) not in (None, "")]
        # Fields that a model does not use are 0 or -1.
        return next((v / 100 for v in values if 0 < v <= 100), 0.0 if values else None)

    async def _setting(self, endpoint: str, number: int, **extra: Any) -> Any:
        async with self._lock:
            await asyncio.sleep(min(PAUSE, max(0.0, self._last + PAUSE - time.monotonic())))
            try:
                return await self._ask(endpoint, {**self._params(), "setType": f"set_param_{number}", **extra})
            finally:
                self._last = time.monotonic()

    async def read(self, number: int) -> int:
        answer = await self._setting("readVppParameter", number)
        try:
            value = int(answer)
        except (TypeError, ValueError):
            raise GrowattError(f"Growatt gave no value for setting {number}") from None
        return value - 65536 if value > 32767 else value  # Negative numbers come back unsigned.

    async def write(self, number: int, value: int) -> None:
        await self._setting("setVppParameter", number, value=value)


async def connect(session: ClientSession, token: str) -> tuple[GrowattCloud, list[Device]]:
    """Find the regional server that knows this token."""
    problem: GrowattError | None = None
    empty: GrowattCloud | None = None
    for server in SERVERS:
        cloud = GrowattCloud(session, token, server)
        try:
            found = await cloud.batteries()
        except TooOften:
            raise  # This server knows the token.
        except GrowattError as err:
            if problem is None or isinstance(problem, NoConnection):
                problem = err
            continue
        if found:
            return cloud, found
        empty = empty or cloud
    if empty:
        return empty, []
    raise problem
