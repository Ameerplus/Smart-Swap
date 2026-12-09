"""The login Claude Code is using right now.

Claude Code 2.1.332 keeps it in two places (see SPEC.md, "Observed facts"):

- a Keychain item with service `Claude Code-credentials`, whose value is JSON
  with `claudeAiOauth` (this account's tokens) and `mcpOAuth` (the person's
  MCP connector logins);
- `~/.claude.json`, whose `oauthAccount` block names the account.

Smart-Swap changes only `claudeAiOauth` in the first and only `oauthAccount`
in the second. Everything else in both stays exactly as Claude Code wrote it.
"""

import hashlib
import json
import os
import stat
import unicodedata
from dataclasses import dataclass
from typing import Any

from . import paths
from .files import read_json, write_text_atomic
from .keychain import Keychain

LIVE_SERVICE = "Claude Code-credentials"
OAUTH_KEY = "claudeAiOauth"
ACCOUNT_KEY = "oauthAccount"


def service_for(folder) -> str:
    """The Keychain item Claude Code uses when `CLAUDE_CONFIG_DIR` is `folder`:
    the usual name plus `-` and the first 8 hex digits of SHA-256 of the path."""
    text = unicodedata.normalize("NFC", str(folder))
    return f"{LIVE_SERVICE}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"


class LoginError(Exception):
    """The live login is missing or not in the expected shape."""


@dataclass
class LiveLogin:
    """The live Keychain item: its raw value, parsed value and account attribute."""

    raw: str
    data: dict[str, Any]
    keychain_account: str

    @property
    def oauth(self) -> dict[str, Any]:
        return self.data[OAUTH_KEY]


def read_live_login(keychain: Keychain) -> LiveLogin | None:
    """Return Claude Code's live Keychain login, or None when it is signed out."""
    raw = keychain.read(LIVE_SERVICE)
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise LoginError("Claude Code's Keychain login is not in a format Smart-Swap knows.") from None
    if not isinstance(data, dict) or not isinstance(data.get(OAUTH_KEY), dict):
        raise LoginError("Claude Code's Keychain login has no Claude account in it. Sign in with Claude Code first.")
    account = keychain.account_of(LIVE_SERVICE)
    if account is None:
        raise LoginError("Could not read the account name of Claude Code's Keychain login.")
    return LiveLogin(raw=raw, data=data, keychain_account=account)


def merged_live_value(live: LiveLogin, new_oauth: dict[str, Any]) -> str:
    """The live value with only `claudeAiOauth` replaced.

    Every other key, `mcpOAuth` included, keeps its value and its position.
    """
    merged = dict(live.data)
    merged[OAUTH_KEY] = new_oauth
    return json.dumps(merged, separators=(",", ":"), ensure_ascii=False)


def write_live_oauth(keychain: Keychain, live: LiveLogin, new_oauth: dict[str, Any]) -> None:
    keychain.write(LIVE_SERVICE, live.keychain_account, merged_live_value(live, new_oauth))


def restore_live_raw(keychain: Keychain, live: LiveLogin) -> None:
    """Put the live item back exactly as it was read."""
    keychain.write(LIVE_SERVICE, live.keychain_account, live.raw)


def read_oauth_account() -> dict[str, Any] | None:
    """The `oauthAccount` block from ~/.claude.json, or None if there is none."""
    data = read_json(paths.claude_json(), default={})
    block = data.get(ACCOUNT_KEY) if isinstance(data, dict) else None
    return block if isinstance(block, dict) else None


def write_oauth_account(block: dict[str, Any]) -> None:
    """Set `oauthAccount` in ~/.claude.json and leave every other key as it was.

    The file is read, changed in memory and written to a temporary file in the
    same folder, which is then renamed over it. The file keeps its permissions.
    """
    path = paths.claude_json()
    try:
        text = path.read_text(encoding="utf-8")
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        raise LoginError(f"{path} does not exist. Start Claude Code once, then try again.") from None
    data = json.loads(text)
    if not isinstance(data, dict):
        raise LoginError(f"{path} is not in a format Smart-Swap knows.")
    data[ACCOUNT_KEY] = block
    # Two-space indent and no final newline, as Claude Code 2.1.332 writes it.
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False), mode)
