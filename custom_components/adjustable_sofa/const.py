"""The independent Adjustable Sofa domain and narrow standard-SF profile."""

from collections.abc import Mapping
from typing import Final

DOMAIN: Final = "adjustable_sofa"
VERSION: Final = "0.12.11"
CONF_SECTION_COUNT: Final = "section_count"
CONF_REVERSE_DIRECTIONS: Final = "reverse_directions"
MANUFACTURER_ID: Final = 0x4753
SOFA_PREFIX: Final = bytes.fromhex("384a5a3a27")
REFRESH_MS: Final = 150
RELEASE_MS: Final = 800
TAP_SECONDS: Final = 0.25
MAX_HOLD_SECONDS: Final = 10.0
HOLD_MAX_SECONDS: Final = 30.0
HOLD_LEASE_SECONDS: Final = 1.0
HOLD_PREPARE_SECONDS: Final = 2.0
QUERY_TIMEOUT: Final = 1.5
WRITE_TIMEOUT: Final = 2.0
MODE_VERIFY_DELAY: Final = 0.3
MODE_VERIFY_ATTEMPTS: Final = 3
MODE_NAMES: Final = {0: "jog", 1: "one_touch", 2: "combined", 3: "non_stop"}


def section_count(data: Mapping[int, bytes]) -> int | None:
    """HA separates company ID 53 47 from the manufacturer payload."""
    payload = data.get(MANUFACTURER_ID, b"")
    if len(payload) < 6 or not payload.startswith(SOFA_PREFIX) or payload[5] not in range(1, 5):
        return None
    return payload[5]
