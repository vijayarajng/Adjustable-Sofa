"""Serve the card and register both frontend and durable dashboard loading paths."""

import hashlib
import logging
from pathlib import Path
from urllib.parse import urlsplit

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import CONF_RESOURCE_TYPE_WS, LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.const import CONF_ID, CONF_TYPE, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_when_setup

from .const import DOMAIN, VERSION

_LOGGER = logging.getLogger(__name__)
CARD_URL = "/adjustable_sofa_frontend/adjustable-sofa-card.js"


def _asset() -> tuple[str, str]:
    path = Path(__file__).parent / "frontend" / "adjustable-sofa-card.js"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return str(path), f"/adjustable_sofa_frontend/{VERSION}-{digest}/adjustable-sofa-card.js"


def _owned_url(value: object) -> bool:
    path = urlsplit(str(value)).path
    return path == CARD_URL or (
        path.startswith("/adjustable_sofa_frontend/") and path.endswith("/adjustable-sofa-card.js")
    )


async def _register_resource(hass: HomeAssistant, card_url: str) -> bool:
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None or not isinstance(lovelace.resources, ResourceStorageCollection):
        return False  # YAML dashboards retain the frontend hook/manual resource path.
    resources = lovelace.resources
    await resources.async_get_info()  # Load storage before searching for old resources.
    owned = [item for item in resources.async_items() if _owned_url(item.get(CONF_URL))]
    if not owned:
        await resources.async_create_item({CONF_URL: card_url, CONF_RESOURCE_TYPE_WS: "module"})
        return True
    current = next((item for item in owned if item.get(CONF_URL) == card_url), owned[0])
    if current.get(CONF_URL) != card_url or current.get(CONF_TYPE) != "module":
        await resources.async_update_item(
            current[CONF_ID],
            {
                CONF_URL: card_url,
                CONF_RESOURCE_TYPE_WS: "module",
            },
        )
    # Older copies could register the old custom element before the current bundle.
    for item in owned:
        if item[CONF_ID] != current[CONF_ID]:
            await resources.async_delete_item(item[CONF_ID])
    return True


def register(hass: HomeAssistant) -> None:
    data = hass.data.setdefault(DOMAIN, {})
    if data.get("frontend_registered") or data.get("frontend_pending"):
        return
    data["frontend_pending"] = True

    async def http_ready(hass: HomeAssistant, _component: str) -> None:
        try:
            card_path, card_url = await hass.async_add_executor_job(_asset)
            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig(card_url, card_path, True),
                    StaticPathConfig(CARD_URL, card_path, False),
                ]
            )
        except Exception:
            data["frontend_pending"] = False
            _LOGGER.warning(
                "Could not serve the Adjustable Sofa card; integration controls remain available",
                exc_info=True,
            )
            return
        data.update(frontend_registered=True, frontend_pending=False, card_url=card_url)

        async def frontend_ready(hass: HomeAssistant, _component: str) -> None:
            try:
                add_extra_js_url(hass, card_url)
                data["frontend_module_registered"] = True
            except Exception:
                _LOGGER.warning(
                    "Could not auto-load Adjustable Sofa. Add %s as a JavaScript module resource and refresh",
                    CARD_URL,
                    exc_info=True,
                )

        async def lovelace_ready(hass: HomeAssistant, _component: str) -> None:
            try:
                data["frontend_resource_registered"] = await _register_resource(hass, card_url)
            except Exception:
                _LOGGER.warning(
                    "Could not register the Adjustable Sofa dashboard resource. Add %s manually as a JavaScript module",
                    CARD_URL,
                    exc_info=True,
                )

        async_when_setup(hass, "frontend", frontend_ready)
        async_when_setup(hass, "lovelace", lovelace_ready)

    async_when_setup(hass, "http", http_ready)
