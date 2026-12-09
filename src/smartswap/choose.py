"""Which account to use. Pure functions: no files, no Keychain, no network.

"Room left" on an account is 100 minus its highest live figure (5-hour,
weekly or any per-model window). A window whose reset time has passed does
not count, because it has already started again from zero.
"""

from collections.abc import Sequence
from datetime import datetime

from .store import Account
from .usage import Usage

Candidate = tuple[Account, Usage | None]


def best_account(candidates: Sequence[Candidate], now: datetime) -> Account | None:
    """The account with the most room left. Accounts with unknown usage are
    skipped. A tie goes to the lower account number."""
    known = [
        (usage.highest(now), account.number, account)
        for account, usage in candidates
        if usage is not None and not account.disabled
    ]
    if not known:
        return None
    return min(known, key=lambda item: (item[0], item[1]))[2]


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
    """True when the active account's highest live figure has reached `limit`."""
    return usage is not None and usage.highest(now) >= limit


def auto_switch_target(
    candidates: Sequence[Candidate], active_uuid: str | None, limit: float, now: datetime
) -> Account | None:
    """The account auto-switch should move to, or None to stay.

    It moves only when the active account has reached `limit`, and only to an
    account that is still under it. Of those, it picks the one with the most
    room left.
    """
    active_usage = next((usage for account, usage in candidates if account.uuid == active_uuid), None)
    if not needs_switch(active_usage, limit, now):
        return None
    under_limit = [
        (account, usage)
        for account, usage in candidates
        if account.uuid != active_uuid and usage is not None and usage.highest(now) < limit
    ]
    return best_account(under_limit, now)


def next_available(
    candidates: Sequence[Candidate], active_uuid: str | None, limit: float, now: datetime
) -> Account | None:
    """The next account by number after the active one, wrapping round, that is
    enabled and known to be under `limit`."""
    usable = {
        account.uuid
        for account, usage in candidates
        if usage is not None and not account.disabled and usage.highest(now) < limit
    }
    accounts = [account for account, _ in candidates if account.uuid in usable or account.uuid == active_uuid]
    return next_account(accounts, active_uuid)
