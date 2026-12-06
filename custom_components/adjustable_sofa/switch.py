"""Local motion permission and persistent direction mapping; no sofa settings writes."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SofaConfigEntry
from .const import CONF_REVERSE_DIRECTIONS, MODE_NAMES
from .entity import SofaEntity
from .errors import async_translated


async def async_setup_entry(
    hass: HomeAssistant, entry: SofaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([MotionSwitch(entry), ReverseDirectionsSwitch(entry)])


class MotionSwitch(SofaEntity, SwitchEntity):
    _attr_translation_key = "enable_motion"
    _attr_icon = "mdi:bluetooth-connect"

    def __init__(self, entry: SofaConfigEntry) -> None:
        super().__init__(entry, "enable_motion")
        self._holds = entry.runtime_data.holds
        self._calibration = entry.runtime_data.calibration
        self._seats = entry.runtime_data.seats

    @property
    def is_on(self) -> bool:
        return self.controller.motion_enabled

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        mode = self.controller.operation_mode
        return {
            "adjustable_sofa_motion_control": True,
            "section_count": self.controller.count,
            "connection_state": self.controller.connection_state,
            "seat_layout": [{"section": seat.section, "name": seat.name} for seat in self._seats],
            "operation_mode": MODE_NAMES.get(mode) if mode is not None else None,
            "hold_active": self._holds.active,
            "calibration_active": self._calibration.active,
            "calibration_error": self._calibration.last_error,
            "motion_busy": self.controller.moving or self.controller.group_running,
            "positions": self.controller.positions.dump(),
            "hold_error": self._holds.last_error,
        }

    async def async_turn_on(self, **kwargs) -> None:
        await async_translated(self.controller.connect())

    async def async_turn_off(self, **kwargs) -> None:
        await async_translated(self.controller.disconnect())


class ReverseDirectionsSwitch(SofaEntity, SwitchEntity):
    """Persist the user's mapping in this entry's options, independent of the sofa."""

    _attr_translation_key = "reverse_directions"
    _attr_icon = "mdi:swap-horizontal"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: SofaConfigEntry) -> None:
        super().__init__(entry, CONF_REVERSE_DIRECTIONS)
        self._entry = entry

    @property
    def is_on(self) -> bool:
        return self.controller.reverse_directions

    async def _set(self, reverse: bool) -> None:
        await async_translated(self.controller.set_reverse_directions(reverse))
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, CONF_REVERSE_DIRECTIONS: reverse}
        )

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)
