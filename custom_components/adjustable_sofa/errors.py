"""Protocol errors and their Home Assistant presentation."""

from collections.abc import Awaitable

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

MESSAGES = {
    "endpoint_buffer": "Enter opening and closing endpoint buffers from 0 to 10 seconds.",
    "calibration_busy": "Finish or cancel guided calibration before using other controls.",
    "calibration_token": "This calibration expired or belongs to another browser. Start the guide again.",
    "calibration_stage": "This step is no longer current. Wait for the guide to update.",
    "calibration_measurement": "The measurement was incomplete or outside 1–60 seconds. Start the guide again.",
    "calibration_interrupted": "Calibration was interrupted. No new measurements were saved; start the guide again.",
    "position_calibration": "Enter full opening and closing times from 1 to 60 seconds for this seat.",
    "position_target": "Choose an estimated opening from 0 to 100 percent.",
    "position_unknown": "Confirm this seat is fully closed, or use a full cover Open/Close run, before intermediate positioning.",
    "position_idle": "Finish the current command or calibration guide before confirming or changing a position. Confirm fully closed only when the seat is stationary.",
    "position_small": "The requested change is below the minimum 0.1-second movement; the estimate was left unchanged.",
    "advertisement": "The device is not advertising the configured standard GS sofa route.",
    "not_found": "The sofa is not visible through a connectable Bluetooth adapter or proxy.",
    "connection": "Could not connect to the sofa.",
    "transport": "The sofa does not expose the expected FF00/FF02/FF01 transport.",
    "identity": "The sofa did not provide a valid SF identification reply.",
    "mode": "The sofa must report jog or one-touch mode before controls can be enabled.",
    "jog_required": "Press-and-hold and timed movement require jog mode. In one-touch mode, use a direction button to start or interrupt travel.",
    "one_touch_stop": "In one-touch mode, tap either direction to interrupt travel. The same tap can start an idle sofa; there is no unconditional Stop command.",
    "hold_busy": "The sofa is finishing another command. Wait for release, then try again.",
    "hold_token": "This hold has expired or belongs to a different browser. Release and press again.",
    "mode_value": "Choose Jog or One-touch mode.",
    "mode_enabled": "Finish the current command or calibration guide before changing operation mode. Change modes only while the sofa is stationary.",
    "mode_verify": "The sofa did not confirm the requested mode. Controls remain disabled.",
    "unauthorized": "You do not have permission to control this sofa.",
    "reply_timeout": "The sofa did not answer the read request in time.",
    "write": "A Bluetooth write failed or timed out. Motion has been disabled.",
    "disconnected": "The original sofa connection is no longer available.",
    "motion_disabled": "Connect to the sofa before using a movement control.",
    "invalid_move": "Choose an available section, extend/retract, and a duration from 0.1 to 10 seconds.",
    "stopped": "The request was interrupted by Stop, disconnect, or disabling motion.",
    "closed": "This Adjustable Sofa entry has been unloaded.",
    "device": "Choose a loaded Adjustable Sofa device.",
    "address_in_use": "This sofa is already enabled in Adjustable Bed. Disable that sofa entry first.",
    "favorites_admin": "Only administrators can change favorite positions.",
}


class SofaError(Exception):
    """A protocol failure with a stable translation key."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(MESSAGES[code])


async def async_translated[T](operation: Awaitable[T]) -> T:
    """Keep communication failures visible in the UI and service response."""
    try:
        return await operation
    except SofaError as err:
        raise HomeAssistantError(
            str(err), translation_domain=DOMAIN, translation_key=err.code
        ) from err
