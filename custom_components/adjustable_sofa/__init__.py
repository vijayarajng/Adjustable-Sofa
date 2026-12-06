"""Adjustable Sofa: independent local GS standard-SF controls."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import (
    CONF_ADDRESS,
    CONF_DEVICE_ID,
    CONF_NAME,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import Event, HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ConfigEntryError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util.yaml import dump as yaml_dump

from .calibration import CalibrationManager
from .const import (
    CONF_REVERSE_DIRECTIONS,
    CONF_SECTION_COUNT,
    DOMAIN,
    MAX_HOLD_SECONDS,
    TAP_SECONDS,
)
from .controller import SofaController
from .dashboard import build_dashboard
from .errors import SofaError, async_translated
from .favorites import (
    DEFAULT_FAVORITE_POSITIONS,
    cover_options_with_favorites,
    favorites_from_options,
    normalize_favorites,
)
from .holds import HoldManager
from .layout import Seat, seat_layout
from .selection import selection_schema
from .transport import address_in_use, connector

PLATFORMS = (
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.COVER,
)
SERVICES = (
    "connect",
    "disconnect",
    "read_status",
    "move",
    "press",
    "stop",
    "set_operation_mode",
    "configure_position",
    "configure_endpoint_buffers",
    "set_position_reference",
    "confirm_positions",
    "invalidate_positions",
    "set_position",
    "get_dashboard_yaml",
    "set_favorite_positions",
)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass(slots=True)
class SofaRuntime:
    controller: SofaController
    name: str
    holds: HoldManager
    calibration: CalibrationManager
    seats: tuple[Seat, ...]
    position_store: Store[dict[str, object]]


type SofaConfigEntry = ConfigEntry[SofaRuntime]


def _runtime(hass: HomeAssistant, device_id: str) -> SofaRuntime:
    device = dr.async_get(hass).async_get(device_id)
    if device is not None:
        for entry in hass.config_entries.async_entries(DOMAIN):
            if (
                entry.entry_id in device.config_entries
                and entry.state is ConfigEntryState.LOADED
                and hasattr(entry, "runtime_data")
                and isinstance(entry.runtime_data, SofaRuntime)
            ):
                return entry.runtime_data
    raise SofaError("device")


def _controller(hass: HomeAssistant, device_id: str) -> SofaController:
    return _runtime(hass, device_id).controller


def device_entities(hass: HomeAssistant, runtime: SofaRuntime) -> dict[str, Any]:
    """Registered entity IDs the dashboards need.

    Covers only exist once a seat is calibrated, so absent covers are omitted.
    """
    registry = er.async_get(hass)
    address = runtime.controller.address

    def lookup(domain: str, key: str) -> str | None:
        return registry.async_get_entity_id(domain, DOMAIN, f"{DOMAIN}_{address}_{key}")

    seats = []
    for seat in runtime.seats:
        entity_id = lookup("cover", f"section_{seat.section}_cover")
        if entity_id is not None:
            seats.append(
                {
                    "section": seat.section,
                    "name": seat.name,
                    "position": seat.position,
                    "entity_id": entity_id,
                }
            )
    return {
        "motion_entity": lookup("switch", "enable_motion"),
        "all_seats_entity": lookup("cover", "all_seats_cover"),
        "seats": seats,
    }


def cover_favorites(hass: HomeAssistant, entity_id: str) -> tuple[int | float, ...] | None:
    """A cover's native favorite positions from the entity registry, if stored."""
    entry = er.async_get(hass).async_get(entity_id)
    return favorites_from_options(entry.options) if entry is not None else None


def _positions_list(value: object) -> list[int]:
    """Accept '0, 25, 75, 100' from the action form or a YAML list."""
    if isinstance(value, str):
        items: list[object] = list(value.split(","))
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise vol.Invalid("Positions must be whole percentages from 0 to 100.")
    try:
        return list(normalize_favorites(item for item in items if str(item).strip() != ""))
    except ValueError as err:
        raise vol.Invalid(str(err)) from err


def _duration(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise vol.Invalid("Duration must be seconds")
    try:
        seconds = float(value)
    except ValueError as err:
        raise vol.Invalid("Duration must be seconds") from err
    if not isfinite(seconds) or not 0.1 <= seconds <= MAX_HOLD_SECONDS:
        raise vol.Invalid("Duration must be 0.1–10 seconds")
    return seconds


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "move"):
        return

    async def handle(call: ServiceCall) -> None:
        async def invoke() -> None:
            controller = _controller(hass, call.data[CONF_DEVICE_ID])
            if call.context.user_id is not None:
                user = await hass.auth.async_get_user(call.context.user_id)
                entity_id = er.async_get(hass).async_get_entity_id(
                    "switch", DOMAIN, f"{DOMAIN}_{controller.address}_enable_motion"
                )
                if (
                    user is None
                    or entity_id is None
                    or not user.permissions.check_entity(entity_id, POLICY_CONTROL)
                ):
                    raise SofaError("unauthorized")
            if call.service == "connect":
                await controller.connect()
            elif call.service == "disconnect":
                await controller.disconnect()
            elif call.service == "read_status":
                await controller.read_status()
            elif call.service == "stop":
                await controller.stop()
            elif call.service == "press":
                await controller.press(call.data["section"], call.data["direction"])
            elif call.service == "set_position":
                await controller.move_to_position(call.data["section"], call.data["position"])
            elif call.service == "configure_position":
                controller.configure_position(
                    call.data["section"], call.data["opening_seconds"], call.data["closing_seconds"]
                )
            elif call.service == "configure_endpoint_buffers":
                controller.configure_endpoint_buffers(
                    call.data["section"],
                    call.data["opening_buffer_seconds"],
                    call.data["closing_buffer_seconds"],
                )
            elif call.service == "set_position_reference":
                controller.reference_position(call.data["section"])
            elif call.service == "confirm_positions":
                controller.confirm_positions()
            elif call.service == "invalidate_positions":
                controller.invalidate_positions()
            elif call.service == "set_operation_mode":
                await controller.set_operation_mode(call.data["mode"])
            else:
                await controller.move(
                    call.data["section"], call.data["direction"], call.data["duration"]
                )

        await async_translated(invoke())

    target = {vol.Required(CONF_DEVICE_ID): cv.string}
    for name in (
        "connect",
        "disconnect",
        "read_status",
        "stop",
        "confirm_positions",
        "invalidate_positions",
    ):
        hass.services.async_register(DOMAIN, name, handle, schema=vol.Schema(target))
    hass.services.async_register(
        DOMAIN,
        "set_operation_mode",
        handle,
        schema=vol.Schema(
            {
                **target,
                vol.Required("mode"): vol.In(["jog", "one_touch"]),
            }
        ),
    )
    from .position import endpoint_buffer_seconds, target_percent, travel_seconds

    def position_value(validator):
        def validate(value):
            try:
                return validator(value)
            except SofaError as err:
                raise vol.Invalid(str(err)) from err

        return validate

    seat_target = {**target, vol.Required("section"): vol.In(["1", "2", "3", "4"])}
    for service, fields in (
        ("set_position_reference", {}),
        ("set_position", {vol.Required("position"): position_value(target_percent)}),
        (
            "configure_position",
            {
                vol.Required("opening_seconds"): position_value(travel_seconds),
                vol.Required("closing_seconds"): position_value(travel_seconds),
            },
        ),
        (
            "configure_endpoint_buffers",
            {
                vol.Required("opening_buffer_seconds"): position_value(endpoint_buffer_seconds),
                vol.Required("closing_buffer_seconds"): position_value(endpoint_buffer_seconds),
            },
        ),
    ):
        hass.services.async_register(
            DOMAIN, service, handle, schema=vol.Schema({**seat_target, **fields})
        )
    direction_fields = {
        **target,
        vol.Required("section"): selection_schema,
        vol.Required("direction"): vol.In(["extend", "retract"]),
    }
    hass.services.async_register(DOMAIN, "press", handle, schema=vol.Schema(direction_fields))
    hass.services.async_register(
        DOMAIN,
        "move",
        handle,
        schema=vol.Schema(
            {
                **direction_fields,
                vol.Optional("duration", default=TAP_SECONDS): _duration,
            }
        ),
    )

    async def handle_dashboard(call: ServiceCall) -> dict[str, Any]:
        async def build() -> dict[str, Any]:
            runtime = _runtime(hass, call.data[CONF_DEVICE_ID])
            entities = device_entities(hass, runtime)
            if call.context.user_id is not None:
                user = await hass.auth.async_get_user(call.context.user_id)
                motion = entities["motion_entity"]
                if (
                    user is None
                    or motion is None
                    or not user.permissions.check_entity(motion, POLICY_CONTROL)
                ):
                    raise SofaError("unauthorized")
            override = call.data.get("presets")

            all_seats = entities["all_seats_entity"]

            def presets_for(entity_id: str) -> tuple[int | float, ...] | list[int]:
                if override:
                    return override
                # A seat without its own favorites uses the All seats favorites, like the card.
                return (
                    cover_favorites(hass, entity_id)
                    or (cover_favorites(hass, all_seats) if all_seats else None)
                    or DEFAULT_FAVORITE_POSITIONS
                )

            try:
                card = build_dashboard(
                    connection_entity=entities["motion_entity"],
                    all_seats_entity=entities["all_seats_entity"],
                    seats=[(seat["name"], seat["entity_id"]) for seat in entities["seats"]],
                    presets_for=presets_for,
                    show_seats=call.data["show_seats"],
                )
            except ValueError as err:
                raise ServiceValidationError(str(err)) from err
            return {"yaml": yaml_dump(card)}

        return await async_translated(build())

    hass.services.async_register(
        DOMAIN,
        "get_dashboard_yaml",
        handle_dashboard,
        schema=vol.Schema(
            {
                **target,
                # Without this, each cover's own native favorites are used.
                vol.Optional("presets"): _positions_list,
                vol.Optional("show_seats", default=True): cv.boolean,
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )

    async def handle_favorites(call: ServiceCall) -> dict[str, Any]:
        async def write() -> dict[str, Any]:
            runtime = _runtime(hass, call.data[CONF_DEVICE_ID])
            if call.context.user_id is not None:
                # Home Assistant itself requires an administrator to change registry options.
                user = await hass.auth.async_get_user(call.context.user_id)
                if user is None or not user.is_admin:
                    raise SofaError("favorites_admin")
            entities = device_entities(hass, runtime)
            covers = [
                entity_id
                for entity_id in (
                    entities["all_seats_entity"],
                    *(seat["entity_id"] for seat in entities["seats"]),
                )
                if entity_id is not None
            ]
            if not covers:
                raise ServiceValidationError("No covers exist yet. Calibrate a seat first.")
            registry = er.async_get(hass)
            positions = call.data["positions"]
            for entity_id in covers:
                # Replaces only the favorite key; the registry overwrites the whole cover dict.
                entry = registry.async_get(entity_id)
                registry.async_update_entity_options(
                    entity_id,
                    "cover",
                    cover_options_with_favorites(
                        entry.options.get("cover") if entry is not None else None, positions
                    ),
                )
            return {"updated": covers, "positions": positions}

        return await async_translated(write())

    hass.services.async_register(
        DOMAIN,
        "set_favorite_positions",
        handle_favorites,
        schema=vol.Schema({**target, vol.Required("positions"): _positions_list}),
        supports_response=SupportsResponse.OPTIONAL,
    )


async def async_setup_entry(hass: HomeAssistant, entry: SofaConfigEntry) -> bool:
    """Create local entities only. Do not connect, read, or move on startup."""
    address = str(entry.data[CONF_ADDRESS]).upper()
    count = entry.data.get(CONF_SECTION_COUNT)
    if type(count) is not int or count not in range(1, 5):
        raise ConfigEntryError("The GS advertisement must specify 1–4 sofa sections.")
    if address_in_use(hass, address):
        raise ConfigEntryError(
            "This sofa is already enabled in Adjustable Bed. Disable that sofa entry first."
        )
    name = entry.data.get(CONF_NAME, entry.title)
    reverse = entry.options.get(CONF_REVERSE_DIRECTIONS, False)
    if type(reverse) is not bool:
        raise ConfigEntryError("Reverse directions must be a boolean setting.")
    try:
        seats = seat_layout(count, entry.options)
    except ValueError as err:
        raise ConfigEntryError(str(err)) from err
    controller = SofaController(
        address, count, connector(hass, address, name, count), reverse_directions=reverse
    )
    holds = HoldManager(
        controller,
        lambda coroutine: entry.async_create_background_task(
            hass, coroutine, "Adjustable Sofa held control"
        ),
    )
    calibration = CalibrationManager(
        controller,
        lambda coroutine: entry.async_create_background_task(
            hass, coroutine, "Adjustable Sofa guided calibration"
        ),
    )
    position_store: Store[dict[str, object]] = Store(
        hass, 1, f"{DOMAIN}.{entry.entry_id}.positions"
    )
    controller.positions.restore(await position_store.async_load())
    entry.runtime_data = SofaRuntime(controller, name, holds, calibration, seats, position_store)
    entry.async_on_unload(
        controller.add_listener(
            lambda: position_store.async_delay_save(controller.positions.dump, 1.0)
        )
    )
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await calibration.close()
        await holds.close()
        await controller.close()
        del entry.runtime_data
        raise

    async def shutdown(_event: Event) -> None:
        await calibration.close()
        await holds.close()
        await controller.close()
        await position_store.async_save(controller.positions.dump())

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown))
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    _register_services(hass)
    from . import control_api, frontend

    control_api.register(hass)
    frontend.register(hass)
    return True


async def _options_updated(hass: HomeAssistant, entry: SofaConfigEntry) -> None:
    # Reversal saves also update options; only a changed layout needs a reload.
    runtime = getattr(entry, "runtime_data", None)
    if (
        isinstance(runtime, SofaRuntime)
        and seat_layout(runtime.controller.count, entry.options) != runtime.seats
    ):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SofaConfigEntry) -> bool:
    """Release any active gesture, disconnect its client, then unload entities."""
    await entry.runtime_data.calibration.stop()
    await entry.runtime_data.holds.stop()
    await entry.runtime_data.controller.disconnect()
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.calibration.close()
    await entry.runtime_data.holds.close()
    await entry.runtime_data.controller.close()
    await entry.runtime_data.position_store.async_save(
        entry.runtime_data.controller.positions.dump()
    )
    del entry.runtime_data
    if not any(hasattr(item, "runtime_data") for item in hass.config_entries.async_entries(DOMAIN)):
        for name in SERVICES:
            hass.services.async_remove(DOMAIN, name)
    return True
