"""Saving, switching and forgetting accounts.

Every function here takes the switch lock and loads the saved accounts again
inside it, so two Smart-Swap processes never write over each other.

A switch runs in this order:

1. Read the target's saved login. Stop if there is none.
2. Read the live login again and save it for the outgoing account. Claude Code
   may have refreshed it since it was last saved, and the old copy might no
   longer work.
3. Put the target's `claudeAiOauth` into the live Keychain value. `mcpOAuth`
   and any other key stay as they are.
4. Set `oauthAccount` in ~/.claude.json. If this fails, the live Keychain item
   is put back exactly as it was, so the two never disagree.

No step here refreshes a token or touches the network.
"""

import getpass
from dataclasses import dataclass

from . import claude_login, desktop, folders, history, renew, runas, store, usage_cache, usage_history
from .claude_login import LiveLogin, LoginError
from .keychain import Keychain
from .lock import switch_lock
from .store import Account, AccountStore, StoreError


@dataclass
class SaveResult:
    account: Account
    created: bool


@dataclass
class SwitchResult:
    target: Account
    already_active: bool
    outgoing: SaveResult | None


def _matching_saved(keychain: Keychain, accounts: AccountStore, live: LiveLogin) -> Account | None:
    """The saved account whose stored login is the live one."""
    for account in accounts.accounts:
        saved = store.load_login(keychain, account.uuid) or {}
        if saved.get("accessToken") and saved.get("accessToken") == live.oauth.get("accessToken"):
            return account
    return None


def _save_live(keychain: Keychain, accounts: AccountStore, live: LiveLogin, name: str | None = None) -> SaveResult:
    block = claude_login.read_oauth_account()
    if block is None or not block.get("accountUuid"):
        # Claude Code may drop the account details for a setup-token login.
        # The login itself still says which saved account it is.
        known = _matching_saved(keychain, accounts, live)
        if known is not None and known.oauth_account:
            block = known.oauth_account
    if block is None or not block.get("accountUuid"):
        raise LoginError(
            "Claude Code's account details are missing from ~/.claude.json, "
            "so the current login cannot be saved. Nothing was changed."
        )
    account, created = accounts.upsert(block, name)
    account.plan = store.plan_label(live.oauth) or account.plan
    store.save_login(keychain, account.uuid, live.oauth)
    accounts.save()
    return SaveResult(account, created)


def add_login(keychain: Keychain, oauth_account: dict, oauth: dict, name: str | None = None) -> SaveResult:
    """Save a login that is not the live one, for example from a separate
    sign-in. Claude Code's live login is not touched. If the account is the
    active one, the live login stays as it is and only Smart-Swap's copy changes."""
    with switch_lock():
        accounts = AccountStore.load()
        account, created = accounts.upsert(oauth_account, name)
        account.plan = store.plan_label(oauth) or account.plan
        store.save_login(keychain, account.uuid, oauth)
        accounts.save()
        return SaveResult(account, created)


def save_current(keychain: Keychain, name: str | None = None) -> SaveResult:
    """Save the account Claude Code is signed in to, or refresh its saved copy."""
    with switch_lock():
        live = claude_login.read_live_login(keychain)
        if live is None:
            raise LoginError("Claude Code is not signed in. Run `claude` and sign in, then try again.")
        return _save_live(keychain, AccountStore.load(), live, name)


def auto_save_active(keychain: Keychain) -> SaveResult | None:
    """Save the account Claude Code uses when it is not saved yet, so a new
    user's first account appears by itself. An account the person removed on
    purpose is left out. Returns the result when one was added."""
    block = claude_login.read_oauth_account() or {}
    uuid = block.get("accountUuid")
    accounts = AccountStore.load()
    if not uuid or accounts.by_uuid(uuid) is not None or uuid in accounts.removed:
        return None
    with switch_lock():
        accounts = AccountStore.load()
        live = claude_login.read_live_login(keychain)
        block = claude_login.read_oauth_account() or {}
        if live is None or block.get("accountUuid") != uuid or accounts.by_uuid(uuid) or uuid in accounts.removed:
            return None
        return _save_live(keychain, accounts, live)


def switch_to(keychain: Keychain, uuid: str, reason: str = "", kind: str = history.MANUAL) -> SwitchResult:
    """Make the saved account with `uuid` the one Claude Code uses. `reason`
    and `kind` go into the history, for "Recent switches"."""
    with switch_lock():
        accounts = AccountStore.load()
        target = accounts.by_uuid(uuid)
        if target is None:
            raise StoreError("That account is no longer saved. Run `smartswap accounts` to see the list.")
        if target.uuid in runas.checked_out():
            raise StoreError(
                f"Account {target.label} is in use by `smartswap run` in another terminal. Close that first."
            )
        target_oauth = store.load_login(keychain, target.uuid)
        if target_oauth is None:
            raise StoreError(
                f"The login for account {target.label} is missing from the Keychain. "
                "Sign in to it with Claude Code and run `smartswap save`."
            )

        live = claude_login.read_live_login(keychain)
        outgoing = _save_live(keychain, accounts, live) if live is not None else None
        if outgoing is not None and outgoing.account.uuid == target.uuid:
            return SwitchResult(target=outgoing.account, already_active=True, outgoing=None)

        if live is None:
            live = LiveLogin(raw="", data={}, keychain_account=getpass.getuser())
        claude_login.write_live_oauth(keychain, live, target_oauth)
        try:
            claude_login.write_oauth_account(target.oauth_account)
        except BaseException:
            if live.raw:
                claude_login.restore_live_raw(keychain, live)
            else:
                keychain.delete(claude_login.LIVE_SERVICE, live.keychain_account)
            raise
        history.record(outgoing.account.number if outgoing else None, target.number, reason=reason, kind=kind)
        return SwitchResult(target=target, already_active=False, outgoing=outgoing)


def rename(key: str, name: str) -> Account:
    with switch_lock():
        accounts = AccountStore.load()
        account = accounts.find(key)
        accounts.rename(account, name)
        accounts.save()
        return account


def change_account(key: str, change) -> Account:
    """Find an account by number or name and apply `change` to it, under the lock."""
    with switch_lock():
        accounts = AccountStore.load()
        account = accounts.find(key)
        change(account)
        accounts.save()
        return account


def renumber(key: str, number: int) -> tuple[Account, Account | None]:
    """Give an account a new number. If another account has it, the two swap."""
    if number < 1:
        raise StoreError("Account numbers start at 1.")
    with switch_lock():
        accounts = AccountStore.load()
        account = accounts.find(key)
        other = next((a for a in accounts.accounts if a.number == number), None)
        if other is account:
            return account, None
        if other is not None:
            other.number = account.number
        account.number = number
        accounts.accounts.sort(key=lambda a: a.number)
        accounts.save()
        return account, other


def fill_missing_plans(keychain: Keychain) -> None:
    """Give accounts saved before plans were recorded their plan name."""
    if all(a.plan for a in AccountStore.load().accounts):
        return
    with switch_lock():
        accounts = AccountStore.load()
        for account in accounts.accounts:
            if not account.plan:
                account.plan = store.plan_label(store.load_login(keychain, account.uuid) or {})
        accounts.save()


def set_disabled(uuid: str, disabled: bool) -> Account:
    with switch_lock():
        accounts = AccountStore.load()
        account = accounts.by_uuid(uuid)
        if account is None:
            raise StoreError("That account is no longer saved.")
        account.disabled = disabled
        accounts.save()
        return account


def forget(keychain: Keychain, uuid: str) -> Account:
    """Remove a saved account and everything kept for it: its saved login, its
    run folder and that folder's Keychain item, its Claude Desktop profile, its
    folder links and its cached usage. The live login is not touched."""
    with switch_lock():
        accounts = AccountStore.load()
        account = accounts.by_uuid(uuid)
        if account is None:
            raise StoreError("That account is no longer saved.")
        if account.uuid in runas.checked_out():
            raise StoreError(f"Account {account.label} is in use by `smartswap run`. Close that terminal first.")
        if desktop.is_open(account.uuid):
            raise StoreError(f"Account {account.label} has a Claude Desktop window open. Close it first.")
        store.delete_login(keychain, account.uuid)
        runas.discard(keychain, account.uuid)
        desktop.discard(account.uuid)
        folders.forget(account.uuid)
        usage_cache.forget(account.uuid)
        usage_history.forget(account.uuid)
        renew.forget(account.uuid)
        accounts.remove(account)
        accounts.save()
        return account
