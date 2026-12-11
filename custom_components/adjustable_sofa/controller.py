"""Small session-bound GS sender; no Adjustable Bed imports or extracted app execution.

Setup never connects. Read status and enabling motion send only register reads.
Motion is opt-in, gated by SF identity and a fresh supported-mode reply, and
disarmed on disconnect/unload/failure. Timed and held motion require jog mode. Physical stopping and link-loss behavior are untested.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine
from contextlib import suppress
from dataclasses import dataclass, field
from functools import partial
from math import isfinite

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic

from . import protocol
from .const import (
    HOLD_MAX_SECONDS,
    MAX_HOLD_SECONDS,
    MODE_VERIFY_ATTEMPTS,
    MODE_VERIFY_DELAY,
    QUERY_TIMEOUT,
    REFRESH_MS,
    RELEASE_MS,
    TAP_SECONDS,
    WRITE_TIMEOUT,
)
from .cover_settle import (
    COVER_POSITION_SETTLE_SECONDS,
    PendingCoverTarget,
    group_cover_direction,
)
from .errors import SofaError
from .position import (
    MAX_TRAVEL_SECONDS,
    EndpointTarget,
    GroupPositionTarget,
    PositionEstimates,
    TrackedMove,
    target_percent,
)
from .selection import SeatSelection, freeze_selection

_LOGGER = logging.getLogger(__name__)
type Connector = Callable[[Callable[[BleakClient], None]], Awaitable[BleakClient]]


async def _settled[T](operation: Coroutine[object, object, T]) -> T:
    """Settle a submitted write/release before letting cancellation leave its lane."""
    task = asyncio.create_task(operation)
    interrupted: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.wait((task,))
        except asyncio.CancelledError as err:
            interrupted = err
    result = task.result()
    if interrupted is not None:
        raise interrupted
    return result


@dataclass(slots=True)
class _Link:
    client: BleakClient
    writer: BleakGATTCharacteristic
    notifier: BleakGATTCharacteristic
    serial: str | None = None
    mode: int | None = None
    reported_mode: int | None = None
    sequence: int = 0
    pending: tuple[int, int, asyncio.Future[bytes]] | None = None


@dataclass(frozen=True, slots=True)
class HoldAdmission:
    epoch: int
    link: _Link


@dataclass(slots=True)
class MotionTiming:
    started: float | None = None
    ended: float | None = None
    completed: bool = False


@dataclass(slots=True)
class MotionLease:
    expires: float
    deadline: float
    cancel: asyncio.Event = field(default_factory=asyncio.Event)

    def valid(self) -> bool:
        return not self.cancel.is_set() and asyncio.get_running_loop().time() < min(
            self.expires, self.deadline
        )


class SofaController:
    """One receiver, one serialized operation lane, one captured client per gesture."""

    def __init__(
        self, address: str, count: int, connector: Connector, *, reverse_directions: bool = False
    ) -> None:
        if type(count) is not int or not 1 <= count <= 4:
            raise ValueError("Expected 1–4 sofa sections")
        if type(reverse_directions) is not bool:
            raise ValueError("Expected a boolean direction setting")
        self.address = address
        self.count = count
        self._connector = connector
        self._reverse_directions = reverse_directions
        self._link: _Link | None = None
        self._operation_lock = asyncio.Lock()
        self._write_lock = asyncio.Lock()
        self._cancel: asyncio.Event | None = None
        self._epoch = 0
        self._closed = False
        self._enabled = False
        self._connecting = False
        self.moving = False
        self.active_movement: tuple[int, str] | None = None
        self.hold_reserved = False
        self.calibration_reserved = False
        self._group_target: GroupPositionTarget | EndpointTarget | None = None
        self._group_direction: str | None = None
        self._pending_cover = PendingCoverTarget()
        self._cover_position_running = False
        self._all_cover_depth = 0
        self._listeners: set[Callable[[], None]] = set()
        self.last_error: str | None = None
        self.release_failed = False
        self.positions = PositionEstimates(count, self._changed)

    def add_listener(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(callback)
        return lambda: self._listeners.discard(callback)

    def _changed(self) -> None:
        for callback in tuple(self._listeners):
            try:
                callback()
            except Exception:
                _LOGGER.exception("Sofa state listener failed")

    def _current(self, link: _Link) -> bool:
        return self._link is link and link.client.is_connected

    @property
    def connected(self) -> bool:
        return self._link is not None and self._current(self._link)

    @property
    def verified(self) -> bool:
        return bool(
            self.connected
            and self._link
            and self._link.serial
            and self._link.serial.startswith("SF")
        )

    @property
    def motion_enabled(self) -> bool:
        return self._enabled and self.verified

    @property
    def busy(self) -> bool:
        return (
            self._operation_lock.locked()
            or self.hold_reserved
            or self.calibration_reserved
            or self.group_running
        )

    @property
    def group_running(self) -> bool:
        return self._group_target is not None

    @property
    def group_target_position(self) -> float | None:
        return self._group_target.percent if self._group_target is not None else None

    @property
    def group_batch_direction(self) -> str | None:
        """Direction for the All seats percentage across batch gaps.

        HomeKit compares that one percentage with the target. Follow the target
        versus the mean, including while a batch moves the opposite way.
        """
        plan = self._group_target
        if isinstance(plan, GroupPositionTarget):
            percents = [
                seat.percent
                for seat in self.positions.seats.values()
                if seat.percent is not None
            ]
            if not percents:
                return None
            return group_cover_direction(sum(percents) / len(percents), plan.percent)
        if isinstance(plan, EndpointTarget):
            return "extend" if plan.percent == 100 else "retract"
        if self.active_movement is not None:
            return self.active_movement[1]
        return self._group_direction if plan is not None else None

    def section_commanded_direction(self, section: str) -> str | None:
        """Opening/closing for one seat, including All seats pauses between batches."""
        # All seats owns the sofa. Individual opening/closing makes HomeKit write
        # those seats again and cancel the shared move.
        if self._all_cover_depth:
            return None
        if self.active_movement is not None:
            mask, direction = self.active_movement
            if mask & (1 << (int(section) - 1)):
                return direction
        plan = self._group_target
        if plan is None:
            return None
        if isinstance(plan, EndpointTarget):
            if section not in plan.seconds:
                return None
            seat = self.positions.seat(section)
            if (
                seat.state == "tracking"
                and seat.percent == plan.percent
                and section in plan.started
                and plan.elapsed.get(section, 0) + 1e-6 >= plan.seconds[section]
            ):
                return None
            return "extend" if plan.percent == 100 else "retract"
        direction = plan.directions.get(section)
        if direction is None:
            return None
        seat = self.positions.seat(section)
        if seat.state != "tracking" or seat.percent is None:
            return None
        difference = plan.percent - seat.percent
        if (direction == "extend" and difference <= 0) or (
            direction == "retract" and difference >= 0
        ):
            return None
        return direction

    @property
    def reverse_directions(self) -> bool:
        return self._reverse_directions

    @property
    def operation_mode(self) -> int | None:
        if not self.connected or self._link is None:
            return None
        return self._link.mode if self._link.mode is not None else self._link.reported_mode

    @property
    def connection_state(self) -> str:
        return (
            "connecting" if self._connecting else "connected" if self.connected else "disconnected"
        )

    def diagnostics(self) -> dict[str, object]:
        return {
            "section_count": self.count,
            "connection": self.connection_state,
            "sf_identity_confirmed": self.verified,
            "operation_mode": self.operation_mode,
            "motion_enabled": self.motion_enabled,
            "reverse_directions": self.reverse_directions,
            "busy": self._operation_lock.locked(),
            "last_error": self.last_error,
            "release_failed": self.release_failed,
        }

    def _check(self, epoch: int | None = None) -> None:
        if self._closed:
            raise SofaError("closed")
        if epoch is not None and epoch != self._epoch:
            raise SofaError("stopped")

    def _disconnected(self, client: BleakClient) -> None:
        link = self._link
        if link is None or link.client is not client:
            return
        self._link = None
        self._enabled = False
        if self.moving:
            self.positions.invalidate("connection_lost")
        if self._cancel is not None:
            self._cancel.set()
        if link.pending is not None and not link.pending[2].done():
            link.pending[2].set_exception(SofaError("disconnected"))
        self._changed()

    async def _disconnect_link(self) -> None:
        link, self._link = self._link, None
        self._enabled = False
        if link is not None:
            if link.pending is not None and not link.pending[2].done():
                link.pending[2].cancel()
            if link.client.is_connected:
                with suppress(Exception):
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await link.client.stop_notify(link.notifier)
                with suppress(Exception):
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await link.client.disconnect()
        self._changed()

    async def _connect(self) -> _Link:
        self._check()
        if self._link is not None and self._current(self._link):
            return self._link
        self._enabled = False
        self._connecting = True
        self._changed()
        client: BleakClient | None = None
        try:
            client = await self._connector(self._disconnected)
            if not client.is_connected:
                raise SofaError("disconnected")
            services = [s for s in client.services if s.uuid.lower() == protocol.SERVICE]
            if len(services) != 1:
                raise SofaError("transport")
            writers = [c for c in services[0].characteristics if c.uuid.lower() == protocol.WRITE]
            notifiers = [
                c for c in services[0].characteristics if c.uuid.lower() == protocol.NOTIFY
            ]
            if (
                len(writers) != 1
                or len(notifiers) != 1
                or "write-without-response" not in writers[0].properties
                or "notify" not in notifiers[0].properties
            ):
                raise SofaError("transport")
            link = self._link = _Link(client, writers[0], notifiers[0])
            async with asyncio.timeout(WRITE_TIMEOUT):
                await client.start_notify(link.notifier, partial(self._notification, link))
            identity = protocol.product_identity(await self._query(link, 0, 32))
            if identity is None or not identity[1].startswith("SF"):
                raise SofaError("identity")
            if not self._current(link):
                raise SofaError("disconnected")
            link.serial = identity[1]
            return link
        except BaseException:
            await _settled(self._disconnect_link())
            if client is not None and client.is_connected:
                with suppress(Exception):
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await client.disconnect()
            raise
        finally:
            self._connecting = False
            self._changed()

    def _notification(self, link: _Link, sender: BleakGATTCharacteristic, data: bytearray) -> None:
        if not self._current(link) or sender.handle != link.notifier.handle:
            return
        raw = bytes(data)
        _LOGGER.debug("GS notification on %s: %s", sender.uuid, raw.hex())
        packet = protocol.parse(raw)
        if (
            packet is None
            or packet.source != protocol.HOST
            or packet.destination != protocol.APP
            or packet.function != 0
            or packet.command != protocol.READ_ACK
            or link.pending is None
        ):
            return
        address, length, future = link.pending
        if (
            not future.done()
            and len(packet.payload) == length + 2
            and packet.payload[:2] == bytes((address, length))
        ):
            future.set_result(packet.payload)

    async def _write(self, link: _Link, factory: Callable[[], bytes]) -> None:
        async with self._write_lock:
            if not self._current(link):
                raise SofaError("disconnected")
            data = factory()
            _LOGGER.debug("GS write on %s: %s", protocol.WRITE, data.hex())

            async def send() -> None:
                try:
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await link.client.write_gatt_char(link.writer, data, response=False)
                except Exception as err:
                    raise SofaError("write") from err

            # A cancelled service call cannot release the lane ahead of its submitted write.
            await _settled(send())

    async def _query(self, link: _Link, address: int, length: int) -> bytes:
        if link.pending is not None:
            raise RuntimeError("Concurrent GS query outside the operation lock")
        future = asyncio.get_running_loop().create_future()
        link.pending = (address, length, future)
        try:
            await self._write(link, lambda: protocol.read_registers(address, length))
            try:
                async with asyncio.timeout(QUERY_TIMEOUT):
                    return await future
            except TimeoutError as err:
                raise SofaError("reply_timeout") from err
        finally:
            link.pending = None
            if not future.done():
                future.cancel()
            elif not future.cancelled():
                future.exception()  # Retrieve a disconnect exception even if a write failed first.

    async def _read_mode(self, link: _Link) -> int | None:
        # Keep the last confirmed mode visible while checking a fresh reply.
        # Movement admission still uses link.mode after this query succeeds.
        link.mode = None
        mode = protocol.operation_mode(await self._query(link, 0x73, 7))
        link.mode = link.reported_mode = mode
        return mode

    async def _status(self) -> _Link:
        link = await self._connect()
        await self._read_mode(link)
        if link.mode != 0:
            self.positions.invalidate("non_jog_mode")
        if link.mode not in (0, 1):
            self._enabled = False
        self.last_error = None
        self._changed()
        return link

    async def _failed(self, err: BaseException) -> None:
        self.last_error = err.code if isinstance(err, SofaError) else "connection"
        await _settled(self._disconnect_link())

    async def read_status(self) -> None:
        epoch = self._epoch
        async with self._operation_lock:
            self._check(epoch)
            try:
                await self._status()
                self._check(epoch)
            except BaseException as err:
                await self._failed(err)
                if isinstance(err, Exception) and not isinstance(err, SofaError):
                    raise SofaError("connection") from err
                raise

    async def enable_motion(self) -> None:
        epoch = self._epoch
        async with self._operation_lock:
            self._check(epoch)
            try:
                link = await self._status()
                self._check(epoch)
                if not self._current(link) or not link.serial:
                    raise SofaError("disconnected")
                if link.mode not in (0, 1):
                    raise SofaError("mode")
                self._enabled = True
                self._changed()
            except BaseException as err:
                await self._failed(err)
                if isinstance(err, Exception) and not isinstance(err, SofaError):
                    raise SofaError("connection") from err
                raise

    async def connect(self) -> None:
        """User-facing connect: identity/mode reads and ready controls in one step."""
        if self.busy:
            raise SofaError("hold_busy")
        await self.enable_motion()

    def _interrupt(self) -> None:
        self._epoch += 1
        if self._cancel is not None:
            self._cancel.set()
        self._changed()

    async def disable_motion(self) -> None:
        self._enabled = False
        self._pending_cover.cancel()
        self._interrupt()
        self._changed()
        # The active gesture releases before this returns. No neutral is sent if idle.
        async with self._operation_lock:
            pass

    async def set_reverse_directions(self, reverse: bool) -> None:
        """Change only local intent mapping, after an active gesture has released."""
        if type(reverse) is not bool:
            raise ValueError("Expected a boolean direction setting")
        self._enabled = False
        self._interrupt()
        self._changed()
        async with self._operation_lock:
            self._check()
            if reverse != self._reverse_directions:
                for section in self.positions.seats:
                    self.positions.configure(section, None, None)
            self._reverse_directions = reverse
            self._changed()

    async def set_operation_mode(self, mode: str) -> None:
        """Set a stationary sofa's mode once and keep an established connection ready."""
        if mode not in ("jog", "one_touch"):
            raise SofaError("mode_value")
        if self.busy:
            raise SofaError("mode_enabled")
        ready = self.motion_enabled
        self._enabled = False
        self._interrupt()
        epoch = self._epoch
        async with self._operation_lock:
            self._check(epoch)
            try:
                link = await self._status()
                self._check(epoch)
                target = 0 if mode == "jog" else 1
                if link.mode != target:
                    link.mode = None
                    await self._write(link, lambda: protocol.write_operation_mode(target))
                    for _ in range(MODE_VERIFY_ATTEMPTS):
                        await asyncio.sleep(MODE_VERIFY_DELAY)
                        self._check(epoch)
                        await self._read_mode(link)
                        if link.mode != 0:
                            self.positions.invalidate("non_jog_mode")
                        self._changed()
                        if link.mode == target:
                            break
                    else:
                        raise SofaError("mode_verify")
                self.last_error = None
                self._enabled = ready
                self._changed()
            except BaseException as err:
                await self._failed(err)
                if isinstance(err, Exception) and not isinstance(err, SofaError):
                    raise SofaError("connection") from err
                raise

    def validate_move(self, section: SeatSelection, direction: str, duration: float) -> int:
        section = freeze_selection(section)
        seats = (
            tuple(map(str, range(1, self.count + 1)))
            if section == "all"
            else ((section,) if isinstance(section, str) else section)
        )
        if (
            any(int(seat) > self.count for seat in seats)
            or direction not in ("extend", "retract")
            or type(duration) not in (int, float)
            or not isfinite(duration)
            or not 0.1 <= duration <= MAX_HOLD_SECONDS
        ):
            raise SofaError("invalid_move")
        return sum(1 << (int(seat) - 1) for seat in seats)

    def _state(self, link: _Link, mask: int, held: int, *, release: bool = False) -> bytes:
        result = protocol.sofa_state(link.sequence, mask, held, release=release)
        link.sequence = (link.sequence + 1) % 256
        return result

    async def _release(
        self,
        link: _Link,
        mask: int,
        *,
        event: bool,
        on_neutral: Callable[[], None] | None = None,
    ) -> None:
        start = asyncio.get_running_loop().time()
        for offset in range(0, RELEASE_MS, REFRESH_MS):
            await asyncio.sleep(max(0, start + offset / 1000 - asyncio.get_running_loop().time()))

            def neutral_frame() -> bytes:
                if on_neutral is not None:
                    on_neutral()
                return self._state(link, mask, 0, release=event)

            await self._write(link, neutral_frame)
        await asyncio.sleep(max(0, start + RELEASE_MS / 1000 - asyncio.get_running_loop().time()))
        link.sequence = 0

    def _position_idle(self) -> None:
        self._check()
        if self.busy:
            raise SofaError("position_idle")

    def configure_position(
        self, section: str, opening: float | None, closing: float | None
    ) -> None:
        self._position_idle()
        self.positions.configure(section, opening, closing)

    def reference_position(self, section: str) -> None:
        self._position_idle()
        self.positions.reference(section)

    def configure_endpoint_buffers(self, section: str, opening: float, closing: float) -> None:
        self._position_idle()
        self.positions.configure_buffers(section, opening, closing)

    def confirm_positions(self) -> None:
        self._position_idle()
        self.positions.confirm_unchanged()

    def invalidate_positions(self) -> None:
        self.positions.invalidate("remote_or_app_used")

    async def move_to_position(self, section: str, target: float) -> None:
        target = target_percent(target)
        self._check()
        mask = self.validate_move(section, "extend", 0.1)
        seat = self.positions.seat(section)  # Exactly one original controller ID.
        if not self.motion_enabled:
            raise SofaError("motion_disabled")
        if self.operation_mode != 0:
            raise SofaError("jog_required")
        if self.busy:
            raise SofaError("hold_busy")
        if target in (0, 100):
            await self._endpoint_position(section, target, auto_connect=False)
            return
        plan = self.positions.plan(section, target)
        if plan is None:
            return
        await self._move(
            mask,
            plan[0],
            plan[1],
            self._epoch,
            allowed_modes=(0,),
            position_target=(section, target, seat.generation),
        )

    async def cover_to_position(self, section: str, target: float) -> None:
        """One cover request owns connection setup and its subsequent Jog move.

        Rapid repeats, such as an Apple Home slider, wait briefly and run only
        the latest percentage.
        """
        target = target_percent(target)
        self._check()
        self.validate_move(section, "extend", 0.1)
        self.positions.seat(section)
        if self._all_cover_depth:
            return
        await self._settle_cover_position(section, target)

    async def _settle_cover_position(self, scope: str, target: float) -> None:
        seq = self._pending_cover.replace(scope, target)
        await asyncio.sleep(COVER_POSITION_SETTLE_SECONDS)
        claimed = self._pending_cover.claim(seq)
        if claimed is None:
            return
        scope, target = claimed
        await self._execute_cover_position(seq, scope, target)

    async def _execute_cover_position(self, seq: int, scope: str, target: float) -> None:
        self._check()
        if scope != "all" and self._all_cover_depth:
            return
        if self._cover_position_running:
            self._interrupt()
            while self._cover_position_running:
                await asyncio.sleep(0.02)
                self._check()
                if not self._pending_cover.current(scope, seq):
                    return
        if not self._pending_cover.current(scope, seq):
            return
        if scope == "all":
            await self._cover_all_to_position_now(seq, target)
            return
        await self._cover_section_now(seq, scope, target)

    def _cover_still_requested(self, scope: str, seq: int) -> bool:
        return self._pending_cover.current(scope, seq)

    async def _cover_section_now(self, seq: int, section: str, target: float) -> None:
        self._check()
        if not self._cover_still_requested(section, seq):
            return
        mask = self.validate_move(section, "extend", 0.1)
        seat = self.positions.seat(section)
        if self.busy:
            raise SofaError("hold_busy")
        self._cover_position_running = True
        try:
            if not self._cover_still_requested(section, seq):
                return
            if target in (0, 100):
                await self._endpoint_position(section, target, auto_connect=True)
                return
            plan = self.positions.plan(section, target)
            if plan is None:
                return
            if not self._cover_still_requested(section, seq):
                return
            await self._move(
                mask,
                plan[0],
                plan[1],
                self._epoch,
                allowed_modes=(0,),
                position_target=(section, target, seat.generation),
                auto_connect=True,
            )
        finally:
            self._cover_position_running = False

    async def _endpoint_position(self, section: str, target: float, *, auto_connect: bool) -> None:
        plan = self.positions.endpoint_target((section,), target)
        stage = self.positions.next_endpoint_stage(plan)
        assert stage is not None
        await self._move(
            stage.mask,
            stage.direction,
            stage.seconds,
            self._epoch,
            allowed_modes=(0,),
            auto_connect=auto_connect,
            endpoint_target=plan,
        )

    async def move(self, section: SeatSelection, direction: str, duration: float) -> None:
        if self.calibration_reserved:
            raise SofaError("calibration_busy")
        mask = self.validate_move(section, direction, duration)
        await self._move(mask, direction, duration, self._epoch, allowed_modes=(0,))

    async def cover_all_to_position(self, target: float) -> None:
        """Coordinate calibrated batches without changing a mask during a hold."""
        target = target_percent(target)
        self._check()
        self._all_cover_depth += 1
        try:
            await self._settle_cover_position("all", target)
        finally:
            self._all_cover_depth -= 1

    async def _cover_all_to_position_now(self, seq: int, target: float) -> None:
        self._check()
        if not self._cover_still_requested("all", seq):
            return
        if self.busy:
            raise SofaError("hold_busy")
        self._cover_position_running = True
        try:
            await self._cover_all_batches(seq, target)
        finally:
            self._cover_position_running = False

    async def _cover_all_batches(self, seq: int, target: float) -> None:
        plan: GroupPositionTarget | EndpointTarget
        if target in (0, 100):
            plan = self.positions.endpoint_target(tuple(self.positions.seats), target)
        else:
            plan = self.positions.group_target(target)
        stage = (
            self.positions.next_endpoint_stage(plan)
            if isinstance(plan, EndpointTarget)
            else self.positions.next_group_stage(plan)
        )
        if stage is None:
            return
        if not self._cover_still_requested("all", seq):
            return
        epoch = self._epoch
        admission: HoldAdmission | None = None
        stages = 0
        self._group_target = plan
        self._group_direction = stage.direction
        try:
            self._changed()
            while stage is not None:
                self._check(epoch)
                # Each completed batch retires at least its shortest participant.
                if stages >= self.count:
                    raise SofaError("position_small")
                self._group_direction = stage.direction
                self._changed()
                await self._move(
                    stage.mask,
                    stage.direction,
                    stage.seconds,
                    epoch,
                    allowed_modes=(0,),
                    admission=admission,
                    group_target=plan if isinstance(plan, GroupPositionTarget) else None,
                    endpoint_target=plan if isinstance(plan, EndpointTarget) else None,
                    auto_connect=admission is None,
                )
                self._check(epoch)
                stages += 1
                if admission is None:
                    if self._link is None:
                        raise SofaError("disconnected")
                    admission = HoldAdmission(epoch, self._link)
                stage = (
                    self.positions.next_endpoint_stage(plan)
                    if isinstance(plan, EndpointTarget)
                    else self.positions.next_group_stage(plan)
                )
                if stage is not None:
                    self._group_direction = stage.direction
                    self._changed()
        except SofaError as err:
            if err.code != "stopped":
                raise
        finally:
            self._group_target = None
            self._group_direction = None
            self._changed()

    async def press(self, section: SeatSelection, direction: str) -> None:
        """One native button press: jog tap, or firmware start/interrupt in mode 1."""
        mask = self.validate_move(section, direction, TAP_SECONDS)
        if self.busy:
            raise SofaError("hold_busy")
        await self._move(mask, direction, TAP_SECONDS, self._epoch, allowed_modes=(0, 1))

    def prepare_hold(self, section: SeatSelection, direction: str) -> HoldAdmission:
        self.validate_move(section, direction, TAP_SECONDS)
        self._check()
        if not self.motion_enabled or self._link is None:
            raise SofaError("motion_disabled")
        if self.busy:
            raise SofaError("hold_busy")
        if self._link.mode != 0:
            raise SofaError("jog_required")
        return HoldAdmission(self._epoch, self._link)

    async def hold(
        self, section: SeatSelection, direction: str, admission: HoldAdmission, lease: MotionLease
    ) -> None:
        mask = self.validate_move(section, direction, TAP_SECONDS)
        await self._move(
            mask,
            direction,
            HOLD_MAX_SECONDS,
            admission.epoch,
            allowed_modes=(0,),
            admission=admission,
            lease=lease,
        )

    def prepare_calibration(self, section: str) -> HoldAdmission:
        self.positions.seat(section)
        self.validate_move(section, "extend", TAP_SECONDS)
        self._check()
        if not self.motion_enabled or self._link is None:
            raise SofaError("motion_disabled")
        if self.busy:
            raise SofaError("hold_busy")
        if self._link.mode not in (0, 1):
            raise SofaError("mode")
        return HoldAdmission(self._epoch, self._link)

    async def calibration_press(
        self,
        section: str,
        direction: str,
        admission: HoldAdmission,
        lease: MotionLease,
        timing: MotionTiming,
    ) -> None:
        """One native pulse; travel outlives its cleared held bits in mode 1."""
        mask = self.validate_move(section, direction, TAP_SECONDS)
        if not self.calibration_reserved:
            raise SofaError("calibration_token")
        await self._move(
            mask,
            direction,
            TAP_SECONDS,
            admission.epoch,
            allowed_modes=(1,),
            admission=admission,
            lease=lease,
            timing=timing,
            calibrating=True,
        )

    async def calibration_move(
        self,
        section: str,
        direction: str,
        admission: HoldAdmission,
        lease: MotionLease,
        timing: MotionTiming,
    ) -> None:
        mask = self.validate_move(section, direction, TAP_SECONDS)
        if not self.calibration_reserved:
            raise SofaError("calibration_token")
        await self._move(
            mask,
            direction,
            MAX_TRAVEL_SECONDS,
            admission.epoch,
            allowed_modes=(0,),
            admission=admission,
            lease=lease,
            timing=timing,
            calibrating=True,
        )

    async def _move(
        self,
        mask: int,
        direction: str,
        duration: float,
        epoch: int,
        *,
        allowed_modes: tuple[int, ...],
        admission: HoldAdmission | None = None,
        lease: MotionLease | None = None,
        position_target: tuple[str, float, int] | None = None,
        timing: MotionTiming | None = None,
        calibrating: bool = False,
        auto_connect: bool = False,
        group_target: GroupPositionTarget | None = None,
        endpoint_target: EndpointTarget | None = None,
    ) -> None:
        reservation = endpoint_target if endpoint_target is not None else group_target
        if self.group_running and reservation is not self._group_target:
            raise SofaError("hold_busy")
        if self.calibration_reserved and not calibrating:
            raise SofaError("calibration_busy")
        if lease is not None and not lease.valid():
            return
        async with self._operation_lock:
            self._check(epoch)
            if auto_connect and not self.motion_enabled:
                try:
                    link = await self._status()
                    self._check(epoch)
                    if link.mode != 0:
                        raise SofaError("jog_required")
                    if not self.verified:
                        raise SofaError("identity")
                    self._enabled = True
                    self._changed()
                except BaseException as err:
                    await self._failed(err)
                    if isinstance(err, Exception) and not isinstance(err, SofaError):
                        raise SofaError("connection") from err
                    raise
            if not self.motion_enabled or self._link is None:
                raise SofaError("motion_disabled")
            if admission is not None and self._link is not admission.link:
                raise SofaError("disconnected")
            link = self._link
            cancel = self._cancel = lease.cancel if lease is not None else asyncio.Event()
            submitted = False
            failure: BaseException | None = None
            self.release_failed = False
            self.moving = True
            started: float | None = None
            ended: float | None = None
            tracked: TrackedMove | None = None
            self._changed()

            def neutral_started() -> None:
                nonlocal ended
                if ended is None:
                    ended = asyncio.get_running_loop().time()
                    if timing is not None:
                        timing.ended = ended

            try:
                await self._read_mode(link)
                self._check(epoch)
                if link.mode != 0 and not (
                    calibrating and allowed_modes == (1,) and link.mode == 1
                ):
                    self.positions.invalidate("non_jog_mode")
                if link.mode not in allowed_modes:
                    raise SofaError("jog_required" if allowed_modes == (0,) else "mode")
                if group_target is not None:
                    self.positions.validate_group(group_target)
                if endpoint_target is not None:
                    self.positions.validate_endpoint(endpoint_target)
                if lease is not None and not lease.valid():
                    return
                if position_target is not None:
                    section, target, generation = position_target
                    if self.positions.seat(section).generation != generation:
                        raise SofaError("position_unknown")
                    plan = self.positions.plan(section, target)
                    if plan is None:
                        return
                    direction, duration = plan
                deadline = asyncio.get_running_loop().time() + duration
                if lease is not None:
                    deadline = min(deadline, lease.deadline)
                held = protocol.UNFOLD if direction == "extend" else protocol.FOLD
                if self._reverse_directions:
                    held = protocol.FOLD if held == protocol.UNFOLD else protocol.UNFOLD

                def held_frame() -> bytes:
                    nonlocal submitted, started, tracked, deadline
                    if (
                        cancel.is_set()
                        or asyncio.get_running_loop().time() >= deadline
                        or (lease is not None and not lease.valid())
                    ):
                        raise SofaError("stopped")
                    if group_target is not None:
                        self.positions.validate_group(group_target)
                    if endpoint_target is not None:
                        self.positions.validate_endpoint(endpoint_target)
                    if not submitted:
                        if (
                            position_target is not None
                            and self.positions.seat(position_target[0]).generation
                            != position_target[2]
                        ):
                            raise SofaError("position_unknown")
                        started = asyncio.get_running_loop().time()
                        if timing is not None:
                            timing.started = started
                        deadline = started + duration
                        if lease is not None:
                            deadline = min(deadline, lease.deadline)
                        if link.mode == 0:
                            if endpoint_target is not None:
                                self.positions.begin_endpoint(endpoint_target, mask)
                            else:
                                tracked = self.positions.begin(mask, direction)
                            self.active_movement = (mask, direction)
                            self._changed()
                    if group_target is not None:
                        self._check(epoch)
                        self.positions.validate_group(group_target)
                    if endpoint_target is not None:
                        self._check(epoch)
                        self.positions.validate_endpoint(endpoint_target)
                    submitted = True
                    return self._state(link, mask, held)

                while (
                    not cancel.is_set()
                    and asyncio.get_running_loop().time() < deadline
                    and (lease is None or lease.valid())
                ):
                    tick = asyncio.get_running_loop().time()
                    await self._write(link, held_frame)
                    if submitted and started is not None:
                        elapsed = max(0.0, asyncio.get_running_loop().time() - started)
                        if tracked is not None:
                            self.positions.progress(tracked, elapsed)
                        elif endpoint_target is not None:
                            self.positions.progress_endpoint(endpoint_target, mask, elapsed)
                    wait = min(
                        deadline - asyncio.get_running_loop().time(),
                        REFRESH_MS / 1000 - (asyncio.get_running_loop().time() - tick),
                    )
                    if lease is not None:
                        wait = min(wait, lease.expires - asyncio.get_running_loop().time())
                    if wait > 0:
                        with suppress(TimeoutError):
                            async with asyncio.timeout(wait):
                                await cancel.wait()
            except BaseException as err:
                if not (isinstance(err, SofaError) and err.code == "stopped"):
                    failure = err
            finally:
                if submitted:
                    try:
                        await _settled(
                            self._release(link, mask, event=True, on_neutral=neutral_started)
                        )
                    except BaseException as err:
                        self.release_failed = True
                        _LOGGER.warning(
                            "GS release failed; physical stop is unverified", exc_info=True
                        )
                        if failure is None:
                            failure = err
                self.moving = False
                self.active_movement = None
                if timing is not None:
                    timing.completed = submitted and failure is None and ended is not None
                if submitted:
                    if endpoint_target is not None and failure is None:
                        if not self._current(link):
                            failure = SofaError("disconnected")
                        elif epoch == self._epoch and not cancel.is_set():
                            assert started is not None and ended is not None
                            try:
                                self.positions.finish_endpoint(
                                    endpoint_target, mask, max(0.0, ended - started)
                                )
                            except SofaError as err:
                                failure = err
                        elif cancel.is_set() or epoch != self._epoch:
                            self.positions.release_endpoint_progress(endpoint_target)
                    elif (
                        failure is None
                        and tracked is not None
                        and started is not None
                        and ended is not None
                    ):
                        self.positions.finish(tracked, max(0.0, ended - started))
                    if failure is not None:
                        self.positions.invalidate("movement_or_release_failed")
                self._cancel = None
                if failure is not None:
                    await self._failed(failure)
                self._changed()
            if failure is not None:
                if isinstance(failure, SofaError) and failure.code == "stopped":
                    return
                raise failure

    async def stop(self) -> None:
        self._pending_cover.cancel()
        self._interrupt()
        async with self._operation_lock:
            # Never reconnect an old gesture or send to an unverified receiver.
            if self._closed or not self.verified or self._link is None:
                return
            if self._link.mode == 1:
                raise SofaError("one_touch_stop")
            try:
                await _settled(self._release(self._link, (1 << self.count) - 1, event=False))
            except BaseException as err:
                self.release_failed = True
                self.positions.invalidate("release_failed")
                await self._failed(err)
                raise

    async def disconnect(self) -> None:
        self._enabled = False
        self._pending_cover.cancel()
        self._interrupt()
        self._changed()
        async with self._operation_lock:
            await _settled(self._disconnect_link())

    async def close(self) -> None:
        self._closed = True
        await self.disconnect()
        self._listeners.clear()
