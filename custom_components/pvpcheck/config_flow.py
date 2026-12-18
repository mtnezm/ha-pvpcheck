"""Config flow for PVPCheck: nothing to configure, it only checks that pvpcheck.es answers."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.loader import async_get_integration

from .api import CannotConnect, fetch
from .const import DOMAIN, NAME
from .logic import FormatError, UnsupportedVersion


class PvpcheckConfigFlow(ConfigFlow, domain=DOMAIN):
    """Single entry (manifest: single_config_entry)."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            version = str((await async_get_integration(self.hass, DOMAIN)).version or "0")
            try:
                await fetch(async_get_clientsession(self.hass), version)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except UnsupportedVersion:
                errors["base"] = "unsupported_version"
            except FormatError:
                errors["base"] = "invalid_data"
            else:
                return self.async_create_entry(title=NAME, data={})
        return self.async_show_form(step_id="user", errors=errors)
