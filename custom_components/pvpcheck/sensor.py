"""Sensors for PVPCheck."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import CURRENCY_EURO, PERCENTAGE, EntityCategory, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import PvpcheckConfigEntry
from .entity import PvpcheckEntity
from .logic import LEVELS, MIX_SOURCES, Day, Hour, Prices, Window, madrid_date

PARALLEL_UPDATES = 0

PRICE_UNIT = f"{CURRENCY_EURO}/{UnitOfEnergy.KILO_WATT_HOUR}"


@dataclass(frozen=True, slots=True)
class Ctx:
    """What a sensor needs to compute its state: the data and "now"."""

    prices: Prices
    now: datetime

    @property
    def today(self) -> date:
        return madrid_date(self.now)

    @property
    def day_today(self) -> Day | None:
        return self.prices.day(self.today)

    @property
    def day_tomorrow(self) -> Day | None:
        return self.prices.day(self.today + timedelta(days=1))

    @property
    def hour(self) -> Hour | None:
        return self.prices.hour_at(self.now)

    @property
    def from_index(self) -> int:
        """Index of the current hour in today (windows "from now", like the page)."""
        day = self.day_today
        i = day.index_at(self.now) if day else None
        return i or 0


@dataclass(frozen=True, kw_only=True)
class PvpcheckSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Ctx], Any]
    attrs_fn: Callable[[Ctx], dict[str, Any] | None] = lambda _: None


def _r(x: float | None, nd: int) -> float | None:
    return None if x is None else round(x, nd)


def _pct(x: float | None) -> float | None:
    return None if x is None else round(x * 100, 1)


def _hours_attr(day: Day | None) -> list[dict[str, Any]]:
    """Every hour of a day, for charts and templates (not recorded)."""
    if day is None:
        return []
    return [
        {
            "start": dt_util.as_local(h.start).isoformat(),
            "end": dt_util.as_local(h.end).isoformat(),
            "price": h.price,
            "level": h.level,
            "renewable": _pct(h.renewable),
        }
        for h in day.hours
    ]


def _window_attrs(w: Window | None) -> dict[str, Any] | None:
    if w is None:
        return None
    return {"end": dt_util.as_local(w.end).isoformat(), "hours": w.hours, "average_price": round(w.average, 5)}


def _window_today(n: int) -> PvpcheckSensorDescription:
    def win(c: Ctx) -> Window | None:
        return c.day_today.best_window(n, c.from_index) if c.day_today else None

    return PvpcheckSensorDescription(
        key=f"cheapest_{n}h",
        translation_key=f"cheapest_{n}h",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: (w := win(c)) and w.start,
        attrs_fn=lambda c: _window_attrs(win(c)),
    )


def _window_tomorrow(n: int) -> PvpcheckSensorDescription:
    def win(c: Ctx) -> Window | None:
        return c.day_tomorrow.best_window(n) if c.day_tomorrow else None

    return PvpcheckSensorDescription(
        key=f"tomorrow_cheapest_{n}h",
        translation_key=f"tomorrow_cheapest_{n}h",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: (w := win(c)) and w.start,
        attrs_fn=lambda c: _window_attrs(win(c)),
    )


def _price(key: str, fn: Callable[[Ctx], float | None], attrs: Callable[[Ctx], dict | None] = lambda _: None):
    return PvpcheckSensorDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        value_fn=lambda c: _r(fn(c), 5),
        attrs_fn=attrs,
    )


def _at(h: Hour | None) -> dict[str, Any] | None:
    return None if h is None else {"start": dt_util.as_local(h.start).isoformat()}


def _vs_30d(c: Ctx) -> float | None:
    day, ref = c.day_today, c.prices.average_30d(c.today)
    return None if not day or not ref else round((day.average / ref - 1) * 100, 1)


def _share(source: str) -> PvpcheckSensorDescription:
    return PvpcheckSensorDescription(
        key=f"share_{source}",
        translation_key=f"share_{source}",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        value_fn=lambda c: _pct(h.mix.get(source, 0.0)) if (h := c.hour) and h.mix else None,
    )


SENSORS: tuple[PvpcheckSensorDescription, ...] = (
    _price(
        "price",
        lambda c: c.hour and c.hour.price,
        lambda c: {
            "start": (h := c.hour) and dt_util.as_local(h.start).isoformat(),
            "today": _hours_attr(c.day_today),
            "tomorrow": _hours_attr(c.day_tomorrow),
        },
    ),
    _price("next_hour_price", lambda c: (h := c.prices.next_hour(c.now)) and h.price),
    PvpcheckSensorDescription(
        key="price_level",
        translation_key="price_level",
        device_class=SensorDeviceClass.ENUM,
        options=list(LEVELS),
        value_fn=lambda c: c.hour and c.hour.level,
    ),
    _price("today_average", lambda c: c.day_today and c.day_today.average),
    _price(
        "today_min",
        lambda c: c.day_today and c.day_today.cheapest.price,
        lambda c: _at(c.day_today and c.day_today.cheapest),
    ),
    _price(
        "today_max",
        lambda c: c.day_today and c.day_today.dearest.price,
        lambda c: _at(c.day_today and c.day_today.dearest),
    ),
    _price("tomorrow_average", lambda c: c.day_tomorrow and c.day_tomorrow.average),
    _price(
        "tomorrow_min",
        lambda c: c.day_tomorrow and c.day_tomorrow.cheapest.price,
        lambda c: _at(c.day_tomorrow and c.day_tomorrow.cheapest),
    ),
    _price(
        "tomorrow_max",
        lambda c: c.day_tomorrow and c.day_tomorrow.dearest.price,
        lambda c: _at(c.day_tomorrow and c.day_tomorrow.dearest),
    ),
    _price("average_30d", lambda c: c.prices.average_30d(c.today)),
    PvpcheckSensorDescription(
        key="today_vs_30d",
        translation_key="today_vs_30d",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_vs_30d,
    ),
    _window_today(1),
    _window_today(2),
    _window_today(3),
    PvpcheckSensorDescription(
        key="most_expensive_hour",
        translation_key="most_expensive_hour",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: (h := c.day_today and c.day_today.dearest_from(c.from_index)) and h.start,
        attrs_fn=lambda c: (
            (h := c.day_today and c.day_today.dearest_from(c.from_index))
            and {"end": dt_util.as_local(h.end).isoformat(), "price": h.price}
        ),
    ),
    _window_tomorrow(1),
    _window_tomorrow(2),
    _window_tomorrow(3),
    PvpcheckSensorDescription(
        key="renewable_share",
        translation_key="renewable_share",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda c: _pct(c.hour and c.hour.renewable),
        attrs_fn=lambda c: {
            "today_average": _pct(c.day_today and c.day_today.renewable),
            "tomorrow_average": _pct(c.day_tomorrow and c.day_tomorrow.renewable),
        },
    ),
    PvpcheckSensorDescription(
        key="main_source",
        translation_key="main_source",
        device_class=SensorDeviceClass.ENUM,
        options=list(MIX_SOURCES),
        value_fn=lambda c: (h := c.hour) and h.main_source in MIX_SOURCES and h.main_source or None,
        attrs_fn=lambda c: (h := c.hour) and h.mix and {"shares": {k: _pct(v) for k, v in h.mix.items()}},
    ),
    *(_share(s) for s in MIX_SOURCES),
    PvpcheckSensorDescription(
        key="last_update",
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.prices.generated,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: PvpcheckConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(PvpcheckSensor(coordinator, d) for d in SENSORS)


class PvpcheckSensor(PvpcheckEntity, SensorEntity):
    """A PVPCheck sensor."""

    _platform_domain = "sensor"

    entity_description: PvpcheckSensorDescription
    # The hour lists of the price sensor are large and change every day: keep them out of the recorder.
    _unrecorded_attributes = frozenset({"today", "tomorrow"})

    def _ctx(self) -> Ctx:
        return Ctx(self.coordinator.data, dt_util.utcnow())

    @property
    def native_value(self) -> Any:
        value = self.entity_description.value_fn(self._ctx())
        return None if value is False or value == "" else value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self.entity_description.attrs_fn(self._ctx()) or None
