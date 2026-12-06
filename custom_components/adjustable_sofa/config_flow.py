"""Configure one standard GS sofa from its Bluetooth advertisement."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_SECTION_COUNT, DOMAIN, section_count
from .layout import CONF_SEAT_MAPPING, POSITIONS, seat_layout
from .transport import address_in_use


class AdjustableSofaConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Discovery and manual address setup do not connect or send commands."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> config_entries.OptionsFlow:
        return AdjustableSofaOptionsFlow()

    def __init__(self) -> None:
        self._address = ""
        self._count = 0
        self._name = "GS sofa"

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        count = section_count(discovery_info.manufacturer_data)
        if count is None or not discovery_info.connectable:
            return self.async_abort(reason="not_supported")
        self._address = discovery_info.address.upper()
        self._count = count
        await self.async_set_unique_id(self._address)
        self._abort_if_unique_id_configured()
        if address_in_use(self.hass, self._address):
            return self.async_abort(reason="address_in_use")
        self.context["title_placeholders"] = {"name": self._name, "address": self._address}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if address_in_use(self.hass, self._address):
            return self.async_abort(reason="address_in_use")
        if user_input is not None:
            return self._create()
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"address": self._address, "count": str(self._count)},
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            address = str(user_input[CONF_ADDRESS]).strip().upper()
            if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address):
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                info = bluetooth.async_last_service_info(self.hass, address, connectable=True)
                count = section_count(info.manufacturer_data) if info is not None else None
                if count is None:
                    errors["base"] = "not_supported"
                elif address_in_use(self.hass, address):
                    errors["base"] = "address_in_use"
                else:
                    self._address, self._count = address, count
                    self._name = str(user_input.get(CONF_NAME, "GS sofa")).strip() or "GS sofa"
                    return self._create()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_ADDRESS): str, vol.Optional(CONF_NAME, default="GS sofa"): str}
            ),
            errors=errors,
        )

    def _create(self) -> ConfigFlowResult:
        return self.async_create_entry(
            title=self._name,
            data={
                CONF_ADDRESS: self._address,
                CONF_NAME: self._name,
                CONF_SECTION_COUNT: self._count,
            },
        )


class AdjustableSofaOptionsFlow(config_entries.OptionsFlow):
    """Assign physical positions locally without querying or writing the sofa."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from . import SofaRuntime

        count = self.config_entry.data[CONF_SECTION_COUNT]
        positions = POSITIONS[count]
        errors = {}
        if user_input is not None:
            mapping = {key: user_input.get(key) for key, _ in positions}
            try:
                seat_layout(count, {CONF_SEAT_MAPPING: mapping})
            except ValueError:
                errors["base"] = "invalid_seat_mapping"
            runtime = getattr(self.config_entry, "runtime_data", None)
            if isinstance(runtime, SofaRuntime) and (
                runtime.controller.connected
                or runtime.controller.motion_enabled
                or runtime.controller.busy
            ):
                errors["base"] = "controls_enabled"
            if not errors:
                return self.async_create_entry(
                    title="", data={**self.config_entry.options, CONF_SEAT_MAPPING: mapping}
                )
        stored = self.config_entry.options.get(CONF_SEAT_MAPPING, {})
        if not isinstance(stored, dict):
            stored = {}
        choices = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[{"value": str(i), "label": f"Section {i}"} for i in range(1, count + 1)],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        key, default=(user_input or {}).get(key, stored.get(key, str(i)))
                    ): choices
                    for i, (key, _) in enumerate(positions, 1)
                }
            ),
            errors=errors,
        )
