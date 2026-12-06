"""Explicit firmware mode selection with confirmed readback, never optimistic."""

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SofaConfigEntry
from .const import MODE_NAMES
from .entity import SofaEntity
from .errors import async_translated


async def async_setup_entry(
    hass: HomeAssistant, entry: SofaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([OperationModeSelect(entry)])


class OperationModeSelect(SofaEntity, SelectEntity):
    _attr_translation_key = "operation_mode"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:gesture-tap"
    _attr_options = ["jog", "one_touch"]

    def __init__(self, entry: SofaConfigEntry) -> None:
        super().__init__(entry, "operation_mode")

    @property
    def available(self) -> bool:
        return True

    @property
    def current_option(self) -> str | None:
        mode = self.controller.operation_mode
        return MODE_NAMES[mode] if mode in (0, 1) else None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {"adjustable_sofa_mode_control": True}

    async def async_select_option(self, option: str) -> None:
        await async_translated(self.controller.set_operation_mode(option))
