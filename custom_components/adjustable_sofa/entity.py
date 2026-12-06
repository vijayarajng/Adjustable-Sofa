"""Shared device identity and push updates; all identifiers belong to our domain."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from . import SofaConfigEntry
from .const import DOMAIN


class SofaEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: SofaConfigEntry, key: str) -> None:
        self.controller = entry.runtime_data.controller
        self._attr_unique_id = f"{DOMAIN}_{self.controller.address}_{key}"
        # Do not share Bluetooth registry connections with another integration's device.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.controller.address)},
            name=entry.runtime_data.name,
            manufacturer="GS",
            model=f"Standard SF sofa ({self.controller.count} sections)",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.controller.add_listener(self.async_write_ha_state))
