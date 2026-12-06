"""Connection-owned calibration: leased Jog movement or native One-touch pulses."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field

from .controller import HoldAdmission, MotionLease, MotionTiming, SofaController, _settled
from .errors import SofaError
from .holds import TaskFactory
from .position import MAX_TRAVEL_SECONDS, travel_seconds

LEASE_SECONDS = 1.0
SESSION_SECONDS = 600.0


@dataclass(slots=True)
class _Session:
    owner: object
    token: str
    section: str
    admission: HoldAdmission
    generation: int
    expires: float
    deadline: float
    mode: int
    stage: str = "ready_home"
    revision: int = 0
    sequence: int = 0
    opening: float | None = None
    closing: float | None = None
    cancelled: bool = False
    endpoint: float | None = None
    lease: MotionLease | None = None
    timing: MotionTiming = field(default_factory=MotionTiming)
    task: asyncio.Task[None] | None = None
    timer: asyncio.TimerHandle | None = None


class CalibrationManager:
    def __init__(self, controller: SofaController, create_task: TaskFactory) -> None:
        self.controller = controller
        self._create_task = create_task
        self._session: _Session | None = None
        self._owners: dict[object, Callable[[], None]] = {}
        self._closed = False
        self.last_error: str | None = None
        self._unsubscribe = controller.add_listener(self._on_changed)

    @property
    def active(self) -> bool:
        return self._session is not None

    def bind_owner(self, owner: object, unbind: Callable[[], None]) -> None:
        self._owners.setdefault(owner, unbind)

    def _valid(self, session: _Session) -> bool:
        now = asyncio.get_running_loop().time()
        return (
            not self._closed
            and not session.cancelled
            and now < min(session.expires, session.deadline)
            and self.controller.motion_enabled
            and self.controller._epoch == session.admission.epoch
            and self.controller._link is session.admission.link
            and self.controller.positions.seat(session.section).generation == session.generation
            and (
                self.controller.operation_mode == session.mode
                or (
                    session.task is not None
                    and not session.task.done()
                    and self.controller.operation_mode is None
                )
            )
        )

    def _get(self, owner: object, token: str, phase: str | None = None) -> _Session:
        session = self._session
        if session is None or session.owner is not owner or session.token != token:
            raise SofaError("calibration_token")
        if not self._valid(session):
            self._abort(session, "calibration_interrupted")
            raise SofaError("calibration_interrupted")
        if phase is not None and session.stage != phase:
            raise SofaError("calibration_stage")
        return session

    def _status(self, session: _Session) -> dict[str, object]:
        started = session.timing.started
        now = asyncio.get_running_loop().time()
        return {
            "section": session.section,
            "mode": "one_touch" if session.mode == 1 else "jog",
            "stage": session.stage,
            "revision": session.revision,
            "opening_seconds": session.opening,
            "closing_seconds": session.closing,
            "elapsed": 0.0 if started is None else round((session.endpoint or now) - started, 1),
            "can_reach": session.stage in ("homing", "opening", "closing")
            and started is not None
            and session.lease is not None
            and session.lease.valid()
            and session.task is not None
            and (not session.task.done() or (session.mode == 1 and session.timing.completed)),
        }

    def begin(self, owner: object, section: str) -> dict[str, object]:
        if self._closed:
            raise SofaError("closed")
        if self.active:
            raise SofaError("calibration_busy")
        self.controller.positions.seat(section)
        admission = self.controller.prepare_calibration(section)
        mode = self.controller.operation_mode
        assert mode in (0, 1)
        if mode == 1:
            self.controller.positions.invalidate("one_touch_calibrating")
        else:
            self.controller.positions.invalidate_seat(section, "calibrating")
        now = asyncio.get_running_loop().time()
        session = self._session = _Session(
            owner,
            secrets.token_urlsafe(24),
            section,
            admission,
            self.controller.positions.seat(section).generation,
            now + LEASE_SECONDS,
            now + SESSION_SECONDS,
            mode,
        )
        self.controller.calibration_reserved = True
        self.last_error = None
        self._schedule(session)
        self.controller._changed()
        return {"token": session.token, **self._status(session)}

    def _stage(self, session: _Session, stage: str) -> dict[str, object]:
        session.stage = stage
        session.revision += 1
        self.controller._changed()
        return self._status(session)

    def confirm_closed(self, owner: object, token: str, phase: str) -> dict[str, object]:
        session = self._get(owner, token, phase)
        if phase != "ready_home":
            raise SofaError("calibration_stage")
        return self._stage(session, "ready_open")

    def start(self, owner: object, token: str, phase: str) -> dict[str, object]:
        session = self._get(owner, token, phase)
        stage = {"ready_home": "homing", "ready_open": "opening", "ready_close": "closing"}.get(
            phase
        )
        if stage is None:
            raise SofaError("calibration_stage")
        if self.controller._operation_lock.locked() or self.controller.hold_reserved:
            raise SofaError("hold_busy")
        now = asyncio.get_running_loop().time()
        session.lease = MotionLease(
            session.expires, min(now + MAX_TRAVEL_SECONDS, session.deadline)
        )
        session.timing = MotionTiming()
        session.endpoint = None
        session.stage = stage
        session.revision += 1
        direction = "extend" if stage == "opening" else "retract"
        runner = self._run(session, direction)
        try:
            session.task = self._create_task(runner)
        except BaseException:
            runner.close()
            self._abort(session, "calibration_interrupted")
            raise
        self._schedule(session)
        self.controller._changed()
        return self._status(session)

    async def _run(self, session: _Session, direction: str) -> None:
        assert session.lease is not None
        try:
            move = (
                self.controller.calibration_press
                if session.mode == 1
                else self.controller.calibration_move
            )
            await move(session.section, direction, session.admission, session.lease, session.timing)
        except BaseException:
            self._abort(session, "calibration_interrupted")
        finally:
            if (session.mode == 0 and session.endpoint is None) or not session.timing.completed:
                self._abort(session, "calibration_interrupted")
            if session.cancelled:
                self._dispose(session)

    async def reached(self, owner: object, token: str, phase: str) -> dict[str, object]:
        session = self._get(owner, token, phase)
        if phase not in ("homing", "opening", "closing"):
            raise SofaError("calibration_stage")
        lease, task, started = session.lease, session.task, session.timing.started
        if (
            lease is None
            or task is None
            or started is None
            or not lease.valid()
            or (task.done() and (session.mode == 0 or not session.timing.completed))
        ):
            self._abort(session, "calibration_measurement")
            raise SofaError("calibration_measurement")
        # Measure the endpoint tap received by HA, not release-tail cleanup time.
        session.endpoint = asyncio.get_running_loop().time()
        endpoint_stage = "recording" if session.mode == 1 else "stopping"
        self._stage(session, endpoint_stage)
        if session.mode == 0:
            lease.cancel.set()
        self._schedule(session)

        async def finish() -> None:
            await asyncio.gather(task, return_exceptions=True)

        try:
            await _settled(finish())
            self._get(owner, token, endpoint_stage)
            if not session.timing.completed:
                raise SofaError("calibration_measurement")
            if phase != "homing":
                try:
                    seconds = travel_seconds(session.endpoint - started)
                except SofaError as err:
                    raise SofaError("calibration_measurement") from err
                if phase == "opening":
                    session.opening = round(seconds, 1)
                else:
                    session.closing = round(seconds, 1)
            session.task = None
            session.lease = None
            session.timing = MotionTiming()
            session.endpoint = None
            self._schedule(session)
            return self._stage(
                session,
                {"homing": "ready_open", "opening": "ready_close", "closing": "review"}[phase],
            )
        except BaseException:
            self._abort(session, "calibration_measurement")
            raise

    def renew(self, owner: object, token: str, sequence: int) -> dict[str, object]:
        session = self._get(owner, token)
        if type(sequence) is not int or sequence <= session.sequence:
            raise SofaError("calibration_token")
        session.sequence = sequence
        session.expires = min(asyncio.get_running_loop().time() + LEASE_SECONDS, session.deadline)
        if session.lease is not None and session.stage in ("homing", "opening", "closing"):
            if not session.lease.valid():
                self._abort(session, "calibration_interrupted")
                raise SofaError("calibration_interrupted")
            session.lease.expires = min(session.expires, session.lease.deadline)
        self._schedule(session)
        return self._status(session)

    async def save(self, owner: object, token: str, phase: str) -> dict[str, object]:
        session = self._get(owner, token, phase)
        if (
            phase != "review"
            or session.task is not None
            or session.opening is None
            or session.closing is None
        ):
            raise SofaError("calibration_stage")
        opening, closing = travel_seconds(session.opening), travel_seconds(session.closing)
        result = self._status(session)
        # Fence old prepared gestures while keeping the established connection ready.
        self._dispose(session)
        self.controller._interrupt()
        self.controller.configure_position(session.section, opening, closing)
        self.controller.reference_position(session.section)
        return {**result, "stage": "saved", "revision": session.revision + 1}

    def _schedule(self, session: _Session) -> None:
        if session.timer:
            session.timer.cancel()
        deadline = min(session.expires, session.deadline)
        if session.lease is not None and session.stage in ("homing", "opening", "closing"):
            deadline = min(deadline, session.lease.deadline)
        session.timer = asyncio.get_running_loop().call_at(
            deadline, self._abort, session, "calibration_interrupted"
        )

    def _on_changed(self) -> None:
        session = self._session
        if session is not None and not session.cancelled and not self._valid(session):
            self._abort(session, "calibration_interrupted")

    def _abort(self, session: _Session, error: str | None) -> None:
        if self._session is not session or session.cancelled:
            return
        session.cancelled = True
        if error is not None:
            self.last_error = error
        if session.timer:
            session.timer.cancel()
        if session.lease:
            session.lease.cancel.set()
        if session.task is None or session.task.done():
            self._dispose(session)

    def _dispose(self, session: _Session) -> None:
        if self._session is not session:
            return
        if session.timer:
            session.timer.cancel()
        self._session = None
        self.controller.calibration_reserved = False
        unbind = self._owners.pop(session.owner, None)
        if unbind:
            unbind()
        self.controller._changed()

    def cancel(self, owner: object, token: str) -> None:
        session = self._session
        if session is not None and session.owner is owner and session.token == token:
            self._abort(session, None)

    def release_owner(self, owner: object) -> None:
        session = self._session
        if session is not None and session.owner is owner:
            self._abort(session, None)

    async def stop(self) -> None:
        session = self._session
        if session is None:
            return
        self._abort(session, None)
        if session.task is not None:
            task = session.task

            async def finish() -> None:
                await asyncio.gather(task, return_exceptions=True)

            await _settled(finish())

    async def close(self) -> None:
        self._closed = True
        await self.stop()
        self._unsubscribe()
        for unbind in tuple(self._owners.values()):
            unbind()
        self._owners.clear()
