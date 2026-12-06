"""Use Home Assistant's Bluetooth routing, including existing ESPHome proxies."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from bleak import BleakClient
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant

from .const import section_count
from .controller import Connector
from .errors import SofaError


def address_in_use(hass: HomeAssistant, address: str) -> bool:
    """Do not take a sofa already enabled in Adjustable Bed; other beds coexist.

    This is a read-only config check, not an import or dependency on that integration.
    """

    def contains(value: Any) -> bool:
        if isinstance(value, Mapping):
            if str(value.get(CONF_ADDRESS, "")).upper() == address.upper():
                return True
            return any(contains(item) for item in value.values())
        if isinstance(value, list):
            return any(contains(item) for item in value)
        return False

    return any(
        entry.disabled_by is None and contains(entry.data)
        for entry in hass.config_entries.async_entries("adjustable_bed")
    )


def connector(hass: HomeAssistant, address: str, name: str, count: int) -> Connector:
    """Resolve a fresh connectable BLEDevice each time; never open a local adapter directly."""

    async def connect(disconnected_callback) -> BleakClient:
        if address_in_use(hass, address):
            raise SofaError("address_in_use")
        info = bluetooth.async_last_service_info(hass, address, connectable=True)
        if info is not None and section_count(info.manufacturer_data) != count:
            raise SofaError("advertisement")

        def current_device():
            device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
            if device is None:
                raise SofaError("not_found")
            return device

        return await establish_connection(
            BleakClientWithServiceCache,
            current_device(),
            name,
            disconnected_callback=disconnected_callback,
            ble_device_callback=current_device,
            max_attempts=2,
            timeout=10,
        )

    return connect
