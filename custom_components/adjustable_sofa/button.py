"""Read status, disconnect, neutral Stop and short section movement buttons."""

from collections.abc import Awaitable, Callable

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SofaConfigEntry
from .entity import SofaEntity
from .errors import async_translated


async def async_setup_entry(
    hass: HomeAssistant, entry: SofaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    controller = entry.runtime_data.controller
    entities: list[ButtonEntity] = [
        SofaButton(entry, "read_status", controller.read_status),
        SofaButton(entry, "disconnect", controller.disconnect),
        SofaButton(entry, "stop", controller.stop),
    ]
    for section in (*map(str, range(1, controller.count + 1)), "all"):
        for direction in ("extend", "retract"):
            entities.append(MoveButton(entry, section, direction))
    for seat in entry.runtime_data.seats:
        entities.append(
            PositionButton(
                entry,
                f"section_{seat.section}_reference",
                lambda section=seat.section: controller.reference_position(section),
                seat.name,
            )
        )
    entities.extend(
        [
            PositionButton(entry, "confirm_positions", controller.confirm_positions),
            PositionButton(entry, "invalidate_positions", controller.invalidate_positions),
        ]
    )
    async_add_entities(entities)


class SofaButton(SofaEntity, ButtonEntity):
    _attr_icon = "mdi:bluetooth-connect"

    def __init__(
        self, entry: SofaConfigEntry, key: str, operation: Callable[[], Awaitable[None]]
    ) -> None:
        super().__init__(entry, key)
        self._key, self._operation = key, operation
        self._attr_translation_key = key
        if key == "read_status":
            self._attr_entity_registry_visible_default = False
        if key == "stop":
            self._attr_icon = "mdi:stop"
        else:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return (
            (self.controller.verified and self.controller.operation_mode == 0)
            if self._key == "stop"
            else True
        )

    async def async_press(self) -> None:
        await async_translated(self._operation())


class MoveButton(SofaEntity, ButtonEntity):
    _attr_icon = "mdi:sofa"

    def __init__(self, entry: SofaConfigEntry, section: str, direction: str) -> None:
        super().__init__(entry, f"section_{section}_{direction}")
        self._section, self._direction = section, direction
        self._attr_translation_key = f"all_{direction}" if section == "all" else direction
        if section != "all":
            self._attr_translation_placeholders = {"section": section}
            seat = next(seat for seat in entry.runtime_data.seats if seat.section == section)
            if seat.name != f"Seat {section}":
                self._attr_translation_key = f"seat_{direction}"
                self._attr_translation_placeholders = {"name": seat.name}

    @property
    def available(self) -> bool:
        return self.controller.motion_enabled

    async def async_press(self) -> None:
        await async_translated(self.controller.press(self._section, self._direction))


class PositionButton(SofaEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:sofa"

    def __init__(
        self,
        entry: SofaConfigEntry,
        key: str,
        operation: Callable[[], None],
        name: str | None = None,
    ) -> None:
        super().__init__(entry, key)
        self._operation = operation
        self._attr_translation_key = "position_reference" if name is not None else key
        if name is not None:
            self._attr_translation_placeholders = {"name": name}

    async def async_press(self) -> None:
        async def invoke() -> None:
            self._operation()

        await async_translated(invoke())
