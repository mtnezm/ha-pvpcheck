"""Binary sensors for PVPCheck: simple triggers for automations."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import PvpcheckConfigEntry
from .entity import PvpcheckEntity
from .logic import LEVEL_CHEAP, LEVEL_EXPENSIVE, Window
from .sensor import Ctx

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PvpcheckBinaryDescription(BinarySensorEntityDescription):
    is_on_fn: Callable[[Ctx], bool | None]
    attrs_fn: Callable[[Ctx], dict[str, Any] | None] = lambda _: None


def _day_window(c: Ctx, n: int) -> Window | None:
    """Today's cheapest n-hour block over the whole day. Unlike the "cheapest window" sensors (from now on),
    it stays put during the day, so "on" means the same block from start to end."""
    return c.day_today.best_window(n) if c.day_today else None


def _in_window(n: int) -> PvpcheckBinaryDescription:
    def on(c: Ctx) -> bool | None:
        w = _day_window(c, n)
        return None if w is None else w.start <= c.now < w.end

    def attrs(c: Ctx) -> dict[str, Any] | None:
        w = _day_window(c, n)
        if w is None:
            return None
        return {
            "start": dt_util.as_local(w.start).isoformat(),
            "end": dt_util.as_local(w.end).isoformat(),
            "average_price": round(w.average, 5),
        }

    return PvpcheckBinaryDescription(
        key=f"in_cheapest_{n}h", translation_key=f"in_cheapest_{n}h", is_on_fn=on, attrs_fn=attrs
    )


BINARY_SENSORS: tuple[PvpcheckBinaryDescription, ...] = (
    PvpcheckBinaryDescription(
        key="cheap_hour",
        translation_key="cheap_hour",
        is_on_fn=lambda c: None if (h := c.hour) is None else h.level == LEVEL_CHEAP,
    ),
    PvpcheckBinaryDescription(
        key="expensive_hour",
        translation_key="expensive_hour",
        is_on_fn=lambda c: None if (h := c.hour) is None else h.level == LEVEL_EXPENSIVE,
    ),
    _in_window(1),
    _in_window(2),
    _in_window(3),
    PvpcheckBinaryDescription(
        key="tomorrow_available",
        translation_key="tomorrow_available",
        is_on_fn=lambda c: c.day_tomorrow is not None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: PvpcheckConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(PvpcheckBinarySensor(coordinator, d) for d in BINARY_SENSORS)


class PvpcheckBinarySensor(PvpcheckEntity, BinarySensorEntity):
    """A PVPCheck binary sensor."""

    _platform_domain = "binary_sensor"

    entity_description: PvpcheckBinaryDescription

    def _ctx(self) -> Ctx:
        return Ctx(self.coordinator.data, dt_util.utcnow())

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.is_on_fn(self._ctx())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attrs_fn(self._ctx())
