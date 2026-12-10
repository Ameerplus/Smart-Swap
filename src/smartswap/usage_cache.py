"""The latest usage figures per account, shared by every Smart-Swap view.

The menu bar app, `watch` and `accounts` all read through this, so opening
more views does not add usage reads. Reads are paced: the active account at
the refresh interval, the others at most every 5 minutes. After Anthropic
answers 429, the account waits 2 minutes, then 4, 8, up to 15, and goes back
to normal after the next good read. Meanwhile the last figures are shown.
"""

import time
from dataclasses import dataclass

from . import paths, usage_history
from .files import read_json, write_json_atomic
from .usage import Usage, usage_from_data, usage_to_data

OTHER_ACCOUNTS_SECONDS = 300
FIRST_WAIT_SECONDS = 120
LONGEST_WAIT_SECONDS = 900


@dataclass
class Entry:
    usage: Usage | None = None
    read_at: float | None = None
    wait_until: float = 0.0
    refusals: int = 0


def cache_file():
    return paths.data_dir() / "usage-cache.json"


def _load() -> dict:
    try:
        data = read_json(cache_file(), default={})
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def get(uuid: str) -> Entry:
    raw = _load().get(uuid)
    if not isinstance(raw, dict):
        return Entry()
    return Entry(
        usage=usage_from_data(raw.get("windows")),
        read_at=raw.get("read_at") if isinstance(raw.get("read_at"), (int, float)) else None,
        wait_until=raw.get("wait_until") if isinstance(raw.get("wait_until"), (int, float)) else 0.0,
        refusals=raw.get("refusals") if isinstance(raw.get("refusals"), int) else 0,
    )


def _put(uuid: str, entry: Entry) -> None:
    data = _load()
    data[uuid] = {
        "windows": usage_to_data(entry.usage) if entry.usage is not None else None,
        "read_at": entry.read_at,
        "wait_until": entry.wait_until,
        "refusals": entry.refusals,
    }
    paths.ensure_data_dir()
    write_json_atomic(cache_file(), data)


def due(entry: Entry, active: bool, refresh_seconds: int, now: float, force: bool = False) -> bool:
    """Whether a new read should be made now. `force` (Update, clicked) skips the
    pacing, but never a wait Anthropic asked for."""
    if now < entry.wait_until:
        return False
    if force:
        return True
    if entry.read_at is None or entry.usage is None:
        return True
    every = refresh_seconds if active else max(refresh_seconds, OTHER_ACCOUNTS_SECONDS)
    return now - entry.read_at >= every - 5


def record_read(uuid: str, usage: Usage, now: float) -> None:
    _put(uuid, Entry(usage=usage, read_at=now))
    usage_history.record(uuid, usage, now)  # for the run-out forecast


def record_refusal(uuid: str, now: float) -> Entry:
    entry = get(uuid)
    wait = min(FIRST_WAIT_SECONDS * 2**entry.refusals, LONGEST_WAIT_SECONDS)
    entry.wait_until, entry.refusals = now + wait, entry.refusals + 1
    _put(uuid, entry)
    return entry


def forget(uuid: str) -> None:
    data = _load()
    if data.pop(uuid, None) is not None:
        write_json_atomic(cache_file(), data)


def now() -> float:
    return time.time()
