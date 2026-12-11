"""Software travel-time estimates, keyed by original controller section IDs."""

from collections.abc import Callable
from dataclasses import dataclass, field
from math import isfinite

from .errors import SofaError

MAX_TRAVEL_SECONDS = 60.0
MAX_ENDPOINT_BUFFER_SECONDS = 10.0
MAX_ENDPOINT_SECONDS = MAX_TRAVEL_SECONDS + MAX_ENDPOINT_BUFFER_SECONDS
MIN_MOVE_SECONDS = 0.1


def travel_seconds(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not 1 <= value <= MAX_TRAVEL_SECONDS
        or not isfinite(value)
    ):
        raise SofaError("position_calibration")
    return float(value)


def target_percent(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not 0 <= value <= 100
        or not isfinite(value)
    ):
        raise SofaError("position_target")
    return float(value)


def endpoint_buffer_seconds(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or not 0 <= value <= MAX_ENDPOINT_BUFFER_SECONDS
    ):
        raise SofaError("endpoint_buffer")
    return float(value)


@dataclass(slots=True)
class SeatEstimate:
    opening: float | None = None
    closing: float | None = None
    percent: float | None = None
    state: str = "not_calibrated"
    reason: str | None = "not_calibrated"
    generation: int = 0
    opening_buffer: float = 0.0
    closing_buffer: float = 0.0

    @property
    def calibrated(self) -> bool:
        return self.opening is not None and self.closing is not None

    def attributes(self) -> dict[str, object]:
        return {
            "estimated": True,
            "estimate_state": self.state,
            "estimate_reason": self.reason,
            "last_estimate": self.percent,
            "opening_seconds": self.opening,
            "closing_seconds": self.closing,
            "opening_buffer_seconds": self.opening_buffer,
            "closing_buffer_seconds": self.closing_buffer,
        }


@dataclass(frozen=True, slots=True)
class TrackedMove:
    direction: str
    generations: dict[str, int]
    starts: dict[str, float]


@dataclass(frozen=True, slots=True)
class GroupPositionTarget:
    percent: float
    directions: dict[str, str]
    generations: dict[str, int]


@dataclass(frozen=True, slots=True)
class PositionStage:
    mask: int
    direction: str
    seconds: float


@dataclass(slots=True)
class EndpointTarget:
    percent: float
    seconds: dict[str, float]
    generations: dict[str, int]
    elapsed: dict[str, float] = field(default_factory=dict)
    started: set[str] = field(default_factory=set)
    starts: dict[str, float] = field(default_factory=dict)


class PositionEstimates:
    def __init__(self, count: int, changed: Callable[[], None]) -> None:
        self.seats = {str(i): SeatEstimate() for i in range(1, count + 1)}
        self._changed = changed

    def seat(self, section: str) -> SeatEstimate:
        if not isinstance(section, str) or section not in self.seats:
            raise SofaError("invalid_move")
        return self.seats[section]

    def configure(self, section: str, opening: float | None, closing: float | None) -> None:
        seat = self.seat(section)
        opening = None if opening is None else travel_seconds(opening)
        closing = None if closing is None else travel_seconds(closing)
        if (opening, closing) == (seat.opening, seat.closing):
            return
        seat.opening, seat.closing = opening, closing
        seat.generation += 1
        seat.state = "unknown" if seat.calibrated else "not_calibrated"
        seat.reason = "calibration_changed"
        self._changed()

    def reference(self, section: str) -> None:
        seat = self.seat(section)
        if not seat.calibrated:
            raise SofaError("position_calibration")
        seat.percent, seat.state, seat.reason = 0.0, "tracking", None
        seat.generation += 1
        self._changed()

    def configure_buffers(self, section: str, opening: float, closing: float) -> None:
        seat = self.seat(section)
        opening, closing = endpoint_buffer_seconds(opening), endpoint_buffer_seconds(closing)
        if (opening, closing) == (seat.opening_buffer, seat.closing_buffer):
            return
        seat.opening_buffer, seat.closing_buffer = opening, closing
        seat.generation += 1
        self._changed()

    def confirm_unchanged(self) -> None:
        for seat in self.seats.values():
            if seat.calibrated and seat.state == "unconfirmed" and seat.percent is not None:
                seat.state, seat.reason = "tracking", None
                seat.generation += 1
        self._changed()

    def invalidate(self, reason: str, *, unconfirmed: bool = False) -> None:
        for seat in self.seats.values():
            if unconfirmed and seat.state != "tracking":
                continue
            seat.generation += 1
            seat.state = (
                ("unconfirmed" if unconfirmed else "unknown")
                if seat.calibrated
                else "not_calibrated"
            )
            seat.reason = reason
        self._changed()

    def invalidate_seat(self, section: str, reason: str) -> None:
        seat = self.seat(section)
        seat.generation += 1
        seat.state = "unknown" if seat.calibrated else "not_calibrated"
        seat.reason = reason
        self._changed()

    def plan(self, section: str, target: float) -> tuple[str, float] | None:
        target = target_percent(target)
        seat = self.seat(section)
        if not seat.calibrated:
            raise SofaError("position_calibration")
        if seat.state != "tracking" or seat.percent is None:
            raise SofaError("position_unknown")
        difference = target - seat.percent
        if abs(difference) < 1e-9:
            return None
        full = seat.opening if difference > 0 else seat.closing
        assert full is not None
        seconds = abs(difference) * full / 100
        if seconds < MIN_MOVE_SECONDS:
            raise SofaError("position_small")
        return ("extend" if difference > 0 else "retract"), seconds

    def begin(self, mask: int, direction: str) -> TrackedMove:
        generations: dict[str, int] = {}
        starts: dict[str, float] = {}
        for section, seat in self.seats.items():
            if not mask & (1 << (int(section) - 1)):
                continue
            if seat.state != "tracking" or seat.percent is None:
                continue
            generations[section] = seat.generation
            starts[section] = seat.percent
        return TrackedMove(direction, generations, starts)

    def endpoint_target(self, sections: tuple[str, ...], target: float) -> EndpointTarget:
        target = target_percent(target)
        if target not in (0, 100):
            raise SofaError("position_target")
        seconds = {}
        generations = {}
        for section in sections:
            seat = self.seat(section)
            if not seat.calibrated:
                raise SofaError("position_calibration")
            full = seat.opening if target == 100 else seat.closing
            assert full is not None
            buffer = seat.opening_buffer if target == 100 else seat.closing_buffer
            seconds[section], generations[section] = full + buffer, seat.generation
        return EndpointTarget(target, seconds, generations)

    def validate_endpoint(self, target: EndpointTarget) -> None:
        for section, generation in target.generations.items():
            seat = self.seat(section)
            if seat.generation != generation or not seat.calibrated:
                raise SofaError("position_unknown")

    def next_endpoint_stage(self, target: EndpointTarget) -> PositionStage | None:
        self.validate_endpoint(target)
        remaining = [
            (1 << (int(section) - 1), full - target.elapsed.get(section, 0))
            for section, full in target.seconds.items()
            if full - target.elapsed.get(section, 0) > 1e-6
        ]
        if not remaining:
            return None
        return PositionStage(
            sum(mask for mask, _ in remaining),
            "extend" if target.percent == 100 else "retract",
            max(MIN_MOVE_SECONDS, min(seconds for _, seconds in remaining)),
        )

    def begin_endpoint(self, target: EndpointTarget, mask: int) -> None:
        self.validate_endpoint(target)
        for section in target.seconds:
            if mask & (1 << (int(section) - 1)) and section not in target.started:
                seat = self.seat(section)
                seat.generation += 1
                target.generations[section] = seat.generation
                target.started.add(section)
                # Keep a numeric cover position for HomeKit; motor timing still ignores it.
                if section not in target.starts:
                    if seat.percent is not None:
                        target.starts[section] = seat.percent
                    else:
                        target.starts[section] = 0.0 if target.percent == 100 else 100.0
                    seat.percent = target.starts[section]
                seat.state, seat.reason = "unknown", "endpoint_in_progress"
        self._changed()

    def progress_endpoint(self, target: EndpointTarget, mask: int, stage_seconds: float) -> None:
        """Optimistic cover percent toward the endpoint; does not commit the reference."""
        self.validate_endpoint(target)
        changed = False
        for section, full in target.seconds.items():
            if not mask & (1 << (int(section) - 1)) or section not in target.started:
                continue
            seat = self.seat(section)
            start = target.starts.get(section)
            if start is None or seat.generation != target.generations.get(section):
                continue
            buffer = seat.opening_buffer if target.percent == 100 else seat.closing_buffer
            calibrated = max(MIN_MOVE_SECONDS, full - buffer)
            total = target.elapsed.get(section, 0) + max(0.0, stage_seconds)
            ratio = min(1.0, total / calibrated)
            new_percent = start + (target.percent - start) * ratio
            if seat.percent is None or round(seat.percent) != round(new_percent):
                changed = True
            seat.percent = new_percent
        if changed:
            self._changed()

    def finish_endpoint(self, target: EndpointTarget, mask: int, seconds: float) -> None:
        """Re-anchor only after uninterrupted travel and successful release cleanup."""
        self.validate_endpoint(target)
        if any(
            mask & (1 << (int(section) - 1)) and section not in target.started
            for section in target.seconds
        ):
            raise SofaError("position_unknown")
        for section, full in target.seconds.items():
            if mask & (1 << (int(section) - 1)):
                target.elapsed[section] = target.elapsed.get(section, 0) + seconds
                if target.elapsed[section] + 1e-6 >= full:
                    seat = self.seat(section)
                    seat.percent, seat.state, seat.reason = (
                        target.percent,
                        "tracking",
                        "timed_endpoint",
                    )
                    seat.generation += 1
                    target.generations[section] = seat.generation
        self._changed()

    def release_endpoint_progress(self, target: EndpointTarget) -> None:
        """Keep the live percent when a full stroke is cancelled before it finishes.

        This does not record the 0%/100% anchor. Disconnects and failed releases
        still leave the seat unknown.
        """
        changed = False
        for section in target.started:
            seat = self.seat(section)
            if (
                seat.percent is None
                or seat.reason != "endpoint_in_progress"
                or seat.generation != target.generations.get(section)
            ):
                continue
            seat.state = "tracking"
            seat.reason = "endpoint_interrupted"
            seat.generation += 1
            target.generations[section] = seat.generation
            changed = True
        if changed:
            self._changed()

    def group_target(self, target: float) -> GroupPositionTarget:
        target = target_percent(target)
        directions = {}
        generations = {}
        tracking = False
        for section, seat in self.seats.items():
            if not seat.calibrated:
                raise SofaError("position_calibration")
            # A displayed percent is enough. One unknown-but-visible seat, such as
            # a middle seat still shown closed, must still be commanded.
            if seat.percent is None:
                continue
            if seat.state != "tracking":
                seat.state = "tracking"
                seat.reason = "group_position"
                seat.generation += 1
            tracking = True
            generations[section] = seat.generation
            if abs(target - seat.percent) >= 1e-9:
                directions[section] = "extend" if target > seat.percent else "retract"
        if not tracking:
            raise SofaError("position_unknown")
        return GroupPositionTarget(target, directions, generations)

    def validate_group(self, target: GroupPositionTarget) -> None:
        for section, generation in target.generations.items():
            seat = self.seat(section)
            if seat.generation != generation or seat.state != "tracking" or seat.percent is None:
                raise SofaError("position_unknown")

    def next_group_stage(self, target: GroupPositionTarget) -> PositionStage | None:
        """Move every same-direction seat together until the shortest one arrives."""
        self.validate_group(target)
        remaining: dict[str, list[tuple[int, float]]] = {"retract": [], "extend": []}
        for section, direction in target.directions.items():
            seat = self.seat(section)
            assert seat.percent is not None
            difference = target.percent - seat.percent
            # Never reverse to correct normal timing overshoot within this request.
            if (direction == "extend" and difference <= 0) or (
                direction == "retract" and difference >= 0
            ):
                continue
            full = seat.opening if direction == "extend" else seat.closing
            assert full is not None
            seconds = abs(difference) * full / 100
            if seconds >= MIN_MOVE_SECONDS:
                remaining[direction].append((1 << (int(section) - 1), seconds))
        for direction in ("retract", "extend"):
            if batch := remaining[direction]:
                return PositionStage(
                    sum(mask for mask, _ in batch),
                    direction,
                    min(seconds for _, seconds in batch),
                )
        return None

    def progress(self, move: TrackedMove, seconds: float) -> None:
        """Advance cover percent from each seat's start for live HomeKit Current updates."""
        changed = False
        for section, generation in move.generations.items():
            seat = self.seats[section]
            start = move.starts.get(section)
            if (
                start is None
                or seat.generation != generation
                or seat.state != "tracking"
            ):
                continue
            full = seat.opening if move.direction == "extend" else seat.closing
            assert full is not None
            delta = max(0.0, seconds) / full * 100
            new_percent = min(
                100.0, max(0.0, start + (delta if move.direction == "extend" else -delta))
            )
            if seat.percent is None or round(seat.percent) != round(new_percent):
                changed = True
            seat.percent = new_percent
        if changed:
            self._changed()

    def finish(self, move: TrackedMove, seconds: float) -> None:
        # Same absolute-from-start math as progress so live ticks cannot drift the commit.
        for section, generation in move.generations.items():
            seat = self.seats[section]
            start = move.starts.get(section)
            if (
                start is None
                or seat.generation != generation
                or seat.state != "tracking"
            ):
                continue
            full = seat.opening if move.direction == "extend" else seat.closing
            assert full is not None
            delta = max(0.0, seconds) / full * 100
            seat.percent = min(
                100.0, max(0.0, start + (delta if move.direction == "extend" else -delta))
            )
        self._changed()

    def dump(self) -> dict[str, object]:
        return {section: seat.attributes() for section, seat in self.seats.items()}

    def restore(self, data: object) -> None:
        if not isinstance(data, dict):
            return
        for section, seat in self.seats.items():
            stored = data.get(section)
            if not isinstance(stored, dict):
                continue
            for attribute, key in (
                ("opening_buffer", "opening_buffer_seconds"),
                ("closing_buffer", "closing_buffer_seconds"),
            ):
                try:
                    value = endpoint_buffer_seconds(stored.get(key, 0))
                except SofaError:
                    value = 0.0
                setattr(seat, attribute, value)
            try:
                opening = stored.get("opening_seconds")
                closing = stored.get("closing_seconds")
                seat.opening = None if opening is None else travel_seconds(opening)
                seat.closing = None if closing is None else travel_seconds(closing)
                percent = stored.get("last_estimate")
                seat.percent = None if percent is None else target_percent(percent)
            except SofaError:
                seat.opening = seat.closing = seat.percent = None
            seat.state = "not_calibrated"
            if seat.calibrated:
                seat.state = (
                    "tracking"
                    if seat.percent is not None
                    and stored.get("estimate_state") in ("tracking", "unconfirmed")
                    else "unknown"
                )
            seat.reason = None if seat.state == "tracking" else "restart"
