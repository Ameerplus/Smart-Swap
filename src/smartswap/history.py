"""A short record of switches, for the menu's "Recent switches".

Each entry holds account numbers, a time, how the switch happened (`kind`)
and why (`reason`, for example "5-hour reached 91%"). Never an email, a
name or a login. Only the newest entries are kept.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from . import paths
from .files import read_json, write_json_atomic

KEEP = 50

MANUAL = "manual"  # the person chose it
AUTO = "auto"  # auto-switch, at the limit or ahead of it
LIMIT = "limit"  # the limit catcher, after Claude Code hit a limit
KINDS = (MANUAL, AUTO, LIMIT)


@dataclass
class Entry:
    from_number: int | None
    to_number: int
    at: datetime
    reason: str = ""
    kind: str = MANUAL

    def text(self, names: Mapping[int, str] | None = None, now: datetime | None = None) -> str:
        """For example `14:26  Work → Personal  ·  5-hour reached 91%`, in local
        time; the date is added when it was not today. Without names, numbers."""
        names = names or {}

        def name(number: int | None) -> str:
            return "?" if number is None else names.get(number, str(number))

        local = self.at.astimezone()
        today = (now or datetime.now(timezone.utc)).astimezone().date()
        when = local.strftime("%H:%M") if local.date() == today else local.strftime("%b %-d, %H:%M")
        line = f"{when}  {name(self.from_number)} → {name(self.to_number)}"
        return f"{line}  ·  {self.reason}" if self.reason else line


def history_file():
    return paths.data_dir() / "history.json"


def load() -> list[Entry]:
    """Entries, newest first. A damaged file reads as empty history."""
    try:
        data = read_json(history_file(), default=[])
    except ValueError:
        return []
    entries = []
    for item in data if isinstance(data, list) else []:
        try:
            at = datetime.fromisoformat(item["at"])
            kind = item.get("kind") if item.get("kind") in KINDS else MANUAL
            entries.append(Entry(item.get("from"), int(item["to"]), at, str(item.get("reason") or ""), kind))
        except (KeyError, TypeError, ValueError):
            continue
    return entries


def record(
    from_number: int | None, to_number: int, at: datetime | None = None, reason: str = "", kind: str = MANUAL
) -> None:
    at = at or datetime.now(timezone.utc)
    entries = [Entry(from_number, to_number, at, reason, kind), *load()][:KEEP]
    paths.ensure_data_dir()
    write_json_atomic(
        history_file(),
        [
            {"from": e.from_number, "to": e.to_number, "at": e.at.isoformat(), "reason": e.reason, "kind": e.kind}
            for e in entries
        ],
    )


def kept_you_working(entries: list[Entry], now: datetime) -> int:
    """How many times in the last 7 days Smart-Swap moved you on by itself."""
    week_ago = now - timedelta(days=7)
    return sum(1 for e in entries if e.kind in (AUTO, LIMIT) and e.at >= week_ago)


def kept_text(count: int) -> str:
    """For example `Kept you working 3 times this week`. Empty for none."""
    if count <= 0:
        return ""
    return f"Kept you working {'once' if count == 1 else f'{count} times'} this week"
