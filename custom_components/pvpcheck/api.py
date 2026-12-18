"""Reads pvpcheck.es/prices.json."""

from __future__ import annotations

import aiohttp

from .const import TIMEOUT, URL
from .logic import Prices, parse


class CannotConnect(Exception):
    """pvpcheck.es could not be reached, or answered with an error."""


async def fetch(session: aiohttp.ClientSession, version: str) -> Prices:
    """Download and parse prices.json. Raises CannotConnect, logic.FormatError, logic.UnsupportedVersion."""
    headers = {
        "Accept": "application/json",
        "User-Agent": f"HomeAssistant-PVPCheck/{version} (+https://github.com/mtnezm/ha-pvpcheck)",
    }
    try:
        async with session.get(URL, headers=headers, timeout=aiohttp.ClientTimeout(total=TIMEOUT)) as resp:
            resp.raise_for_status()
            doc = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnect(str(err) or type(err).__name__) from err
    return parse(doc)
