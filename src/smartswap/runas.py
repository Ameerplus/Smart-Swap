"""Run Claude Code as a chosen account in one terminal, leaving the active login alone.

Claude Code keeps a login made under `CLAUDE_CONFIG_DIR` in its own Keychain
item (SPEC.md, "Signing in to another account"). So each account gets a run
folder. Everything in `~/.claude` is linked into it, except files that belong
to one account or to the background-session service, so settings, skills,
plugins and history stay shared. Its `.claude.json` is a copy of
`~/.claude.json` with this account's `oauthAccount`.

A login must have one holder at a time: renewing it replaces the tokens, so a
second copy stops working (SPEC.md, "Renewing a saved login"). While a run is
open the account is checked out: its login lives in the run folder's Keychain
item, Smart-Swap does not renew or switch to it, and Claude Code in that
folder renews it. When the last run of the account ends, the login is checked
back in, with whatever renewal happened, and removed from the run folder.
A run that ended without checking in (a closed terminal) is checked in by the
next Smart-Swap action.
"""

import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import claude_cli, claude_login, paths, store
from .files import read_json, write_json_atomic, write_text_atomic
from .claude_login import service_for
from .keychain import Keychain
from .lock import switch_lock
from .store import Account, AccountStore, StoreError

# Entries in ~/.claude that belong to one account or to the background-session
# service, so a run folder does not share them.
NOT_SHARED = {
    ".credentials.json",
    "daemon",
    "daemon-auth-cooldown",
    "daemon-auth-status.json",
    "daemon.log",
    "jobs",
    "policy-limits.json",
    "policy-limits.json.signature.json",
    "policy-limits.json.stamp.json",
    "remote-settings.json",
    "remote-settings.json.synced-at",
}

Alive = Callable[[int], bool]


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def runs_dir() -> Path:
    return paths.data_dir() / "run"


def folder_for(uuid: str) -> Path:
    return runs_dir() / store.folder_name(uuid)


def _lease_file(uuid: str) -> Path:
    return runs_dir() / f"{store.folder_name(uuid)}.lease"


def _lease(uuid: str) -> dict[str, Any] | None:
    try:
        data = read_json(_lease_file(uuid))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def checked_out() -> set[str]:
    """Uuids of accounts whose login is held by a run right now."""
    found = set()
    for file in runs_dir().glob("*.lease") if runs_dir().exists() else []:
        try:
            data = read_json(file)
        except ValueError:
            continue
        if isinstance(data, dict) and isinstance(data.get("uuid"), str):
            found.add(data["uuid"])
    return found


def _folder_item(keychain: Keychain, uuid: str) -> dict[str, Any]:
    raw = keychain.read(service_for(folder_for(uuid)))
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def held_login(keychain: Keychain, uuid: str) -> dict[str, Any] | None:
    """The login a run holds for `uuid`, or None when it is not checked out."""
    if _lease(uuid) is None:
        return None
    oauth = _folder_item(keychain, uuid).get(claude_login.OAUTH_KEY)
    return oauth if isinstance(oauth, dict) else None


def _keychain_account(keychain: Keychain, service: str) -> str:
    return keychain.account_of(service) or os.environ.get("USER") or "claude-code-user"


def _prepare_folder(account: Account) -> Path:
    folder = folder_for(account.uuid)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    shared = paths.home() / ".claude"
    if shared.is_dir():
        for entry in shared.iterdir():
            link = folder / entry.name
            if entry.name in NOT_SHARED or link.exists() or link.is_symlink():
                continue
            link.symlink_to(entry)
    settings = read_json(paths.claude_json(), default={}) or {}
    settings[claude_login.ACCOUNT_KEY] = account.oauth_account
    write_text_atomic(folder / ".claude.json", json.dumps(settings, indent=2, ensure_ascii=False))
    return folder


def check_out(keychain: Keychain, key: str, pid: int, alive: Alive = _alive) -> Account:
    """Hand the account's login to its run folder. Several runs of the same
    account share one checkout."""
    reclaim(keychain, alive)
    with switch_lock():
        account = AccountStore.load().find(key)
        if account.uuid == (claude_login.read_oauth_account() or {}).get("accountUuid"):
            raise StoreError(
                f"Account {account.label} is the active one. Just run `claude` here, or switch to another account first."
            )
        lease = _lease(account.uuid)
        if lease is None:
            saved = store.load_login(keychain, account.uuid)
            if saved is None:
                raise StoreError(f"There is no saved login for account {account.label}. Sign in to it again.")
            lease = {"uuid": account.uuid, "pids": []}
            _prepare_folder(account)
            service = service_for(folder_for(account.uuid))
            item = _folder_item(keychain, account.uuid)
            item[claude_login.OAUTH_KEY] = saved
            keychain.write(service, _keychain_account(keychain, service), json.dumps(item, separators=(",", ":")))
        else:
            _prepare_folder(account)  # pick up anything new in ~/.claude
        lease["pids"] = sorted({*lease["pids"], pid})
        paths.ensure_data_dir()
        runs_dir().mkdir(exist_ok=True, mode=0o700)
        write_json_atomic(_lease_file(account.uuid), lease)
        return account


def _check_in_locked(keychain: Keychain, uuid: str) -> None:
    service = service_for(folder_for(uuid))
    item = _folder_item(keychain, uuid)
    oauth = item.pop(claude_login.OAUTH_KEY, None)
    if isinstance(oauth, dict) and AccountStore.load().by_uuid(uuid) is not None:
        store.save_login(keychain, uuid, oauth)
    if item:  # keep the run folder's connector logins for next time
        keychain.write(service, _keychain_account(keychain, service), json.dumps(item, separators=(",", ":")))
    else:
        account = keychain.account_of(service)
        if account is not None:
            keychain.delete(service, account)
    _lease_file(uuid).unlink(missing_ok=True)


def check_in(keychain: Keychain, uuid: str, pid: int, alive: Alive = _alive) -> None:
    with switch_lock():
        lease = _lease(uuid)
        if lease is None:
            return
        lease["pids"] = [p for p in lease["pids"] if p != pid and alive(p)]
        if lease["pids"]:
            write_json_atomic(_lease_file(uuid), lease)
        else:
            _check_in_locked(keychain, uuid)


def discard(keychain: Keychain, uuid: str) -> None:
    """Remove the account's run folder and that folder's Keychain item, which
    may hold connector logins. For an account that is being removed."""
    service = service_for(folder_for(uuid))
    holder = keychain.account_of(service)
    if holder is not None:
        keychain.delete(service, holder)
    shutil.rmtree(folder_for(uuid), ignore_errors=True)


def reclaim(keychain: Keychain, alive: Alive = _alive) -> None:
    """Check in every account whose runs have all ended."""
    if not runs_dir().exists():
        return
    with switch_lock():
        for uuid in checked_out():
            lease = _lease(uuid) or {}
            if not any(alive(p) for p in lease.get("pids", [])):
                _check_in_locked(keychain, uuid)


def run(keychain: Keychain, key: str, claude_args: list[str], runner=subprocess.run) -> int:
    """Run `claude` as the account in this terminal and wait for it to end.
    For the active account that is plain `claude`, with nothing checked out."""
    account = AccountStore.load().find(key)
    program = claude_cli.claude()
    if account.uuid == (claude_login.read_oauth_account() or {}).get("accountUuid"):
        return runner([program, *claude_args], env=claude_cli.env()).returncode
    pid = os.getpid()
    account = check_out(keychain, key, pid)
    try:
        env = claude_cli.env(CLAUDE_CONFIG_DIR=str(folder_for(account.uuid)))
        return runner([program, *claude_args], env=env).returncode
    finally:
        check_in(keychain, account.uuid, pid)

