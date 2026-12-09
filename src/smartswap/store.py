"""Saved accounts.

Each saved account has two parts:

- its `claudeAiOauth` login, kept in the Keychain under service `Smart-Swap`
  with the Claude account UUID as the account attribute;
- its details (number, short name, email, organisation, UUID and the
  `oauthAccount` block from ~/.claude.json), kept in `accounts.json` in the
  data folder. That file holds no secrets, is readable only by this user and
  is always written atomically.

Numbers are given out once and never reused while the account is saved, so
"account 2" keeps meaning the same account.
"""

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from . import paths
from .files import read_json, write_json_atomic
from .keychain import Keychain

SAVED_SERVICE = "Smart-Swap"
FILE_VERSION = 1
# Ids of setup-token accounts start with this (see `tokens`).
TOKEN_ID_PREFIX = "token-"


class StoreError(Exception):
    """A saved account could not be found, named or read."""


@dataclass
class Account:
    number: int
    uuid: str
    email: str = ""
    org_name: str = ""
    name: str = ""
    oauth_account: dict[str, Any] = field(default_factory=dict)
    # A disabled account stays saved but is skipped by next, best and auto-switch.
    disabled: bool = False
    # Its own auto-switch limit; None means the global one.
    limit: int | None = None
    # Higher goes first when choosing an account; default 0.
    priority: int = 0
    # The plan shown in the menu, for example "Team" or "Max 5x".
    plan: str = ""

    def limit_or(self, default: float) -> float:
        return default if self.limit is None else self.limit

    @property
    def label(self) -> str:
        """How messages refer to the account, for example `2 (work, me@example.com)`."""
        parts = [p for p in (self.name, self.email) if p]
        return f"{self.number} ({', '.join(parts)})" if parts else str(self.number)


def plan_label(oauth: dict[str, Any]) -> str:
    """A short plan name from a saved login, for example "Team" or "Max 5x"."""
    kind = str(oauth.get("subscriptionType") or "").lower()
    tier = str(oauth.get("rateLimitTier") or "").lower()
    if kind == "max":
        for size in ("20x", "5x"):
            if size in tier:
                return f"Max {size}"
        return "Max"
    return {"team": "Team", "enterprise": "Enterprise", "pro": "Pro", "free": "Free"}.get(kind, "")


def display_title(account: "Account") -> str:
    """The card title: the short name, else the organisation, but "Personal"
    for the organisation Anthropic names after the person's email."""
    if account.name:
        return account.name
    org = account.org_name
    if not org or org.endswith("'s Organization") or org.endswith("’s Organization"):
        return "Personal"
    return org


def folder_name(uuid: str) -> str:
    """The name of an account's own folders: the first 8 characters of a Claude
    account id. Setup-token ids all start the same, so those use the whole id."""
    return uuid if uuid.startswith(TOKEN_ID_PREFIX) else uuid[:8]


def details_from_oauth_account(block: dict[str, Any]) -> dict[str, str]:
    return {
        "uuid": str(block.get("accountUuid") or ""),
        "email": str(block.get("emailAddress") or ""),
        "org_name": str(block.get("organizationName") or ""),
    }


class AccountStore:
    """The list of saved accounts, loaded from and saved to `accounts.json`."""

    def __init__(self, accounts: list[Account] | None = None, removed: list[str] | None = None):
        self.accounts: list[Account] = accounts or []
        # Accounts the person removed on purpose, so they are not added back by themselves.
        self.removed: list[str] = removed or []

    @classmethod
    def load(cls) -> "AccountStore":
        data = read_json(paths.accounts_file(), default={"version": FILE_VERSION, "accounts": []})
        try:
            accounts = [Account(**item) for item in data.get("accounts", [])]
        except TypeError:
            raise StoreError(f"{paths.accounts_file()} is not in a format Smart-Swap knows.") from None
        removed = [u for u in data.get("removed", []) if isinstance(u, str)]
        return cls(sorted(accounts, key=lambda a: a.number), removed)

    def save(self) -> None:
        paths.ensure_data_dir()
        data = {"version": FILE_VERSION, "accounts": [asdict(a) for a in self.accounts], "removed": self.removed}
        write_json_atomic(paths.accounts_file(), data)

    def by_uuid(self, uuid: str | None) -> Account | None:
        return next((a for a in self.accounts if uuid and a.uuid == uuid), None)

    def find(self, key: str) -> Account:
        """Find an account by number or by short name (any letter case)."""
        key = key.strip()
        if key.isdigit():
            match = next((a for a in self.accounts if a.number == int(key)), None)
        else:
            match = next((a for a in self.accounts if a.name and a.name.lower() == key.lower()), None)
        if match is None:
            raise StoreError(f"No saved account {key!r}. Run `smartswap accounts` to see the list.")
        return match

    def next_number(self) -> int:
        return max((a.number for a in self.accounts), default=0) + 1

    def upsert(self, oauth_account: dict[str, Any], name: str | None = None) -> tuple[Account, bool]:
        """Add the account or refresh its details. Return it and whether it is new."""
        details = details_from_oauth_account(oauth_account)
        if not details["uuid"]:
            raise StoreError("Claude Code's account has no UUID in ~/.claude.json.")
        account = self.by_uuid(details["uuid"])
        created = account is None
        if details["uuid"] in self.removed:
            self.removed.remove(details["uuid"])
        if account is None:
            account = Account(number=self.next_number(), **details)
            self.accounts.append(account)
        else:
            account.email, account.org_name = details["email"], details["org_name"]
        account.oauth_account = oauth_account
        if name is not None:
            self.rename(account, name)
        return account, created

    def rename(self, account: Account, name: str) -> None:
        name = name.strip()
        if not name:
            raise StoreError("A name cannot be empty.")
        if name.isdigit():
            raise StoreError("A name cannot be only digits, because numbers already pick accounts.")
        clash = next((a for a in self.accounts if a is not account and a.name.lower() == name.lower()), None)
        if clash is not None:
            raise StoreError(f"Account {clash.number} is already called {name!r}.")
        account.name = name

    def remove(self, account: Account) -> None:
        self.accounts = [a for a in self.accounts if a.uuid != account.uuid]
        if account.uuid not in self.removed:
            self.removed.append(account.uuid)


def save_login(keychain: Keychain, uuid: str, oauth: dict[str, Any]) -> None:
    keychain.write(SAVED_SERVICE, uuid, json.dumps(oauth, separators=(",", ":")))


def load_login(keychain: Keychain, uuid: str) -> dict[str, Any] | None:
    raw = keychain.read(SAVED_SERVICE, uuid)
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise StoreError("A saved login in the Keychain is not in a format Smart-Swap knows.") from None
    return data if isinstance(data, dict) else None


def delete_login(keychain: Keychain, uuid: str) -> bool:
    return keychain.delete(SAVED_SERVICE, uuid)
