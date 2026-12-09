"""Export and import saved accounts, for example to move them to another Mac.

An export file holds working logins, so it is written readable only by this
user. Importing never touches Claude Code's live login.
"""

import json
import re
from dataclasses import asdict
from pathlib import Path

from . import store
from .files import read_json, write_json_atomic
from .keychain import Keychain
from .lock import switch_lock
from .store import AccountStore, StoreError

FORMAT = "smartswap-export"
VERSION = 1
# An account id becomes a folder name and a Keychain name, so only these characters.
_ID = re.compile(r"[A-Za-z0-9-]+")


def export(keychain: Keychain, path: Path, key: str | None = None) -> int:
    accounts = AccountStore.load()
    chosen = [accounts.find(key)] if key else accounts.accounts
    entries = []
    for account in chosen:
        login = store.load_login(keychain, account.uuid)
        if login is None:
            continue
        entries.append({**asdict(account), "login": login})
    if not entries:
        raise StoreError("There is nothing to export.")
    write_json_atomic(path, {"format": FORMAT, "version": VERSION, "accounts": entries})
    return len(entries)


def import_file(keychain: Keychain, path: Path, force: bool = False) -> tuple[int, int]:
    """Return (added or replaced, skipped because already saved)."""
    try:
        data = read_json(path)
    except ValueError:
        data = None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise StoreError(f"{path} is not a Smart-Swap export file.")
    added = skipped = 0
    with switch_lock():
        accounts = AccountStore.load()
        for entry in data.get("accounts") or []:
            block, login = entry.get("oauth_account"), entry.get("login")
            uuid = block.get("accountUuid") if isinstance(block, dict) else None
            if not isinstance(login, dict) or not isinstance(uuid, str) or not _ID.fullmatch(uuid):
                continue
            if accounts.by_uuid(uuid) is not None and not force:
                skipped += 1
                continue
            account, _ = accounts.upsert(block)
            for field in ("disabled", "limit", "priority"):
                if field in entry:
                    setattr(account, field, entry[field])
            if entry.get("name"):
                try:
                    accounts.rename(account, str(entry["name"]))
                except StoreError:
                    pass  # the name is taken here; the account keeps its number
            store.save_login(keychain, account.uuid, login)
            added += 1
        accounts.save()
    return added, skipped
