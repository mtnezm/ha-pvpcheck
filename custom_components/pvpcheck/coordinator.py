"""Data update coordinator for PVPCheck."""

from __future__ import annotations

import logging
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.loader import async_get_integration

from .api import CannotConnect, fetch
from .const import DOMAIN, SCAN_INTERVAL
from .logic import FormatError, Prices, UnsupportedVersion

_LOGGER = logging.getLogger(__name__)

type PvpcheckConfigEntry = ConfigEntry[PvpcheckCoordinator]


class PvpcheckCoordinator(DataUpdateCoordinator[Prices]):
    """Polls prices.json; entities work out "now" themselves from the parsed data."""

    config_entry: PvpcheckConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PvpcheckConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self._version = "0"

    async def _async_setup(self) -> None:
        self._version = str((await async_get_integration(self.hass, DOMAIN)).version or "0")

    async def _async_update_data(self) -> Prices:
        try:
            return await fetch(async_get_clientsession(self.hass), self._version)
        except CannotConnect as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        except UnsupportedVersion as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="unsupported_version",
                translation_placeholders={"version": str(err.version)},
            ) from err
        except FormatError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="invalid_data", translation_placeholders={"error": str(err)}
            ) from err

    @callback
    def async_start_hourly_tick(self) -> None:
        """Recalculate every entity at the start of each hour (current price, level, windows), without fetching."""

        @callback
        def _tick(_now: datetime) -> None:
            if self.data is not None:
                self.async_update_listeners()

        self.config_entry.async_on_unload(async_track_time_change(self.hass, _tick, minute=0, second=0))
