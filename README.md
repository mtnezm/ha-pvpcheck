# PVPCheck for Home Assistant

Hourly **PVPC** electricity prices for Spain (peninsula, 2.0TD) from [pvpcheck.es](https://pvpcheck.es/): today and
tomorrow, cheap and expensive hours, the cheapest blocks of 1 to 3 hours, and **where each hour's electricity comes
from** (solar, wind, hydro, nuclear, gas…). No account, token or setup fields.

[![Open your Home Assistant instance and start setting up PVPCheck.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pvpcheck)

> En español: más abajo, [PVPCheck en Home Assistant](#en-español).

## What it adds

Home Assistant already has a built-in [PVPC integration](https://www.home-assistant.io/integrations/pvpc_hourly_pricing/)
for the price itself. PVPCheck adds what pvpcheck.es computes on top of it, so automations can use it directly:

- **Price level** of the current hour against its own day: the cheapest third of the day's hours is *cheap*, the
  dearest third *expensive*.
- **Best windows**: the cheapest 1, 2 and 3 consecutive hours left today, and for tomorrow once published (~20:30).
- **Generation mix**: renewable share and main source of the current hour, from Red Eléctrica's day-ahead scheduled
  generation (the schedule that came out of the same market as the price).
- **30-day context**: today's average against the last 30 days.

The levels, windows and averages follow the same rules as the website, so Home Assistant and pvpcheck.es always agree.

## Installation

PVPCheck is a custom integration.

- **Home Assistant 2026.11 or newer (Marketplace):** Settings → Marketplace → ⋮ → *Custom repositories* → add
  `https://github.com/mtnezm/ha-pvpcheck` as an *Integration*, then download **PVPCheck**.
- **Older versions with HACS:** HACS → ⋮ → *Custom repositories*, same URL and type.
- **By hand:** copy `custom_components/pvpcheck` into your configuration folder's `custom_components/` and restart.

Then Settings → Devices & services → *Add integration* → **PVPCheck** (or use the button above). There is nothing to
fill in. It needs Home Assistant 2026.3 or newer.

## Entities

All entities belong to one service device, *PVPCheck*. Their names follow your language (English or Spanish), but
their **entity IDs are fixed**, `sensor.pvpcheck_<key>` and `binary_sensor.pvpcheck_<key>` (keys below), so the
examples and the dashboard here work on any installation. Times are real instants (shown in your time zone); hours are
Spanish peninsula hours, including the 23- and 25-hour days of the clock changes.

### Sensors

| Entity (key) | State | Attributes |
|---|---|---|
| Price (`price`) | Current hour's PVPC price, €/kWh | `start`; `today` and `tomorrow`: every hour with `start`, `end`, `price`, `level`, `renewable` (for charts; not recorded) |
| Next hour price (`next_hour_price`) | €/kWh | |
| Price level (`price_level`) | `cheap` / `normal` / `expensive` | |
| Today average / minimum / maximum (`today_average`, `today_min`, `today_max`) | €/kWh | min/max: `start` |
| Tomorrow average / minimum / maximum (`tomorrow_average`, `tomorrow_min`, `tomorrow_max`) | €/kWh, unknown until published | min/max: `start` |
| 30-day average (`average_30d`) | Mean of the daily averages, up to and including today, €/kWh | |
| Today vs 30-day average (`today_vs_30d`) | % above (+) or below (−) | |
| Cheapest hour / 2 h / 3 h left today (`cheapest_1h`, `cheapest_2h`, `cheapest_3h`) | Start of the block, from the current hour on | `end`, `hours`, `average_price` |
| Most expensive hour left today (`most_expensive_hour`) | Start | `end`, `price` |
| Tomorrow cheapest hour / 2 h / 3 h (`tomorrow_cheapest_1h`, `…_2h`, `…_3h`) | Start | `end`, `hours`, `average_price` |
| Renewable share (`renewable_share`) | % of the current hour's scheduled generation | `today_average`, `tomorrow_average` |
| Main source (`main_source`) | `solar`, `eolica` (wind), `hidraulica` (hydro), `otras_ren`, `nuclear`, `gas` (combined cycle), `cogen`, `bombeo` (pumped storage), `importacion` | `shares`: % per source |
| Solar / Wind / … share (`share_solar`, `share_eolica`, …) | % per source (9 sensors, **disabled by default**) | |
| Data generated (`last_update`) | When pvpcheck.es last refreshed its data (diagnostic) | |

### Binary sensors

| Entity (key) | On when |
|---|---|
| Cheap hour (`cheap_hour`) | The current hour is *cheap* |
| Expensive hour (`expensive_hour`) | The current hour is *expensive* |
| In today's cheapest hour / 2 h / 3 h (`in_cheapest_1h`, `…_2h`, `…_3h`) | Now is inside the day's cheapest block of that length. Unlike the "left today" sensors, this block is fixed for the whole day, so the sensor turns on once and off once. Attributes: `start`, `end`, `average_price` |
| Tomorrow's prices available (`tomorrow_available`) | Tomorrow's prices are published |

### Examples

Run the dishwasher in the cheapest 3 hours of the day:

```yaml
automation:
  - alias: "Dishwasher in the cheapest 3 h"
    triggers:
      - trigger: state
        entity_id: binary_sensor.pvpcheck_in_cheapest_3h
        to: "on"
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.dishwasher
```

Charge the car only in cheap hours with mostly renewable generation:

```yaml
automation:
  - alias: "Charge when cheap and green"
    triggers:
      - trigger: time_pattern
        minutes: 1
    conditions:
      - condition: state
        entity_id: binary_sensor.pvpcheck_cheap_hour
        state: "on"
      - condition: numeric_state
        entity_id: sensor.pvpcheck_renewable_share
        above: 60
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.car_charger
```

### Dashboard

![PVPCheck dashboard](docs/dashboard.png)

A ready-made dashboard with Home Assistant's own cards (no extra downloads): the current price, level, renewable share
and main source; the best windows left today; today's figures with an hour-by-hour table (level and renewable share,
current hour marked); tomorrow's, shown once published; and 48-hour history graphs.

1. Settings → Dashboards → *Add dashboard* → *New dashboard from scratch*, and open it.
2. ✏️ (*Edit dashboard*) → ⋮ → *Raw configuration editor*.
3. Replace everything with [`dashboard/pvpcheck.es.yaml`](dashboard/pvpcheck.es.yaml) (Spanish) or
   [`dashboard/pvpcheck.en.yaml`](dashboard/pvpcheck.en.yaml) (English), and save.

### Upgrading from 0.1.0

0.1.0 named entity IDs after your language (e.g. `sensor.pvpcheck_precio` on a Spanish installation). 0.1.1 uses the
fixed IDs above for new installations, but Home Assistant keeps the IDs of entities it already has. To switch to the
fixed IDs (needed for the dashboard and the examples), delete the PVPCheck integration and add it again: there is
nothing to configure, only the history of the old entity IDs stays behind. Or rename the entities you use.

## How it works

- Reads `https://pvpcheck.es/prices.json` every 15 minutes, and recalculates every entity at the start of each hour
  (no request). pvpcheck.es itself refreshes from Red Eléctrica every 30 minutes. Nothing about you or your home is
  sent: just the request, with a `User-Agent` naming this integration and its version.
- Prices: PVPC 2.0TD peninsula, hourly, from Red Eléctrica's public API (apidatos), €/kWh.
- Generation mix: Red Eléctrica e·sios, "Generación programada PBF" per technology, peninsula. It is the day-ahead
  schedule, not the actual output, and it explains part of the price, not which plant set it: PVPC also includes
  tolls and charges that depend on the time band, so a peak hour with plenty of renewables can still be expensive.
- If pvpcheck.es can't be reached, the entities become unavailable until the next successful update.
- If pvpcheck.es moves to a newer data format, the integration says so (update it) instead of showing wrong values.

## Development

```sh
pip install -r requirements_test.txt   # pytest-homeassistant, pinned to the Home Assistant version tested
pytest
```

`custom_components/pvpcheck/logic.py` has no Home Assistant imports: it parses `prices.json` and implements the
website's rules (levels, windows, 30-day average, DST days).

`prices.json` (format version 1):

```jsonc
{
  "version": 1,                              // format version; absent in older files (= 1)
  "generated": "2026-12-18T21:08:24+01:00",  // when pvpcheck.es wrote it
  "mix_sources": ["solar", "eolica", "hidraulica", "otras_ren", "nuclear", "gas", "cogen", "bombeo", "importacion"],
  "days": [                                  // 30 days up to today, + tomorrow once published
    {
      "date": "2026-12-18",                  // Europe/Madrid day
      "hours": [{"t": "00:00", "p": 0.21322}, ...],  // 23/24/25 hours in time order; p = €/kWh
      "mix": [[1234, 5678, ...], ...]        // optional (today/tomorrow): MWh per source per hour, or null
    }
  ]
}
```

pvpcheck.es only adds fields within a version; anything else gets a new version, and a release of this integration
that understands it comes first.

Rules for changes:

- **Entity IDs are part of the interface.** They come from the description keys in `sensor.py` and `binary_sensor.py`
  (`sensor.pvpcheck_<key>`): renaming a key breaks users' automations and dashboards. Add new keys instead.
- **`dashboard/*.yaml` are generated:** edit `dashboard/build.py` and run it (a test fails if they're out of date).
- **Tests run against one Home Assistant release**, pinned in `requirements_test.txt`. Dependabot proposes each new one;
  merge it when CI passes.

## En español

**PVPCheck en Home Assistant**: el precio de la luz PVPC (península) hora a hora de [pvpcheck.es](https://pvpcheck.es/),
para hoy y mañana, con el nivel de cada hora (barata, normal, cara), los bloques de 1, 2 y 3 horas más baratos, y la
generación renovable y la fuente principal de cada hora. Sin cuenta ni token.

- **Panel:** copia [`dashboard/pvpcheck.es.yaml`](dashboard/pvpcheck.es.yaml) en un panel nuevo (Ajustes → Paneles →
  Añadir panel → Nuevo panel desde cero → ✏️ → ⋮ → Editor de configuración en bruto).
- **Desde la 0.1.0:** los ID de entidad ahora son fijos (`sensor.pvpcheck_price`…) en cualquier idioma. Si instalaste
  la 0.1.0 con Home Assistant en español, borra la integración y vuelve a añadirla para tenerlos.
- **Instalación:** Ajustes → Marketplace (Home Assistant 2026.11 o posterior) o HACS → *Repositorios personalizados* →
  `https://github.com/mtnezm/ha-pvpcheck`, tipo *Integración*. Después, Ajustes → Dispositivos y servicios → Añadir
  integración → **PVPCheck**. No hay nada que rellenar.
- Las entidades y sus estados están traducidos al español.
- Las reglas son las mismas que las de la web: las horas baratas y caras son el tercio más barato y el más caro de
  cada día, y la media de 30 días incluye el día de hoy.
- La generación es la programada el día anterior (e·sios, PBF), no la producción real. Explica una parte del precio:
  el PVPC también incluye peajes y cargos que cambian según el tramo horario.

## License

[MIT](LICENSE)
