"""How long an account's usage will last at the current pace. Pure: no files,
no network; the readings come from `usage_history`.

The pace of a window is measured over its recent readings (up to the last 45
minutes) within the same window, so a reset never looks like negative use.
A window that barely moves (under 3% an hour), or has not risen for 12
minutes, has no forecast: it is not running out. A forecast matters only when the window would run out before it
resets.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from .usage import Usage

LOOKBACK_SECONDS = 45 * 60
MIN_SPAN_SECONDS = 5 * 60
MIN_RATE = 3.0 / 60  # percent per minute: 3% an hour
IDLE_SECONDS = 12 * 60  # a window that has not risen for this long is not in use
URGENT_MINUTES = 30

Reading = tuple[float, dict[str, tuple[float, datetime | None]]]


@dataclass
class Forecast:
    label: str  # the window that runs out first, for example "5-hour"
    percent: float
    per_minute: float  # percent per minute
    resets_at: datetime | None

    def minutes_to(self, level: float) -> float:
        """Minutes until the window reaches `level` percent at this pace."""
        return max(0.0, (level - self.percent) / self.per_minute)

    def minutes_to_reset(self, now: datetime) -> float | None:
        return None if self.resets_at is None else max(0.0, (self.resets_at - now).total_seconds() / 60)

    def runs_out_first(self, now: datetime, level: float = 100.0) -> bool:
        """Whether `level` is reached before the window resets."""
        to_reset = self.minutes_to_reset(now)
        return to_reset is None or self.minutes_to(level) < to_reset


def pace(readings: Sequence[Reading], label: str, now: datetime) -> float | None:
    """Percent per minute for one window, or None when it is not measurable."""
    now_t = now.timestamp()
    latest = next((r for r in reversed(readings) if label in r[1]), None)
    if latest is None:
        return None
    reset = latest[1][label][1]
    window = [(t, w[label][0]) for t, w in readings
              if label in w and w[label][1] == reset and now_t - t <= LOOKBACK_SECONDS]
    if len(window) < 2:
        return None
    # Not in use any more (for example just switched away from): no pace.
    last_rise = max((t for (t, p), (_, before) in zip(window[1:], window) if p > before), default=None)
    if last_rise is None or now_t - last_rise > IDLE_SECONDS:
        return None
    (t0, p0), (t1, p1) = window[0], window[-1]
    if t1 - t0 < MIN_SPAN_SECONDS:
        return None
    rate = (p1 - p0) / ((t1 - t0) / 60)
    return rate if rate >= MIN_RATE else None


def forecast(usage: Usage | None, readings: Sequence[Reading], now: datetime) -> Forecast | None:
    """The window that would run out soonest before its reset, or None."""
    if usage is None:
        return None
    best = None
    for window in usage.live_windows(now):
        rate = pace(readings, window.label, now)
        if rate is None:
            continue
        candidate = Forecast(window.label, window.percent, rate, window.resets_at)
        if not candidate.runs_out_first(now):
            continue
        if best is None or candidate.minutes_to(100) < best.minutes_to(100):
            best = candidate
    return best


def short_minutes(minutes: float) -> str:
    minutes = int(round(minutes))
    if minutes < 1:
        return "under a minute"
    if minutes < 60:
        return f"{minutes} min"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins}m" if mins else f"{hours}h"


def text(f: Forecast) -> str:
    """For the menu, for example `5-hour runs out in ~25 min at this pace`."""
    return f"{f.label} runs out in ~{short_minutes(f.minutes_to(100))} at this pace"


def short_text(f: Forecast) -> str:
    """For narrow places, for example `out in ~25 min`."""
    return f"out in ~{short_minutes(f.minutes_to(100))}"


def urgent(f: Forecast) -> bool:
    return f.minutes_to(100) <= URGENT_MINUTES
