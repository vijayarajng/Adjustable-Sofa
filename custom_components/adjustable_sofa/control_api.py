"""Authenticated, connection-owned hold messages for the dashboard card."""

from typing import Any

import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .errors import SofaError
from .selection import selection_schema


@websocket_api.websocket_command(
    {
        vol.Required("type"): "adjustable_sofa/hold",
        vol.Required("device_id"): str,
        vol.Required("action"): vol.In(["info", "prepare", "start", "renew", "release"]),
        vol.Optional("section"): selection_schema,
        vol.Optional("direction"): vol.In(["extend", "retract"]),
        vol.Optional("token"): vol.All(str, vol.Length(max=128)),
        vol.Optional("sequence"): vol.All(int, vol.Range(min=1)),
    }
)
@websocket_api.async_response
async def websocket_hold(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    from . import _runtime, device_entities

    try:
        runtime = _runtime(hass, msg["device_id"])
        manager = runtime.holds
        if msg["action"] == "release":
            manager.release(connection, msg.get("token", ""))
            connection.send_result(msg["id"])
            return
        entity_id = er.async_get(hass).async_get_entity_id(
            "switch", DOMAIN, f"{DOMAIN}_{runtime.controller.address}_enable_motion"
        )
        if entity_id is None or not connection.user.permissions.check_entity(
            entity_id, POLICY_CONTROL
        ):
            connection.subscriptions.pop((DOMAIN, id(manager)), None)
            manager.release_owner(connection)
            connection.send_error(msg["id"], "unauthorized", "You cannot control this sofa.")
            return
        if msg["action"] == "info":
            entry = next(
                item
                for item in hass.config_entries.async_entries(DOMAIN)
                if getattr(item, "runtime_data", None) is runtime
            )
            connection.send_result(
                msg["id"],
                {
                    "motion_entity": entity_id,
                    "mode_entity": er.async_get(hass).async_get_entity_id(
                        "select", DOMAIN, f"{DOMAIN}_{runtime.controller.address}_operation_mode"
                    ),
                    "section_count": runtime.controller.count,
                    "config_entry_id": entry.entry_id,
                    # Used by the Quick controls card; covers exist once calibrated.
                    **{
                        key: value
                        for key, value in device_entities(hass, runtime).items()
                        if key != "motion_entity"
                    },
                },
            )
        elif msg["action"] == "prepare":
            if "section" not in msg or "direction" not in msg:
                raise SofaError("invalid_move")
            key = (DOMAIN, id(manager))
            if key not in connection.subscriptions:
                connection.subscriptions[key] = lambda: manager.release_owner(connection)

                def unbind() -> None:
                    connection.subscriptions.pop(key, None)

                manager.bind_owner(connection, unbind)
            token = manager.prepare(connection, msg["section"], msg["direction"])
            connection.send_result(msg["id"], {"token": token})
        elif msg["action"] == "start":
            manager.start(connection, msg.get("token", ""))
            connection.send_result(msg["id"])
        else:
            manager.renew(connection, msg.get("token", ""), msg.get("sequence", 0))
            connection.send_result(msg["id"])
    except SofaError as err:
        connection.send_error(msg["id"], err.code, str(err))


def register(hass: HomeAssistant) -> None:
    data = hass.data.setdefault(DOMAIN, {})
    if not data.get("control_api_registered"):
        websocket_api.async_register_command(hass, websocket_hold)
        websocket_api.async_register_command(hass, websocket_calibration)
        data["control_api_registered"] = True


@websocket_api.websocket_command(
    {
        vol.Required("type"): "adjustable_sofa/calibration",
        vol.Required("device_id"): str,
        vol.Required("action"): vol.In(
            ["begin", "confirm_closed", "start", "reached", "renew", "cancel", "save"]
        ),
        vol.Optional("section"): vol.In(["1", "2", "3", "4"]),
        vol.Optional("token"): vol.All(str, vol.Length(max=128)),
        vol.Optional("phase"): vol.In(
            [
                "ready_home",
                "homing",
                "ready_open",
                "opening",
                "ready_close",
                "closing",
                "stopping",
                "recording",
                "review",
            ]
        ),
        vol.Optional("sequence"): vol.All(int, vol.Range(min=1)),
    }
)
@websocket_api.async_response
async def websocket_calibration(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    from . import _runtime

    try:
        runtime = _runtime(hass, msg["device_id"])
        manager = runtime.calibration
        token, phase = msg.get("token", ""), msg.get("phase", "")
        if msg["action"] == "cancel":
            manager.cancel(connection, token)
            connection.send_result(msg["id"])
            return
        entity_id = er.async_get(hass).async_get_entity_id(
            "switch", DOMAIN, f"{DOMAIN}_{runtime.controller.address}_enable_motion"
        )
        if entity_id is None or not connection.user.permissions.check_entity(
            entity_id, POLICY_CONTROL
        ):
            manager.release_owner(connection)
            connection.send_error(msg["id"], "unauthorized", "You cannot control this sofa.")
            return
        if msg["action"] == "begin":
            result = manager.begin(connection, msg.get("section", ""))
            key = (DOMAIN, "calibration", id(manager))
            connection.subscriptions[key] = lambda: manager.release_owner(connection)

            def unbind() -> None:
                connection.subscriptions.pop(key, None)

            manager.bind_owner(connection, unbind)
        elif msg["action"] == "confirm_closed":
            result = manager.confirm_closed(connection, token, phase)
        elif msg["action"] == "start":
            result = manager.start(connection, token, phase)
        elif msg["action"] == "reached":
            result = await manager.reached(connection, token, phase)
        elif msg["action"] == "save":
            result = await manager.save(connection, token, phase)
        else:
            result = manager.renew(connection, token, msg.get("sequence", 0))
        connection.send_result(msg["id"], result)
    except SofaError as err:
        connection.send_error(msg["id"], err.code, str(err))
