"""One auto-switch check.

`check_once` is what a timer calls (the menu bar app will call it on a
schedule). It reads the settings, gathers usage, asks `choose` whether to
move, and switches if so. The decision itself lives in `choose` so it can be
tested without a Keychain or a network.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from . import choose, history, overview, switch
from .keychain import Keychain
from .overview import Fetch
from .settings import Settings
from .store import Account, AccountStore
from .usage import fetch_usage


@dataclass
class CheckResult:
    switched_to: Account | None
    message: str


def check_once(keychain: Keychain, now: datetime | None = None, fetch: Fetch = fetch_usage) -> CheckResult:
    settings = Settings.load()
    if not settings.auto_switch:
        return CheckResult(None, "Auto-switch is off.")
    now = now or datetime.now(timezone.utc)
    accounts = AccountStore.load().accounts
    gathered = overview.collect(keychain, accounts, fetch)
    candidates = overview.candidates(gathered)
    active = overview.active_uuid()
    decision = choose.auto_switch_decision(candidates, active, settings.limit, now, overview.forecasts(gathered))
    if decision is None:
        active_account, active_usage = next(((a, u) for a, u in candidates if a.uuid == active), (None, None))
        if active_usage is None:
            return CheckResult(None, "Usage of the active account could not be read. No switch made.")
        limit = active_account.limit_or(settings.limit)
        if not choose.needs_switch(active_usage, limit, now):
            return CheckResult(None, f"Under {limit:g}%. No switch needed.")
        unknown = sum(1 for a, u in candidates if a.uuid != active and u is None)
        if unknown:
            return CheckResult(
                None,
                f"At or over {limit:g}%, and usage could not be read for {unknown} other "
                f"account(s). Staying on this one.",
            )
        return CheckResult(None, "Every other account is disabled or at its limit. Staying on this one.")
    result = switch.switch_to(keychain, decision.target.uuid, decision.reason, history.AUTO)
    return CheckResult(result.target, f"Switched to account {result.target.label}: {decision.reason}.")
