"""Usage for every saved account, gathered for display and for decisions.

The active account's usage is read with the live login, which Claude Code
keeps fresh. Every other account uses its saved login, renewed first when it
is about to expire (see `renew`, which takes the switch lock for that).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from . import claude_login, renew, runas, usage_cache, usage_history
from .display_time import duration
from .forecast import Forecast, forecast as predict
from .keychain import Keychain
from .renew import RenewError
from .settings import Settings
from .store import Account
from .usage import RateLimited, Usage, UsageError, fetch_usage

TREND_SECONDS = 5 * 3600

Fetch = Callable[[dict[str, Any]], Usage]
Renew = Callable[[Keychain, str], dict[str, Any] | None]


@dataclass
class AccountUsage:
    account: Account
    active: bool
    usage: Usage | None = None
    error: str | None = None
    # Its login is held by `smartswap run` in a terminal, so it cannot be switched to.
    in_run: bool = False
    # When the figures were read, and whether Anthropic asked Smart-Swap to wait.
    read_at: float | None = None
    waiting: bool = False
    # When it would run out at the current pace, if before its reset.
    forecast: Forecast | None = None
    # Usage readings of the last TREND_SECONDS, oldest first, for the trend line.
    trend: list = field(default_factory=list)


def candidates(items: list[AccountUsage]) -> list[tuple[Account, Usage | None]]:
    """(account, usage) pairs that switching may choose from: not held by a run."""
    return [(item.account, item.usage) for item in items if not item.in_run]


def switchable(accounts: list[Account]) -> list[Account]:
    held = runas.checked_out()
    return [a for a in accounts if a.uuid not in held]


def active_uuid() -> str | None:
    block = claude_login.read_oauth_account()
    uuid = block.get("accountUuid") if block else None
    return uuid if isinstance(uuid, str) and uuid else None


Login = Callable[[], dict[str, Any] | None]


def _read(
    uuid: str | None, active: bool, login: Login, fetch: Fetch, force: bool = False
) -> tuple[Usage | None, str | None, float | None, bool]:
    """Usage for one account through the shared record (see `usage_cache`).
    Returns (usage, error, when it was read, whether Smart-Swap is waiting)."""
    now = usage_cache.now()
    entry = usage_cache.get(uuid) if uuid else usage_cache.Entry()
    refresh = Settings.load().refresh_seconds
    if uuid and not usage_cache.due(entry, active, refresh, now, force):
        waiting = now < entry.wait_until
        if entry.usage is not None:
            return entry.usage, None, entry.read_at, waiting
        return None, f"Anthropic asked Smart-Swap to read usage less often. Trying again in {duration(entry.wait_until - now)}.", None, True
    try:
        oauth = login()
    except RenewError as failure:
        return None, str(failure), None, False
    if oauth is None:
        return None, "No saved login. Sign in to this account with Claude Code and run `smartswap save`.", None, False
    try:
        usage = fetch(oauth)
    except RateLimited:
        if not uuid:
            return None, "Anthropic asked Smart-Swap to read usage less often. Try again in a few minutes.", None, True
        entry = usage_cache.record_refusal(uuid, now)
        if entry.usage is not None:
            return entry.usage, None, entry.read_at, True
        return None, f"Anthropic asked Smart-Swap to read usage less often. Trying again in {duration(entry.wait_until - now)}.", None, True
    except UsageError as error:
        return None, str(error), None, False
    if uuid:
        usage_cache.record_read(uuid, usage, now)
    return usage, None, now, False


def live_usage(keychain: Keychain, fetch: Fetch = fetch_usage) -> tuple[Usage | None, str | None]:
    """Usage of the account Claude Code is signed in to right now."""

    def login():
        live = claude_login.read_live_login(keychain)
        return live.oauth if live else None

    usage, error, _, _ = _read(active_uuid(), True, login, fetch)
    return usage, error


def collect(
    keychain: Keychain,
    accounts: list[Account],
    fetch: Fetch = fetch_usage,
    renewer: Renew = renew.renew_if_needed,
    force: bool = False,
) -> list[AccountUsage]:
    runas.reclaim(keychain)  # check in runs that ended without doing it
    current = active_uuid()
    held = runas.checked_out()
    results = []
    for account in accounts:
        active = account.uuid == current
        if active:
            def login():
                live = claude_login.read_live_login(keychain)
                return live.oauth if live else None
        else:
            def login(uuid=account.uuid):
                return renewer(keychain, uuid)
        usage, error, read_at, waiting = _read(account.uuid, active, login, fetch, force)
        readings = usage_history.readings(account.uuid)
        now = datetime.now(timezone.utc)
        ahead = predict(usage, readings, now)
        recent = [r for r in readings if now.timestamp() - r[0] <= TREND_SECONDS]
        results.append(AccountUsage(account, active, usage, error, account.uuid in held, read_at, waiting, ahead, recent))
    return results


def forecasts(items: list[AccountUsage]) -> dict[str, Forecast | None]:
    """Each account's run-out forecast, by uuid, for auto-switch."""
    return {item.account.uuid: item.forecast for item in items}
