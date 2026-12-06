"""Short, browser-owned jog leases. Tokens are prepared once and never resurrected."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from .const import HOLD_LEASE_SECONDS, HOLD_MAX_SECONDS, HOLD_PREPARE_SECONDS
from .controller import HoldAdmission, MotionLease, SofaController, _settled
from .errors import SofaError
from .selection import SeatSelection, freeze_selection

type TaskFactory = Callable[[Coroutine[Any, Any, None]], asyncio.Task[None]]


@dataclass(slots=True)
class _Prepared:
    owner: object
    section: str | tuple[str, ...]
    direction: str
    admission: HoldAdmission
    expires: float


@dataclass(slots=True)
class _Session:
    token: str
    prepared: _Prepared
    lease: MotionLease
    sequence: int = 0
    timer: asyncio.TimerHandle | None = None
    task: asyncio.Task[None] | None = None


class HoldManager:
    def __init__(self, controller: SofaController, create_task: TaskFactory) -> None:
        self.controller = controller
        self._create_task = create_task
        self._prepared: dict[str, _Prepared] = {}
        self._active: _Session | None = None
        self._owners: dict[object, Callable[[], None]] = {}
        self._closed = False
        self.last_error: str | None = None

    @property
    def active(self) -> bool:
        return self._active is not None

    def bind_owner(self, owner: object, unbind: Callable[[], None]) -> None:
        self._owners.setdefault(owner, unbind)

    def prepare(self, owner: object, section: SeatSelection, direction: str) -> str:
        if self._closed:
            raise SofaError("closed")
        section = freeze_selection(section)
        admission = self.controller.prepare_hold(section, direction)
        now = asyncio.get_running_loop().time()
        self._prepared = {
            key: value for key, value in self._prepared.items() if value.expires > now
        }
        if self.active or len(self._prepared) >= 64:
            raise SofaError("hold_busy")
        token = secrets.token_urlsafe(24)
        self._prepared[token] = _Prepared(
            owner, section, direction, admission, now + HOLD_PREPARE_SECONDS
        )
        return token

    def start(self, owner: object, token: str) -> None:
        if self._closed:
            raise SofaError("closed")
        if self._active is not None and self._active.token == token:
            if self._active.prepared.owner is owner and self._active.lease.valid():
                return  # Idempotent, but not a lease renewal.
            raise SofaError("hold_token")
        prepared = self._prepared.get(token)
        now = asyncio.get_running_loop().time()
        if prepared is None or prepared.owner is not owner or prepared.expires <= now:
            raise SofaError("hold_token")
        if self.active:
            raise SofaError("hold_busy")
        current = self.controller.prepare_hold(prepared.section, prepared.direction)
        if current.epoch != prepared.admission.epoch or current.link is not prepared.admission.link:
            self._prepared.pop(token, None)
            raise SofaError("hold_token")
        self._prepared.pop(token)
        lease = MotionLease(now + HOLD_LEASE_SECONDS, now + HOLD_MAX_SECONDS)
        session = self._active = _Session(token, prepared, lease)
        self.controller.hold_reserved = True
        self.last_error = None
        self._schedule(session)
        session.task = self._create_task(self._run(session))
        self.controller._changed()

    def _schedule(self, session: _Session) -> None:
        if session.timer:
            session.timer.cancel()
        session.timer = asyncio.get_running_loop().call_at(
            min(session.lease.expires, session.lease.deadline), self._expire, session
        )

    def _expire(self, session: _Session) -> None:
        if self._active is session:
            session.lease.cancel.set()

    def renew(self, owner: object, token: str, sequence: int) -> None:
        session = self._active
        if (
            self._closed
            or session is None
            or session.token != token
            or session.prepared.owner is not owner
            or not session.lease.valid()
            or type(sequence) is not int
            or sequence <= session.sequence
        ):
            raise SofaError("hold_token")
        session.sequence = sequence
        session.lease.expires = min(
            asyncio.get_running_loop().time() + HOLD_LEASE_SECONDS, session.lease.deadline
        )
        self._schedule(session)

    def release(self, owner: object, token: str) -> None:
        prepared = self._prepared.get(token)
        if prepared is not None and prepared.owner is owner:
            self._prepared.pop(token)
        session = self._active
        if session is not None and session.token == token and session.prepared.owner is owner:
            session.lease.cancel.set()
            if session.timer:
                session.timer.cancel()

    def release_owner(self, owner: object) -> None:
        self._owners.pop(owner, None)
        self._prepared = {
            key: value for key, value in self._prepared.items() if value.owner is not owner
        }
        if self._active is not None and self._active.prepared.owner is owner:
            self.release(owner, self._active.token)

    async def _run(self, session: _Session) -> None:
        try:
            await self.controller.hold(
                session.prepared.section,
                session.prepared.direction,
                session.prepared.admission,
                session.lease,
            )
        except SofaError as err:
            self.last_error = str(err)
        finally:
            session.lease.cancel.set()
            if session.timer:
                session.timer.cancel()
            if self._active is session:
                self._active = None
                self.controller.hold_reserved = False
            self.controller._changed()

    async def stop(self) -> None:
        self._prepared.clear()
        session = self._active
        if session is not None:
            session.lease.cancel.set()
            if session.timer:
                session.timer.cancel()
            if session.task is not None:
                task = session.task

                async def finish() -> None:
                    await asyncio.gather(task, return_exceptions=True)

                await _settled(finish())

    async def close(self) -> None:
        self._closed = True
        await self.stop()
        for unbind in self._owners.values():
            unbind()
        self._owners.clear()
