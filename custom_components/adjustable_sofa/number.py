"""Per-seat estimated opening sliders and local travel-time calibration."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SofaConfigEntry
from .entity import SofaEntity
from .errors import async_translated
from .position import MAX_ENDPOINT_BUFFER_SECONDS, MAX_TRAVEL_SECONDS


async def async_setup_entry(
    hass: HomeAssistant, entry: SofaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    entities: list[NumberEntity] = []
    for seat in entry.runtime_data.seats:
        for kind in (
            "position",
            "opening_seconds",
            "closing_seconds",
            "opening_buffer_seconds",
            "closing_buffer_seconds",
        ):
            entities.append(SeatNumber(entry, seat.section, seat.name, kind))
    async_add_entities(entities)


class SeatNumber(SofaEntity, NumberEntity):
    _attr_icon = "mdi:sofa"

    def __init__(self, entry: SofaConfigEntry, section: str, name: str, kind: str) -> None:
        super().__init__(entry, f"section_{section}_{kind}")
        self._section, self._kind = section, kind
        self._attr_translation_key = kind
        self._attr_translation_placeholders = {"name": name}
        if kind == "position":
            self._attr_native_min_value = 0
            self._attr_native_max_value = 100
            self._attr_native_step = 1
            self._attr_native_unit_of_measurement = "%"
            self._attr_mode = NumberMode.SLIDER
        else:
            is_buffer = "buffer" in kind
            self._attr_native_min_value = 0 if is_buffer else 1
            self._attr_native_max_value = (
                MAX_ENDPOINT_BUFFER_SECONDS if is_buffer else MAX_TRAVEL_SECONDS
            )
            self._attr_native_step = 0.1
            self._attr_native_unit_of_measurement = "s"
            self._attr_mode = NumberMode.BOX
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self) -> bool:
        if self._kind != "position":
            return (
                not self.controller.moving
                and not self.controller.group_running
                and not self.controller.hold_reserved
                and not self.controller.calibration_reserved
            )
        return (
            self.controller.motion_enabled
            and self.controller.operation_mode == 0
            and not self.controller.moving
            and not self.controller.group_running
            and not self.controller.hold_reserved
            and not self.controller.calibration_reserved
            and self.controller.positions.seat(self._section).state == "tracking"
        )

    @property
    def native_value(self) -> float | None:
        seat = self.controller.positions.seat(self._section)
        if self._kind == "position":
            return (
                round(seat.percent, 1)
                if seat.state == "tracking" and seat.percent is not None
                else None
            )
        return {
            "opening_seconds": seat.opening,
            "closing_seconds": seat.closing,
            "opening_buffer_seconds": seat.opening_buffer,
            "closing_buffer_seconds": seat.closing_buffer,
        }[self._kind]

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {
            "section": self._section,
            **self.controller.positions.seat(self._section).attributes(),
        }

    async def async_set_native_value(self, value: float) -> None:
        async def invoke() -> None:
            if self._kind == "position":
                await self.controller.move_to_position(self._section, value)
            elif "buffer" in self._kind:
                seat = self.controller.positions.seat(self._section)
                self.controller.configure_endpoint_buffers(
                    self._section,
                    value if self._kind == "opening_buffer_seconds" else seat.opening_buffer,
                    value if self._kind == "closing_buffer_seconds" else seat.closing_buffer,
                )
            else:
                seat = self.controller.positions.seat(self._section)
                self.controller.configure_position(
                    self._section,
                    value if self._kind == "opening_seconds" else seat.opening,
                    value if self._kind == "closing_seconds" else seat.closing,
                )

        await async_translated(invoke())
