"""Connection and last requested operation mode, with no invented positions."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SofaConfigEntry
from .const import MODE_NAMES
from .entity import SofaEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SofaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SofaSensor(entry, "connection"), SofaSensor(entry, "operation_mode")])


class SofaSensor(SofaEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(self, entry: SofaConfigEntry, key: str) -> None:
        super().__init__(entry, key)
        self._key = key
        self._attr_translation_key = key
        self._attr_options = (
            ["disconnected", "connecting", "connected"]
            if key == "connection"
            else list(MODE_NAMES.values())
        )

    @property
    def native_value(self) -> str | None:
        return (
            self.controller.connection_state
            if self._key == "connection"
            else MODE_NAMES.get(self.controller.operation_mode)
            if self.controller.operation_mode is not None
            else None
        )
