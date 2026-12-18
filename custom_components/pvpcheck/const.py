"""Constants for PVPCheck."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "pvpcheck"
NAME: Final = "PVPCheck"
URL: Final = "https://pvpcheck.es/prices.json"
SITE: Final = "https://pvpcheck.es/"

# pvpcheck.es refreshes prices.json every 30 min (tomorrow's prices appear ~20:30); every entity is also
# recalculated on the hour, without a request, since "now" moves on.
SCAN_INTERVAL: Final = timedelta(minutes=15)
TIMEOUT: Final = 20  # seconds
