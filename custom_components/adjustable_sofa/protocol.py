"""GS AA95 carrier, recovered from GS智享生活's shipped JavaScript.

AA 95 source destination function command length payload checksum-low checksum-high.
The checksum complements the 16-bit sum from source through payload. This is
independent of the unrelated firmware-update checksum. No Bluetooth I/O lives here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

SERVICE: Final = "0000ff00-0000-1000-8000-00805f9b34fb"
WRITE: Final = "0000ff02-0000-1000-8000-00805f9b34fb"
NOTIFY: Final = "0000ff01-0000-1000-8000-00805f9b34fb"
APP: Final = 0x50
HOST: Final = 0x10
READ: Final = 0x01
READ_ACK: Final = 0x02
WRITE_REGISTER: Final = 0x05
STATE: Final = 0x20
EVENT: Final = 0x21
FOLD: Final = 0x01
UNFOLD: Final = 0x02


def _octet(value: int) -> int:
    if type(value) is not int or not 0 <= value <= 255:
        raise ValueError("Expected an unsigned octet")
    return value


def frame(
    command: int,
    payload: bytes = b"",
    *,
    source: int = APP,
    destination: int = HOST,
    function: int = 0,
) -> bytes:
    """Encode one complete frame, rejecting truncated one-byte lengths."""
    if not isinstance(payload, bytes) or len(payload) > 255:
        raise ValueError("Expected up to 255 payload bytes")
    body = bytes(map(_octet, (source, destination, function, command, len(payload)))) + payload
    checksum = (~sum(body)) & 0xFFFF
    return b"\xaa\x95" + body + checksum.to_bytes(2, "little")


@dataclass(frozen=True, slots=True)
class Packet:
    source: int
    destination: int
    function: int
    command: int
    payload: bytes


def parse(data: bytes) -> Packet | None:
    """Accept exactly one complete checksum-valid packet, not a stream fragment."""
    if len(data) < 9 or data[:2] != b"\xaa\x95" or len(data) != data[6] + 9:
        return None
    if int.from_bytes(data[-2:], "little") != (~sum(data[2:-2]) & 0xFFFF):
        return None
    return Packet(data[2], data[3], data[4], data[5], data[7:-2])


def read_registers(address: int, length: int) -> bytes:
    return frame(READ, bytes((_octet(address), _octet(length))))


def write_operation_mode(mode: int) -> bytes:
    """The app's explicit 0x77 one-byte setting, limited to supported modes."""
    if type(mode) is not int or mode not in (0, 1):
        raise ValueError("Only jog and one-touch modes are supported")
    return frame(WRITE_REGISTER, bytes((0x77, 1, mode)))


def sofa_state(sequence: int, selected: int, held: int = 0, *, release: bool = False) -> bytes:
    """Standard SF sofa state. SF suppresses the low fold/unfold event nibble.

    The event opcode survives that mask in the app's release path. Preset,
    calibration and non-SF event semantics are deliberately not exposed here.
    """
    if type(selected) is not int or not 1 <= selected <= 0x0F:
        raise ValueError("Select one or more of the four sofa controllers")
    if type(held) is not int or held not in (0, FOLD, UNFOLD):
        raise ValueError("Fold and unfold are mutually exclusive")
    if release and held:
        raise ValueError("A release must clear all held buttons")
    payload = bytes((_octet(sequence), selected, held, 0, 0, 0, 0, 0, 0, 0))
    return frame(EVENT if release else STATE, payload)


def product_identity(payload: bytes) -> tuple[str, str] | None:
    """Decode address-0/length-32 readback into the app's PN and SN strings."""
    if len(payload) != 34 or payload[:2] != b"\x00\x20":
        return None
    packed = int.from_bytes(payload[8:34], "big")
    chars = bytes((packed >> (208 - 7 * (i + 1))) & 0x7F for i in range(29))
    return chars[:13].rstrip(b"\0").decode("ascii"), chars[13:].rstrip(b"\0").decode("ascii")


def operation_mode(payload: bytes) -> int | None:
    """Read only the unambiguous mode byte in address-0x73/length-7 readback."""
    if len(payload) != 9 or payload[:2] != b"\x73\x07" or payload[6] not in range(4):
        return None
    return payload[6]
