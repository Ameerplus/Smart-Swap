"""What the menu bar shows, as plain data. No AppKit here, so it is easy to test.

The drawing layer (`menubar.py`) turns these values into an icon, a title and
menu rows. Colour rule from the user's design (SPEC.md, "Menu bar design"):
under 70% is fine, 70-89% is getting low, 90% or more is almost out. A window
whose reset time has passed does not count.
"""

from dataclasses import dataclass, field
from datetime import datetime

from .display import duration
from .overview import AccountUsage
from .usage import FIVE_HOUR, WEEKLY, Usage, Window

OK = "ok"
LOW = "low"
OUT = "out"

LOW_FROM = 70
OUT_FROM = 90


def level(percent: float) -> str:
    if percent >= OUT_FROM:
        return OUT
    if percent >= LOW_FROM:
        return LOW
    return OK


def _whole(percent: float) -> str:
    return f"{round(percent)}%"


def title_text(usage: Usage | None, now: datetime) -> str:
    """For example `18% · 22% · Fable 25%`. The 5-hour and weekly figures have
    no label; per-model figures carry the model name."""
    if usage is None:
        return "–"
    parts = []
    for window in usage.live_windows(now):
        figure = _whole(window.percent)
        parts.append(figure if window.label in (FIVE_HOUR, WEEKLY) else f"{window.label} {figure}")
    return " · ".join(parts) if parts else "0%"


def icon_level(usage: Usage | None, now: datetime) -> str:
    """The highest live figure sets the icon colour. Unknown usage stays plain."""
    return OK if usage is None else level(usage.highest(now))


def reset_text(window: Window, now: datetime) -> str:
    if window.resets_at is None:
        return ""
    if window.resets_at <= now:
        return "has reset"
    return f"resets in {duration((window.resets_at - now).total_seconds())}"


@dataclass
class Meter:
    label: str
    percent: float
    level: str
    figure: str
    reset: str


@dataclass
class Block:
    uuid: str
    heading: str
    active: bool
    meters: list[Meter] = field(default_factory=list)
    message: str | None = None


def heading(item: AccountUsage) -> str:
    """For example `1  work · me@example.com · Acme`."""
    account = item.account
    details = [d for d in (account.name, account.email, account.org_name) if d]
    return f"{account.number}  " + " · ".join(details)


def block(item: AccountUsage, now: datetime) -> Block:
    result = Block(uuid=item.account.uuid, heading=heading(item), active=item.active)
    if item.usage is None:
        result.message = item.error or "Usage unknown."
        return result
    if not item.usage.windows:
        result.message = "No usage reported yet."
        return result
    for window in item.usage.windows:
        live = window.is_live(now)
        percent = window.percent if live else 0.0
        result.meters.append(
            Meter(window.label, percent, level(percent), _whole(percent), reset_text(window, now))
        )
    return result


def blocks(items: list[AccountUsage], now: datetime) -> list[Block]:
    return [block(item, now) for item in items]


def active_usage(items: list[AccountUsage]) -> Usage | None:
    for item in items:
        if item.active:
            return item.usage
    return None


def updated_text(seconds_ago: float) -> str:
    minutes = int(seconds_ago // 60)
    if minutes < 1:
        return "Updated just now"
    if minutes == 1:
        return "Updated 1 min ago"
    if minutes < 60:
        return f"Updated {minutes} min ago"
    return f"Updated {duration(seconds_ago)} ago"
