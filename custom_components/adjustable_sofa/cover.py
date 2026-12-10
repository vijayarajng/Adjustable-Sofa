"""Native HA covers backed by the existing Jog travel-time estimates."""

from typing import Any

from homeassistant.components.cover import ATTR_POSITION, CoverEntity, CoverEntityFeature
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SofaConfigEntry
from .entity import SofaEntity
from .errors import async_translated
from .favorites import favorites_from_options

# Admission belongs to the controller; HA must not queue Stop behind a target.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: SofaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    controller = entry.runtime_data.controller
    added: set[str] = set()

    @callback
    def add_calibrated_seats() -> None:
        entities: list[CoverEntity] = []
        for seat in entry.runtime_data.seats:
            if seat.section not in added and controller.positions.seat(seat.section).calibrated:
                added.add(seat.section)
                entities.append(SeatCover(entry, seat.section, seat.name))
        if (
            controller.count > 1
            and "all" not in added
            and all(seat.calibrated for seat in controller.positions.seats.values())
        ):
            added.add("all")
            entities.append(AllSeatsCover(entry))
        if entities:
            async_add_entities(entities)

    entry.async_on_unload(controller.add_listener(add_calibrated_seats))
    add_calibrated_seats()


class _FavoritesMixin(Entity):
    """Expose native favorite positions, and refresh when the registry changes them."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._registry_updated)
        )

    @callback
    def _registry_updated(self, event: Event) -> None:
        # Covers the service and the more-info dialog, which both write the registry.
        if event.data.get("entity_id") == self.entity_id:
            self.async_write_ha_state()

    def _favorite_attributes(self) -> dict[str, object]:
        entry = er.async_get(self.hass).async_get(self.entity_id)
        favorites = favorites_from_options(entry.options) if entry is not None else None
        return {"favorite_positions": list(favorites) if favorites else None}


class SeatCover(_FavoritesMixin, SofaEntity, CoverEntity):
    _attr_icon = "mdi:sofa"
    _attr_translation_key = "seat"
    _attr_assumed_state = True
    _attr_supported_features = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.SET_POSITION
        | CoverEntityFeature.STOP
    )

    def __init__(self, entry: SofaConfigEntry, section: str, name: str) -> None:
        super().__init__(entry, f"section_{section}_cover")
        self._section = section
        self._attr_translation_placeholders = {"name": name}

    @property
    def available(self) -> bool:
        return self.controller.positions.seat(self._section).calibrated

    @property
    def current_cover_position(self) -> int | None:
        # Expose last/live estimate whenever present so HomeKit keeps a numeric Current
        # during endpoint runs and after soft failures. Intermediate set_position still
        # requires tracking inside the planner.
        seat = self.controller.positions.seat(self._section)
        return round(seat.percent) if seat.percent is not None else None

    @property
    def is_closed(self) -> bool | None:
        seat = self.controller.positions.seat(self._section)
        return seat.percent == 0 if seat.state == "tracking" and seat.percent is not None else None

    def _moving_direction(self, direction: str) -> bool:
        return self.controller.section_commanded_direction(self._section) == direction

    @property
    def is_opening(self) -> bool:
        return self._moving_direction("extend")

    @property
    def is_closing(self) -> bool:
        return self._moving_direction("retract")

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {
            "section": self._section,
            "stop_scope": "sofa",
            "connection_state": self.controller.connection_state,
            **self.controller.positions.seat(self._section).attributes(),
            **self._favorite_attributes(),
        }

    async def async_open_cover(self, **kwargs: Any) -> None:
        await async_translated(self.controller.cover_to_position(self._section, 100))

    async def async_close_cover(self, **kwargs: Any) -> None:
        await async_translated(self.controller.cover_to_position(self._section, 0))

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        await async_translated(
            self.controller.cover_to_position(self._section, kwargs[ATTR_POSITION])
        )

    async def async_stop_cover(self, **kwargs: Any) -> None:
        await async_translated(self.controller.stop())


class AllSeatsCover(_FavoritesMixin, SofaEntity, CoverEntity):
    """One shared target for the sofa, not an HA group of independent requests."""

    _attr_icon = "mdi:sofa"
    _attr_translation_key = "all_seats"
    _attr_assumed_state = True
    _attr_supported_features = (
        CoverEntityFeature.OPEN
        | CoverEntityFeature.CLOSE
        | CoverEntityFeature.SET_POSITION
        | CoverEntityFeature.STOP
    )

    def __init__(self, entry: SofaConfigEntry) -> None:
        super().__init__(entry, "all_seats_cover")

    @property
    def available(self) -> bool:
        return all(seat.calibrated for seat in self.controller.positions.seats.values())

    def _reported_positions(self) -> list[float] | None:
        """Numeric percents for HomeKit Current, including live endpoint estimates."""
        positions = []
        for seat in self.controller.positions.seats.values():
            if not seat.calibrated or seat.percent is None:
                return None
            positions.append(seat.percent)
        return positions

    def _tracking_positions(self) -> list[float] | None:
        positions = []
        for seat in self.controller.positions.seats.values():
            if not seat.calibrated or seat.state != "tracking" or seat.percent is None:
                return None
            positions.append(seat.percent)
        return positions

    @property
    def current_cover_position(self) -> int | None:
        positions = self._reported_positions()
        return round(sum(positions) / len(positions)) if positions else None

    @property
    def is_closed(self) -> bool | None:
        positions = self._tracking_positions()
        return all(position == 0 for position in positions) if positions else None

    @property
    def is_opening(self) -> bool:
        return (
            self.controller.group_running
            and self.controller.group_batch_direction == "extend"
        )

    @property
    def is_closing(self) -> bool:
        return (
            self.controller.group_running
            and self.controller.group_batch_direction == "retract"
        )

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {
            "estimated": True,
            "position_aggregation": "mean",
            "positions": self.controller.positions.dump(),
            "target_position": self.controller.group_target_position,
            "stop_scope": "sofa",
            "connection_state": self.controller.connection_state,
            **self._favorite_attributes(),
        }

    async def async_open_cover(self, **kwargs: Any) -> None:
        await async_translated(self.controller.cover_all_to_position(100))

    async def async_close_cover(self, **kwargs: Any) -> None:
        await async_translated(self.controller.cover_all_to_position(0))

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        await async_translated(self.controller.cover_all_to_position(kwargs[ATTR_POSITION]))

    async def async_stop_cover(self, **kwargs: Any) -> None:
        await async_translated(self.controller.stop())
