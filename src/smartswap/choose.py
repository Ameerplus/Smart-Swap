"""Which account to use. Pure functions: no files, no Keychain, no network.

"Room left" on an account is 100 minus its highest live figure (5-hour,
weekly or any per-model window). A window whose reset time has passed does
not count, because it has already started again from zero.

An account's own limit, when set, replaces the global one for that account.
A higher priority wins before room left is compared.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from .forecast import Forecast, short_minutes
from .store import Account
from .usage import Usage, Window

Candidate = tuple[Account, Usage | None]


def best_account(candidates: Sequence[Candidate], now: datetime) -> Account | None:
    """The enabled account with the highest priority, then the most room left.
    Accounts with unknown usage are skipped. A tie goes to the lower number."""
    known = [
        (-account.priority, usage.highest(now), account.number, account)
        for account, usage in candidates
        if usage is not None and not account.disabled
    ]
    if not known:
        return None
    return min(known, key=lambda item: item[:3])[3]


def next_account(accounts: Sequence[Account], active_uuid: str | None) -> Account | None:
    """The saved account after the active one by number, wrapping round.
    None when there is no other account to move to."""
    ordered = sorted(accounts, key=lambda a: a.number)
    others = [a for a in ordered if a.uuid != active_uuid and not a.disabled]
    if not others:
        return None
    active = next((a for a in ordered if a.uuid == active_uuid), None)
    if active is None:
        return others[0]
    later = [a for a in others if a.number > active.number]
    return later[0] if later else others[0]


def needs_switch(usage: Usage | None, limit: float, now: datetime) -> bool:
    """True when the highest live figure has reached `limit`."""
    return usage is not None and usage.highest(now) >= limit


def _under_own_limit(account: Account, usage: Usage | None, limit: float, now: datetime) -> bool:
    return usage is not None and not account.disabled and usage.highest(now) < account.limit_or(limit)


LEAD_MINUTES = 10  # auto-switch moves this early when the pace says so


@dataclass
class Decision:
    target: Account
    reason: str  # why, without names: "5-hour reached 91%"


def _top_window(usage: Usage, now: datetime) -> Window | None:
    return max(usage.live_windows(now), key=lambda w: w.percent, default=None)


def auto_switch_decision(
    candidates: Sequence[Candidate],
    active_uuid: str | None,
    limit: float,
    now: datetime,
    forecasts: Mapping[str, Forecast | None] | None = None,
) -> Decision | None:
    """Where auto-switch should move, and why, or None to stay.

    It moves when the active account has reached its limit, or when, at the
    current pace (`forecasts`, by account uuid), it would reach it within
    LEAD_MINUTES. It moves only to an enabled account still under its own
    limit, and of those to the best.
    """
    active = next(((a, u) for a, u in candidates if a.uuid == active_uuid), None)
    if active is None or active[1] is None:
        return None
    account, usage = active
    own_limit = account.limit_or(limit)
    if needs_switch(usage, own_limit, now):
        top = _top_window(usage, now)
        reason = f"{top.label} reached {round(top.percent)}%"
    else:
        ahead = (forecasts or {}).get(account.uuid)
        if ahead is None or not ahead.runs_out_first(now, own_limit) or ahead.minutes_to(own_limit) > LEAD_MINUTES:
            return None
        reason = f"{ahead.label} would reach {own_limit:g}% in ~{short_minutes(ahead.minutes_to(own_limit))}"
    under = [(a, u) for a, u in candidates if a.uuid != active_uuid and _under_own_limit(a, u, limit, now)]
    target = best_account(under, now)
    return None if target is None else Decision(target, reason)


def next_available(
    candidates: Sequence[Candidate], active_uuid: str | None, limit: float, now: datetime
) -> Account | None:
    """The next account by number after the active one, wrapping round, that is
    enabled and known to be under its limit."""
    usable = {a.uuid for a, u in candidates if _under_own_limit(a, u, limit, now)}
    accounts = [a for a, _ in candidates if a.uuid in usable or a.uuid == active_uuid]
    return next_account(accounts, active_uuid)
