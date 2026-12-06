"""Small redacted diagnostics, including protocol gates without the sofa serial."""

from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.helpers.redact import async_redact_data

from . import SofaConfigEntry
from .const import DOMAIN


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SofaConfigEntry) -> dict:
    return {
        "config": async_redact_data(dict(entry.data), {CONF_ADDRESS, "name"}),
        "frontend": {
            key: hass.data.get(DOMAIN, {}).get(key)
            for key in (
                "frontend_registered",
                "frontend_module_registered",
                "frontend_resource_registered",
                "card_url",
            )
        },
        "protocol": entry.runtime_data.controller.diagnostics(),
        "guided_calibration": {
            "active": entry.runtime_data.calibration.active,
            "last_error": entry.runtime_data.calibration.last_error,
        },
        "estimated_positions": entry.runtime_data.controller.positions.dump(),
        "hold": {
            "active": entry.runtime_data.holds.active,
            "last_error": entry.runtime_data.holds.last_error,
        },
        "hardware_motion_verified": False,
    }
