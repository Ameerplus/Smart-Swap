"""A short history of usage readings, so Smart-Swap can tell how fast each
account is being used (see `forecast`).

Each reading keeps the time and, per window, the percentage and reset time.
Only the last 8 hours are kept per account. No logins are stored here.
"""

from datetime import datetime

from . import paths
from .files import read_json, write_json_atomic
from .usage import Usage

KEEP_SECONDS = 8 * 3600
MAX_READINGS = 600


def history_file():
    return paths.data_dir() / "usage-history.json"


def _load() -> dict:
    try:
        data = read_json(history_file(), default={})
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def record(uuid: str, usage: Usage, now: float) -> None:
    data = _load()
    reading = {
        "t": now,
        "w": {w.label: [w.percent, w.resets_at.isoformat() if w.resets_at else None] for w in usage.windows},
    }
    kept = [r for r in data.get(uuid, []) if isinstance(r, dict) and now - r.get("t", 0) <= KEEP_SECONDS]
    data[uuid] = [*kept, reading][-MAX_READINGS:]
    paths.ensure_data_dir()
    write_json_atomic(history_file(), data)


def readings(uuid: str) -> list[tuple[float, dict[str, tuple[float, datetime | None]]]]:
    """(time, {window label: (percent, reset time)}) pairs, oldest first."""
    out = []
    for raw in _load().get(uuid, []):
        if not isinstance(raw, dict) or not isinstance(raw.get("t"), (int, float)):
            continue
        windows = {}
        for label, value in (raw.get("w") or {}).items():
            try:
                percent, reset = float(value[0]), value[1]
                windows[label] = (percent, datetime.fromisoformat(reset) if reset else None)
            except (TypeError, ValueError, IndexError):
                continue
        out.append((float(raw["t"]), windows))
    return sorted(out, key=lambda r: r[0])


def forget(uuid: str) -> None:
    data = _load()
    if data.pop(uuid, None) is not None:
        write_json_atomic(history_file(), data)
