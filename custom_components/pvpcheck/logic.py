"""PVPCheck data model: parses pvpcheck.es/prices.json and computes what the page shows.

No Home Assistant imports, so it can be tested on its own. The rules match the page (site/pvpcheck.js in the
pvpcheck.es repository): keep them in step.

- Hours are rated against their own day, by rank: the cheapest third "cheap", the dearest third "expensive".
- Windows are the n consecutive hours with the lowest average price (the first one on a tie).
- The 30-day average is the mean of the daily averages up to and including today.
- Days are Europe/Madrid calendar days with 23, 24 or 25 hours (DST); hour starts are real instants.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Madrid")
SUPPORTED_VERSION = 1

# Generation sources in prices.json "mix_sources", in display order. Renewable ones as on the page.
MIX_SOURCES = (
    "solar",
    "eolica",
    "hidraulica",
    "otras_ren",
    "nuclear",
    "gas",
    "cogen",
    "bombeo",
    "importacion",
)
RENEWABLE = frozenset({"solar", "eolica", "hidraulica", "otras_ren"})

LEVEL_CHEAP = "cheap"
LEVEL_NORMAL = "normal"
LEVEL_EXPENSIVE = "expensive"
LEVELS = (LEVEL_CHEAP, LEVEL_NORMAL, LEVEL_EXPENSIVE)

_HM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_HOUR = timedelta(hours=1)


class FormatError(ValueError):
    """prices.json is not what this version understands."""


class UnsupportedVersion(FormatError):
    """prices.json has a format version newer than this integration."""

    def __init__(self, version: Any) -> None:
        super().__init__(f"unsupported prices.json version {version!r}")
        self.version = version


@dataclass(frozen=True, slots=True)
class Hour:
    """One hour of one day."""

    start: datetime  # aware, UTC
    end: datetime
    price: float  # PVPC, EUR/kWh
    level: str  # LEVELS
    mix: dict[str, float] | None  # source -> share of the hour's scheduled generation (0-1), or None
    mix_total: float = 0.0  # MWh behind those shares (weights the day's shares)

    @property
    def renewable(self) -> float | None:
        """Renewable share of the hour (0-1)."""
        if self.mix is None:
            return None
        return sum(v for k, v in self.mix.items() if k in RENEWABLE)

    @property
    def main_source(self) -> str | None:
        """Source with the largest share (the first one in MIX_SOURCES order on a tie)."""
        if not self.mix:
            return None
        return max(self.mix, key=lambda k: self.mix[k])


@dataclass(frozen=True, slots=True)
class Window:
    """n consecutive hours."""

    start: datetime
    end: datetime
    hours: int
    average: float


@dataclass(frozen=True, slots=True)
class Day:
    """One Europe/Madrid calendar day."""

    date: date
    hours: tuple[Hour, ...]

    @property
    def average(self) -> float:
        return sum(h.price for h in self.hours) / len(self.hours)

    @property
    def cheapest(self) -> Hour:
        return min(self.hours, key=lambda h: h.price)  # first one on a tie, like the page

    @property
    def dearest(self) -> Hour:
        return max(self.hours, key=lambda h: h.price)

    @property
    def has_mix(self) -> bool:
        return any(h.mix is not None for h in self.hours)

    def index_at(self, when: datetime) -> int | None:
        """Index of the hour that contains `when`."""
        for i, h in enumerate(self.hours):
            if h.start <= when < h.end:
                return i
        return None

    def best_window(self, n: int, from_index: int = 0) -> Window | None:
        """Cheapest n consecutive hours starting at from_index or later."""
        best: tuple[float, int] | None = None
        for i in range(max(0, from_index), len(self.hours) - n + 1):
            avg = sum(h.price for h in self.hours[i : i + n]) / n
            if best is None or avg < best[0]:
                best = (avg, i)
        if best is None:
            return None
        avg, i = best
        return Window(self.hours[i].start, self.hours[i + n - 1].end, n, avg)

    def dearest_from(self, from_index: int = 0) -> Hour | None:
        rest = self.hours[max(0, from_index) :]
        return max(rest, key=lambda h: h.price) if rest else None

    def mix_shares(self) -> dict[str, float] | None:
        """The day's scheduled generation shares, weighted by each hour's energy (hours without mix left out)."""
        rows = [h for h in self.hours if h.mix is not None and h.mix_total > 0]
        total = sum(h.mix_total for h in rows)
        if not total:
            return None
        return {k: sum(h.mix.get(k, 0.0) * h.mix_total for h in rows) / total for k in rows[0].mix}

    @property
    def renewable(self) -> float | None:
        shares = self.mix_shares()
        return None if shares is None else sum(v for k, v in shares.items() if k in RENEWABLE)


@dataclass(frozen=True, slots=True)
class Prices:
    """The whole prices.json."""

    version: int
    generated: datetime
    days: dict[date, Day]

    def day(self, d: date) -> Day | None:
        return self.days.get(d)

    def hour_at(self, when: datetime) -> Hour | None:
        day = self.days.get(madrid_date(when))
        if day is None:
            return None
        i = day.index_at(when)
        return None if i is None else day.hours[i]

    def next_hour(self, when: datetime) -> Hour | None:
        cur = self.hour_at(when)
        return self.hour_at(cur.end) if cur else None

    def average_30d(self, today: date) -> float | None:
        """Mean of the daily averages up to and including today (the page's 30-day reference)."""
        avgs = [d.average for k, d in self.days.items() if k <= today]
        return sum(avgs) / len(avgs) if avgs else None


def madrid_date(when: datetime) -> date:
    return when.astimezone(TZ).date()


def levels(prices: list[float]) -> list[str]:
    """By rank within the day: the cheapest third cheap, the dearest third expensive (stable on ties)."""
    n, third = len(prices), len(prices) // 3
    out = [LEVEL_NORMAL] * n
    for rank, i in enumerate(sorted(range(n), key=lambda i: prices[i])):
        if rank < third:
            out[i] = LEVEL_CHEAP
        elif rank >= n - third:
            out[i] = LEVEL_EXPENSIVE
    return out


def _hour_starts(d: date, stamps: list[str]) -> list[datetime]:
    """UTC start of each hour of a Madrid day. Uses the real length of the day (23/24/25 h) when it matches;
    otherwise the HH:MM stamps, taking a repeated one as the second (post-DST) occurrence."""
    first = datetime.combine(d, time(0), TZ).astimezone(ZoneInfo("UTC"))
    nxt = datetime.combine(d + timedelta(days=1), time(0), TZ).astimezone(ZoneInfo("UTC"))
    if round((nxt - first) / _HOUR) == len(stamps):
        starts = [first + k * _HOUR for k in range(len(stamps))]
        if all(s.astimezone(TZ).strftime("%H:%M") == t for s, t in zip(starts, stamps, strict=True)):
            return starts
    seen: set[str] = set()
    out = []
    for t in stamps:
        hh, mm = (int(x) for x in t.split(":"))
        local = datetime.combine(d, time(hh, mm), TZ).replace(fold=1 if t in seen else 0)
        seen.add(t)
        out.append(local.astimezone(ZoneInfo("UTC")))
    return out


def _shares(row: Any, sources: list[str]) -> tuple[dict[str, float] | None, float]:
    """One hour's MWh row -> (shares, total MWh); (None, 0) when missing or empty."""
    if not isinstance(row, list) or len(row) != len(sources):
        return None, 0.0
    try:
        vals = [max(0.0, float(v)) for v in row]
    except (TypeError, ValueError):
        return None, 0.0
    total = sum(vals)
    if total <= 0:
        return None, 0.0
    return {k: v / total for k, v in zip(sources, vals, strict=True)}, total


def parse(doc: Any) -> Prices:
    """prices.json (already decoded) -> Prices. Raises FormatError / UnsupportedVersion."""
    if not isinstance(doc, dict):
        raise FormatError("not an object")
    version = doc.get("version", 1)  # files from before the version field are version 1
    if version != SUPPORTED_VERSION:
        raise UnsupportedVersion(version)
    try:
        generated = datetime.fromisoformat(doc["generated"])
        raw_days = doc["days"]
        if generated.tzinfo is None or not isinstance(raw_days, list):
            raise FormatError("bad generated/days")
        sources = doc.get("mix_sources")
        sources = [str(s) for s in sources] if isinstance(sources, list) else None

        days: dict[date, Day] = {}
        for raw in raw_days:
            d = date.fromisoformat(raw["date"])
            stamps = [str(h["t"]) for h in raw["hours"]]
            prices = [float(h["p"]) for h in raw["hours"]]
            if not stamps or not all(_HM.match(t) for t in stamps):
                raise FormatError(f"bad hours on {d}")
            starts = _hour_starts(d, stamps)
            lv = levels(prices)
            mix = raw.get("mix") if sources else None
            mix = mix if isinstance(mix, list) and len(mix) == len(stamps) else None
            rows = [_shares(mix[i], sources) if mix and sources else (None, 0.0) for i in range(len(stamps))]
            hours = tuple(
                Hour(start=s, end=s + _HOUR, price=p, level=lv[i], mix=rows[i][0], mix_total=rows[i][1])
                for i, (s, p) in enumerate(zip(starts, prices, strict=True))
            )
            days[d] = Day(d, hours)
    except FormatError:
        raise
    except (KeyError, TypeError, ValueError) as err:
        raise FormatError(str(err)) from err
    if not days:
        raise FormatError("no days")
    return Prices(version=version, generated=generated, days=days)
