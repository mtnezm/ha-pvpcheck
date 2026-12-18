"""Tests for logic.py: parsing and the page's rules, without Home Assistant."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from custom_components.pvpcheck.logic import (
    LEVEL_CHEAP,
    LEVEL_EXPENSIVE,
    LEVEL_NORMAL,
    TZ,
    FormatError,
    UnsupportedVersion,
    levels,
    parse,
)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "prices.json").read_text())


def day(d: str, stamps: list[str], prices: list[float] | None = None, mix=None) -> dict:
    prices = prices or [0.1 + i / 100 for i in range(len(stamps))]
    out = {"date": d, "hours": [{"t": t, "p": p} for t, p in zip(stamps, prices, strict=True)]}
    if mix is not None:
        out["mix"] = mix
    return out


HOURS24 = [f"{h:02d}:00" for h in range(24)]


def doc(*days: dict, **extra) -> dict:
    return {"version": 1, "generated": "2026-12-18T10:00:00+01:00", "days": list(days), **extra}


def test_real_fixture_parses() -> None:
    prices = parse(FIXTURE)  # no "version" key yet on the live file: version 1
    assert prices.version == 1
    assert len(prices.days) == len(FIXTURE["days"])
    today = prices.day(date(2026, 12, 18))
    assert today is not None and len(today.hours) == 24 and today.has_mix
    for h in today.hours:
        assert h.mix is not None and abs(sum(h.mix.values()) - 1) < 1e-9
        assert 0 <= h.renewable <= 1


def test_levels_by_thirds_stable() -> None:
    # 6 hours: 2 cheapest, 2 dearest; ties keep their order (stable), like Array.prototype.sort
    assert levels([5, 1, 3, 1, 9, 9]) == [
        LEVEL_NORMAL,
        LEVEL_CHEAP,
        LEVEL_NORMAL,
        LEVEL_CHEAP,
        LEVEL_EXPENSIVE,
        LEVEL_EXPENSIVE,
    ]
    assert levels([2, 2, 2]) == [LEVEL_CHEAP, LEVEL_NORMAL, LEVEL_EXPENSIVE]
    assert levels([1, 2]) == [LEVEL_NORMAL, LEVEL_NORMAL]  # 2 // 3 == 0: nothing is cheap or dear


def test_hour_instants_normal_day() -> None:
    d = parse(doc(day("2026-12-18", HOURS24))).day(date(2026, 12, 18))
    assert d.hours[0].start == datetime(2026, 12, 17, 23, 0, tzinfo=UTC)
    assert d.hours[-1].end == datetime(2026, 12, 18, 23, 0, tzinfo=UTC)
    assert all(b.start == a.end for a, b in zip(d.hours, d.hours[1:], strict=False))


def test_hour_instants_dst_days() -> None:
    spring = [t for t in HOURS24 if t != "02:00"]  # 2026-03-29: 23 h
    autumn = HOURS24[:3] + ["02:00"] + HOURS24[3:]  # 2026-10-25: 25 h, 02:00 twice
    p = parse(doc(day("2026-03-29", spring), day("2026-10-25", autumn)))
    s, a = p.day(date(2026, 3, 29)), p.day(date(2026, 10, 25))
    assert len(s.hours) == 23 and s.hours[2].start.astimezone(TZ).strftime("%H:%M") == "03:00"
    assert len(a.hours) == 25
    first, second = a.hours[2], a.hours[3]
    assert first.start.astimezone(TZ).strftime("%H:%M%z") == "02:00+0200"
    assert second.start.astimezone(TZ).strftime("%H:%M%z") == "02:00+0100"
    assert second.start - first.start == timedelta(hours=1)
    # the second 02:00 is found by instant
    assert p.hour_at(second.start + timedelta(minutes=30)) is second


def test_best_window_and_dearest_like_the_page() -> None:
    prices = [5, 4, 1, 2, 9, 1, 1, 8]
    d = parse(doc(day("2026-12-18", HOURS24[:8], prices))).day(date(2026, 12, 18))
    w1 = d.best_window(1)
    assert w1.start == d.hours[2].start and w1.average == 1  # first of the ties
    w2 = d.best_window(2)
    assert w2.start == d.hours[5].start and w2.average == 1
    w3 = d.best_window(3, from_index=3)
    assert w3.start == d.hours[5].start and w3.end == d.hours[7].end
    assert d.best_window(3, from_index=6) is None  # not enough hours left
    assert d.dearest_from(5).price == 8 and d.dearest_from(0).price == 9


def test_average_30d_includes_today_only_up_to_today() -> None:
    p = parse(
        doc(
            day("2026-12-17", HOURS24, [0.1] * 24),
            day("2026-12-18", HOURS24, [0.3] * 24),
            day("2026-12-19", HOURS24, [9.0] * 24),
        )
    )
    assert p.average_30d(date(2026, 12, 18)) == pytest.approx(0.2)


def test_mix_shares_and_day_weighting() -> None:
    sources = ["solar", "eolica", "hidraulica", "otras_ren", "nuclear", "gas", "cogen", "bombeo", "importacion"]
    rows = [[0, 0, 0, 0, 100, 0, 0, 0, 0]] * 23 + [[300, 0, 0, 0, 0, 0, 0, 0, 0]]
    rows[5] = None  # an hour without data
    d = parse(doc(day("2026-12-18", HOURS24, mix=rows), mix_sources=sources)).day(date(2026, 12, 18))
    assert d.hours[5].mix is None and d.hours[0].renewable == 0 and d.hours[-1].renewable == 1
    assert d.hours[-1].main_source == "solar"
    # weighted by energy: 22 h x 100 MWh nuclear + 300 MWh solar
    assert d.renewable == pytest.approx(300 / (22 * 100 + 300))


def test_mix_ignored_when_misaligned() -> None:
    d = parse(doc(day("2026-12-18", HOURS24, mix=[[1] * 9] * 3), mix_sources=["solar"] * 9)).day(date(2026, 12, 18))
    assert not d.has_mix


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {"version": 1},
        {"version": 1, "generated": "2026-12-18T10:00:00", "days": []},  # naive timestamp
        doc(),  # no days
        doc({"date": "2026-12-18", "hours": [{"t": "25:00", "p": 0.1}]}),
        doc({"date": "2026-12-18", "hours": [{"t": "00:00", "p": "x"}]}),
    ],
)
def test_format_errors(bad) -> None:
    with pytest.raises(FormatError):
        parse(bad)


def test_newer_version_is_refused() -> None:
    with pytest.raises(UnsupportedVersion) as err:
        parse({**doc(day("2026-12-18", HOURS24)), "version": 2})
    assert err.value.version == 2
