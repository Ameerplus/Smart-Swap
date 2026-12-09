"""Usage for every saved account, gathered for display and for decisions.

The active account's usage is read with the live login, which Claude Code
keeps fresh. Every other account uses its saved login. Nothing here takes the
switch lock, because it makes network requests and writes nothing.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import claude_login, store
from .keychain import Keychain
from .store import Account
from .usage import Usage, UsageError, fetch_usage

Fetch = Callable[[dict[str, Any]], Usage]


@dataclass
class AccountUsage:
    account: Account
    active: bool
    usage: Usage | None = None
    error: str | None = None


def active_uuid() -> str | None:
    block = claude_login.read_oauth_account()
    uuid = block.get("accountUuid") if block else None
    return uuid if isinstance(uuid, str) and uuid else None


def _usage_or_error(oauth: dict[str, Any] | None, fetch: Fetch) -> tuple[Usage | None, str | None]:
    if oauth is None:
        return None, "No saved login. Sign in to this account with Claude Code and run `smartswap save`."
    try:
        return fetch(oauth), None
    except UsageError as error:
        return None, str(error)


def live_usage(keychain: Keychain, fetch: Fetch = fetch_usage) -> tuple[Usage | None, str | None]:
    """Usage of the account Claude Code is signed in to right now."""
    live = claude_login.read_live_login(keychain)
    return _usage_or_error(live.oauth if live else None, fetch)


def collect(keychain: Keychain, accounts: list[Account], fetch: Fetch = fetch_usage) -> list[AccountUsage]:
    current = active_uuid()
    results = []
    for account in accounts:
        if account.uuid == current:
            usage, error = live_usage(keychain, fetch)
        else:
            usage, error = _usage_or_error(store.load_login(keychain, account.uuid), fetch)
        results.append(AccountUsage(account, account.uuid == current, usage, error))
    return results
