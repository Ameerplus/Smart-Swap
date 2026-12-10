"""A short record of switches, for the menu's "Recent switches".

Each entry holds account numbers and a time, never an email or a login.
Only the newest entries are kept.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from . import paths
from .files import read_json, write_json_atomic

KEEP = 50


@dataclass
class Entry:
    from_number: int | None
    to_number: int
    at: datetime

    def text(self) -> str:
        """For example `3 → 1   2026-12-09 14:26`, in local time."""
        source = "?" if self.from_number is None else str(self.from_number)
        return f"{source} → {self.to_number}   {self.at.astimezone().strftime('%Y-%m-%d %H:%M')}"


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
            entries.append(Entry(item.get("from"), int(item["to"]), at))
        except (KeyError, TypeError, ValueError):
            continue
    return entries


def record(from_number: int | None, to_number: int, at: datetime | None = None) -> None:
    at = at or datetime.now(timezone.utc)
    entries = [Entry(from_number, to_number, at), *load()][:KEEP]
    paths.ensure_data_dir()
    write_json_atomic(
        history_file(),
        [{"from": e.from_number, "to": e.to_number, "at": e.at.isoformat()} for e in entries],
    )
