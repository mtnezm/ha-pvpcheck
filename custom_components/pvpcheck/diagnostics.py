"""Diagnostics for PVPCheck: what was downloaded and what "now" resolves to. Nothing private is involved."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .coordinator import PvpcheckConfigEntry
from .logic import madrid_date


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: PvpcheckConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    prices = coordinator.data
    now = dt_util.utcnow()
    hour = prices.hour_at(now) if prices else None
    return {
        "last_update_success": coordinator.last_update_success,
        "now": now.isoformat(),
        "madrid_date": madrid_date(now).isoformat(),
        "data": None
        if prices is None
        else {
            "version": prices.version,
            "generated": prices.generated.isoformat(),
            "days": {d.isoformat(): {"hours": len(day.hours), "mix": day.has_mix} for d, day in prices.days.items()},
            "current_hour": None
            if hour is None
            else {"start": hour.start.isoformat(), "price": hour.price, "level": hour.level, "mix": hour.mix},
        },
    }
