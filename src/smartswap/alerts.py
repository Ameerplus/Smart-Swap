"""When to play a sound alert. Pure decisions: no sound, no screen, no network.

`evaluate` looks at freshly read usage and a small memory of what was already
said (kept in `alerts-state.json`), and returns what is new:

- level: an account's window reached one of the person's levels (default 70%
  and 90%). Each level is said once per window, until that window resets.
- available: an account that was at its limit is under it again.
- login: an account's login has ended and needs a new sign-in. Said once.
- all_full: every enabled account is at its limit. Said once, until one frees up.

"switched" (auto-switch moved to another account) is added by the caller,
which is where switching happens.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from . import paths
from .files import read_json, write_json_atomic
from .menu_model import SHORT_LABELS
from .overview import AccountUsage
from .settings import Settings, parse_quiet
from .store import display_title


@dataclass
class Alert:
    event: str
    message: str


def state_file():
    return paths.data_dir() / "alerts-state.json"


def load_state() -> dict[str, Any]:
    try:
        data = read_json(state_file(), default={})
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def save_state(state: dict[str, Any]) -> None:
    paths.ensure_data_dir()
    write_json_atomic(state_file(), state)


def _name(item: AccountUsage) -> str:
    """The short name if set, else the email, so two accounts of one
    organisation stay apart."""
    account = item.account
    return account.name or account.email or display_title(account)


def _window_key(window) -> str:
    return f"{window.label}|{window.resets_at.isoformat() if window.resets_at else ''}"


def _full(item: AccountUsage, limit: float, now: datetime) -> bool:
    return item.usage is not None and item.usage.highest(now) >= item.account.limit_or(limit)


def evaluate(items: list[AccountUsage], settings: Settings, state: dict[str, Any], now: datetime) -> list[Alert]:
    """Return new alerts and update `state` in place."""
    alerts: list[Alert] = []
    events = set(settings.alert_events)
    levels_said: dict[str, dict[str, list[int]]] = state.setdefault("levels", {})
    was_full: dict[str, bool] = state.setdefault("full", {})
    login_said: dict[str, bool] = state.setdefault("login", {})

    for item in items:
        uuid = item.account.uuid
        name = _name(item)

        # Levels, per window, once until the window resets.
        if item.usage is not None:
            live = {_window_key(w): w for w in item.usage.live_windows(now)}
            said = {k: v for k, v in levels_said.get(uuid, {}).items() if k in live}
            newest = None
            for key, window in live.items():
                crossed = [lv for lv in settings.alert_levels if window.percent >= lv]
                fresh = [lv for lv in crossed if lv not in said.get(key, [])]
                if fresh:
                    said[key] = sorted({*said.get(key, []), *crossed})
                    if newest is None or max(fresh) > newest[0]:
                        newest = (max(fresh), window)
            levels_said[uuid] = said
            in_scope = settings.alert_scope == "all" or item.active
            if newest is not None and in_scope and "level" in events:
                level, window = newest
                label = SHORT_LABELS.get(window.label, window.label)
                alerts.append(Alert("level", f"{name}: {label} usage reached {level}%."))

        # Available again after being at its limit.
        if item.usage is not None and not item.account.disabled:
            full = _full(item, settings.limit, now)
            if was_full.get(uuid) and not full and "available" in events:
                alerts.append(Alert("available", f"{name} is available again."))
            was_full[uuid] = full

        # A login that has ended.
        ended = bool(item.error) and "has ended" in item.error
        if ended and not login_said.get(uuid) and "login" in events:
            alerts.append(Alert("login", f"{name}: the login has ended. Sign in again."))
        login_said[uuid] = ended

    # Every enabled account at its limit.
    usable = [i for i in items if not i.account.disabled and i.usage is not None]
    all_full = bool(usable) and all(_full(i, settings.limit, now) for i in usable)
    if all_full and not state.get("all_full") and "all_full" in events:
        alerts.append(Alert("all_full", "Every account is at its limit."))
    state["all_full"] = all_full
    return alerts


def in_quiet_hours(settings: Settings, local_now: datetime) -> bool:
    span = parse_quiet(settings.quiet_hours) if settings.quiet_hours else None
    if span is None:
        return False
    start, end = span
    minute = local_now.hour * 60 + local_now.minute
    if start <= end:
        return start <= minute < end
    return minute >= start or minute < end  # across midnight


def should_sound(settings: Settings, local_now: datetime) -> bool:
    return settings.alerts_on and not in_quiet_hours(settings, local_now)
