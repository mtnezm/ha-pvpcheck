"""Base entity for PVPCheck."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, SITE
from .coordinator import PvpcheckCoordinator


class PvpcheckEntity(CoordinatorEntity[PvpcheckCoordinator]):
    """One service device ("PVPCheck") per config entry."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PvpcheckCoordinator, description: EntityDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="PVPC 2.0TD (península)",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=SITE,
        )
