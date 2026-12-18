"""Tests for the PVPCheck config flow, setup and entities, against the real prices.json fixture."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.pvpcheck.const import DOMAIN, URL

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "prices.json").read_text())

# 2026-12-18 12:30 Madrid (11:30 UTC): inside today's data, tomorrow already published in the fixture
NOW = datetime(2026, 12, 18, 11, 30, tzinfo=UTC)


def hour_price(date: str, hh: str) -> float:
    d = next(x for x in FIXTURE["days"] if x["date"] == date)
    return next(h["p"] for h in d["hours"] if h["t"] == hh)


@pytest.fixture
def mock_api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    aioclient_mock.get(URL, json=FIXTURE)
    return aioclient_mock


async def setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="PVPCheck", data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_config_flow(hass: HomeAssistant, mock_api: AiohttpClientMocker) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "PVPCheck"
    await hass.async_block_till_done()
    # only one entry
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "single_instance_allowed"


async def test_config_flow_cannot_connect(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(URL, status=503)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "cannot_connect"}


async def test_config_flow_newer_format(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(URL, json={**FIXTURE, "version": 2})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["errors"] == {"base": "unsupported_version"}


async def test_setup_retries_when_offline(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(URL, status=500)
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_entities(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    entity_registry: er.EntityRegistry,
) -> None:
    freezer.move_to(NOW)
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.LOADED

    price = hass.states.get("sensor.pvpcheck_price")
    assert float(price.state) == pytest.approx(hour_price("2026-12-18", "12:00"))
    assert price.attributes["unit_of_measurement"] == "€/kWh"
    assert len(price.attributes["today"]) == 24 and len(price.attributes["tomorrow"]) == 24
    assert float(hass.states.get("sensor.pvpcheck_next_hour_price").state) == pytest.approx(
        hour_price("2026-12-18", "13:00")
    )
    assert hass.states.get("sensor.pvpcheck_price_level").state in ("cheap", "normal", "expensive")
    assert hass.states.get("binary_sensor.pvpcheck_tomorrow_available").state == "on"

    # windows from now on: start at or after the current hour (11:00 UTC)
    w = hass.states.get("sensor.pvpcheck_cheapest_3h")
    assert datetime.fromisoformat(w.state) >= datetime(2026, 12, 18, 11, 0, tzinfo=UTC)
    assert w.attributes["hours"] == 3

    # generation mix present in the fixture for today
    ren = float(hass.states.get("sensor.pvpcheck_renewable_share").state)
    assert 0 <= ren <= 100
    assert hass.states.get("sensor.pvpcheck_main_source").state in (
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
    # per-source shares are disabled by default
    ent = entity_registry.async_get("sensor.pvpcheck_share_eolica")
    assert ent is not None and ent.disabled_by is er.RegistryEntryDisabler.INTEGRATION

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_hourly_tick_moves_on_without_fetching(
    hass: HomeAssistant, mock_api: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(datetime(2026, 12, 18, 11, 59, 0, tzinfo=UTC))  # 12:59 Madrid
    await setup(hass)
    assert float(hass.states.get("sensor.pvpcheck_price").state) == pytest.approx(hour_price("2026-12-18", "12:00"))
    calls = mock_api.call_count
    freezer.move_to(datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC))  # 13:00 Madrid, well before the next 15-min poll
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.pvpcheck_price").state) == pytest.approx(hour_price("2026-12-18", "13:00"))
    assert mock_api.call_count == calls  # recalculated, not downloaded again


async def test_api_down_makes_entities_unavailable(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to(NOW)
    aioclient_mock.get(URL, json=FIXTURE)
    await setup(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, status=502)
    freezer.tick(16 * 60)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.pvpcheck_price").state == "unavailable"


async def test_entity_ids_do_not_depend_on_language(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    entity_registry: er.EntityRegistry,
) -> None:
    """Names are translated, entity IDs stay the same (README examples and the dashboard rely on them)."""
    freezer.move_to(NOW)
    await hass.config.async_update(language="es")
    entry = await setup(hass)
    ids = {e.entity_id for e in er.async_entries_for_config_entry(entity_registry, entry.entry_id)}
    assert {"sensor.pvpcheck_price", "sensor.pvpcheck_price_level", "binary_sensor.pvpcheck_in_cheapest_3h"} <= ids
    assert all(i.split(".", 1)[1].startswith("pvpcheck_") for i in ids)
    from custom_components.pvpcheck.binary_sensor import BINARY_SENSORS
    from custom_components.pvpcheck.sensor import SENSORS

    assert ids == {f"sensor.pvpcheck_{d.key}" for d in SENSORS} | {
        f"binary_sensor.pvpcheck_{d.key}" for d in BINARY_SENSORS
    }
