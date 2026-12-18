"""Builds dashboard/pvpcheck.es.yaml and dashboard/pvpcheck.en.yaml from one template (run after changing it).

Only built-in cards, and the fixed entity IDs of PVPCheck 0.1.1+ (sensor.pvpcheck_<key>).
"""

import re
from pathlib import Path

T = {
    "es": {
        "title": "Precio de la luz",
        "now": "Ahora",
        "today": "Hoy",
        "windows": "Mejores franjas",
        "windows_sub": "Lo que queda de hoy",
        "tomorrow": "Mañana",
        "history": "Evolución",
        "mix": "De dónde viene la electricidad",
        "hour": "Hora",
        "level": "Nivel",
        "renewable": "Renov.",
        "levels": {"cheap": "🟢 barata", "normal": "🟡 normal", "expensive": "🔴 cara"},
        "no_data": "Sin datos.",
        "in_window": "En el mejor bloque de 3 h",
        "price_48h": "Precio, últimas 48 h",
        "ren_48h": "Generación renovable, últimas 48 h",
        "note": "Generación programada (e·sios, PBF): explica parte del precio, que también incluye peajes según el tramo horario.",
        "decimal": ",",
        "names": {
            "price": "Precio ahora",
            "price_level": "Nivel",
            "next_hour_price": "Próxima hora",
            "renewable_share": "Renovable",
            "main_source": "Fuente",
            "cheapest_1h": "Hora más barata",
            "cheapest_2h": "Mejor bloque de 2 h",
            "cheapest_3h": "Mejor bloque de 3 h",
            "most_expensive_hour": "Hora más cara",
            "cheap_hour": "Hora barata",
            "expensive_hour": "Hora cara",
            "today_average": "Media",
            "today_vs_30d": "vs. 30 días",
            "today_min": "Mínimo",
            "today_max": "Máximo",
            "tomorrow_average": "Media de mañana",
            "tomorrow_min": "Mínimo",
            "tomorrow_max": "Máximo",
            "tomorrow_cheapest_1h": "Hora más barata",
            "tomorrow_cheapest_2h": "Mejor bloque de 2 h",
            "tomorrow_cheapest_3h": "Mejor bloque de 3 h",
            "today_average_hist": "Media del día",
            "price_hist": "Precio",
            "renewable_hist": "Renovable",
        },
    },
    "en": {
        "title": "Electricity price",
        "now": "Now",
        "today": "Today",
        "windows": "Best windows",
        "windows_sub": "Rest of today",
        "tomorrow": "Tomorrow",
        "history": "History",
        "mix": "Where the electricity comes from",
        "hour": "Hour",
        "level": "Level",
        "renewable": "Renew.",
        "levels": {"cheap": "🟢 cheap", "normal": "🟡 normal", "expensive": "🔴 expensive"},
        "no_data": "No data.",
        "in_window": "In the best 3 h block",
        "price_48h": "Price, last 48 h",
        "ren_48h": "Renewable share, last 48 h",
        "note": "Scheduled generation (e·sios, PBF): it explains part of the price, which also includes time-band tolls.",
        "decimal": ".",
        "names": {
            "price": "Price now",
            "price_level": "Level",
            "next_hour_price": "Next hour",
            "renewable_share": "Renewable",
            "main_source": "Source",
            "cheapest_1h": "Cheapest hour",
            "cheapest_2h": "Best 2 h block",
            "cheapest_3h": "Best 3 h block",
            "most_expensive_hour": "Most expensive hour",
            "cheap_hour": "Cheap hour",
            "expensive_hour": "Expensive hour",
            "today_average": "Average",
            "today_vs_30d": "vs 30 days",
            "today_min": "Minimum",
            "today_max": "Maximum",
            "tomorrow_average": "Tomorrow's average",
            "tomorrow_min": "Minimum",
            "tomorrow_max": "Maximum",
            "tomorrow_cheapest_1h": "Cheapest hour",
            "tomorrow_cheapest_2h": "Best 2 h block",
            "tomorrow_cheapest_3h": "Best 3 h block",
            "today_average_hist": "Day average",
            "price_hist": "Price",
            "renewable_hist": "Renewable",
        },
    },
}


def table(lang: str, attr: str) -> str:
    """Markdown card content: one row per hour of today/tomorrow, the current hour marked."""
    t = T[lang]
    lv = ", ".join(f"'{k}': '{v}'" for k, v in t["levels"].items())
    dec = t["decimal"]
    # whitespace control: a blank line would end the Markdown table
    return f"""{{%- set hours = state_attr('sensor.pvpcheck_price', '{attr}') or [] %}}
{{%- set lv = {{{lv}}} %}}
{{%- if hours %}}
| {t["hour"]} | €/kWh | {t["level"]} | {t["renewable"]} |
|:--|--:|:--|--:|
{{%- for h in hours %}}
{{%- set s = as_timestamp(h.start) %}}
{{%- set cur = s <= now().timestamp() < as_timestamp(h.end) %}}
| {{{{ '**▶ ' if cur else '' }}}}{{{{ s | timestamp_custom('%H:%M') }}}}{{{{ '**' if cur else '' }}}} | {{{{ ('%.3f' | format(h.price)) | replace('.', '{dec}') }}}} | {{{{ lv[h.level] }}}} | {{{{ (h.renewable | round(0) | int ~ ' %') if h.renewable is not none else '–' }}}} |
{{%- endfor %}}
{{%- else %}}
{t["no_data"]}
{{%- endif %}}"""


def ind(text: str, n: int) -> str:
    pad = " " * n
    return "\n".join(pad + line if line else line for line in text.split("\n"))


def build(lang: str) -> str:
    t = T[lang]
    return name_entities(
        f"""# PVPCheck dashboard ({lang}). Needs PVPCheck 0.1.1 or newer (fixed entity IDs: sensor.pvpcheck_<key>).
# Settings > Dashboards > Add dashboard > New dashboard from scratch, open it, ⋮ > Edit dashboard > ⋮ >
# Raw configuration editor, and paste this file. Generated by dashboard/build.py.
title: PVPCheck
views:
  - title: {t["title"]}
    path: pvpcheck
    icon: mdi:lightning-bolt
    type: sections
    max_columns: 3
    sections:
      - type: grid
        cards:
          - type: heading
            heading: {t["now"]}
            icon: mdi:clock-outline
          - type: tile
            entity: sensor.pvpcheck_price
            vertical: false
            grid_options:
              columns: 12
          - type: tile
            entity: sensor.pvpcheck_price_level
          - type: tile
            entity: sensor.pvpcheck_next_hour_price
          - type: tile
            entity: sensor.pvpcheck_renewable_share
          - type: tile
            entity: sensor.pvpcheck_main_source
          - type: markdown
            text_only: true
            content: "<small>{t["note"]}</small>"

      - type: grid
        cards:
          - type: heading
            heading: {t["windows"]}
            icon: mdi:clock-check-outline
          - type: entities
            title: {t["windows_sub"]}
            entities:
              - entity: sensor.pvpcheck_cheapest_1h
                format: time
              - entity: sensor.pvpcheck_cheapest_2h
                format: time
              - entity: sensor.pvpcheck_cheapest_3h
                format: time
              - entity: sensor.pvpcheck_most_expensive_hour
                format: time
          - type: tile
            entity: binary_sensor.pvpcheck_in_cheapest_3h
            name: {t["in_window"]}
            grid_options:
              columns: 12
          - type: tile
            entity: binary_sensor.pvpcheck_cheap_hour
          - type: tile
            entity: binary_sensor.pvpcheck_expensive_hour

      - type: grid
        cards:
          - type: heading
            heading: {t["today"]}
            icon: mdi:calendar-today
          - type: tile
            entity: sensor.pvpcheck_today_average
          - type: tile
            entity: sensor.pvpcheck_today_vs_30d
          - type: tile
            entity: sensor.pvpcheck_today_min
          - type: tile
            entity: sensor.pvpcheck_today_max
          - type: markdown
            content: |
{ind(table(lang, "today"), 14)}

      - type: grid
        visibility:
          - condition: state
            entity: binary_sensor.pvpcheck_tomorrow_available
            state: "on"
        cards:
          - type: heading
            heading: {t["tomorrow"]}
            icon: mdi:calendar-arrow-right
          - type: tile
            entity: sensor.pvpcheck_tomorrow_average
            grid_options:
              columns: 12
          - type: tile
            entity: sensor.pvpcheck_tomorrow_min
          - type: tile
            entity: sensor.pvpcheck_tomorrow_max
          - type: entities
            entities:
              - entity: sensor.pvpcheck_tomorrow_cheapest_1h
                format: time
              - entity: sensor.pvpcheck_tomorrow_cheapest_2h
                format: time
              - entity: sensor.pvpcheck_tomorrow_cheapest_3h
                format: time
          - type: markdown
            content: |
{ind(table(lang, "tomorrow"), 14)}

      - type: grid
        column_span: 2
        cards:
          - type: heading
            heading: {t["history"]}
            icon: mdi:chart-line
          - type: history-graph
            title: {t["price_48h"]}
            hours_to_show: 48
            entities:
              - entity: sensor.pvpcheck_price
              - entity: sensor.pvpcheck_today_average
            grid_options:
              columns: full
          - type: history-graph
            title: {t["ren_48h"]}
            hours_to_show: 48
            entities:
              - entity: sensor.pvpcheck_renewable_share
            grid_options:
              columns: full
""",
        t["names"],
    )


def name_entities(yaml_text: str, names: dict[str, str]) -> str:
    """Adds `name:` under every `entity: x.pvpcheck_<key>` that has none: short names in the dashboard's language
    instead of "PVPCheck <long entity name>", which tiles cut off."""
    out, lines = [], yaml_text.split("\n")
    in_history = False
    for i, line in enumerate(lines):
        out.append(line)
        if line.strip().startswith("- type:"):
            in_history = "history-graph" in line
        m = re.match(r"^(\s*)(- )?entity: (?:sensor|binary_sensor)\.pvpcheck_(\w+)$", line)
        if not m:
            continue
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        prev = lines[i - 1].strip() if i else ""
        if nxt.startswith("name:") or prev.startswith("- condition:"):  # already named / a visibility condition
            continue
        key = m.group(3) + (
            "_hist" if in_history and m.group(3) in ("price", "today_average", "renewable_share") else ""
        )
        key = {"renewable_share_hist": "renewable_hist"}.get(key, key)
        indent = m.group(1) + ("  " if m.group(2) else "")
        out.append(f"{indent}name: {names[key]}")
    return "\n".join(out)


if __name__ == "__main__":
    here = Path(__file__).parent
    for lang in T:
        (here / f"pvpcheck.{lang}.yaml").write_text(build(lang), encoding="utf-8")
