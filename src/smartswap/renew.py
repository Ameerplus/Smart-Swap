"""Renewing the saved login of an account that is not active.

Measured on 2026-12-09 (SPEC.md, "Renewing a saved login"): a renewal
replaces both tokens, the old access token stops working at once, and the new
one lasts 8 hours. So the new login is saved before anything else, and the
request is never sent twice with the same refresh token.

Rules:
- Never the active account. Claude Code owns that login (safety rule 5).
- Take the switch lock, then read the saved login again. If it no longer needs
  renewal, another process just renewed it.
- Skip an account for a while after it stopped being active, because open
  Claude Code sessions may still hold its login.
- After a refusal, do not ask again for the same refresh token. A new save of
  the account clears that.
"""

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from . import claude_login, history, paths, runas, store
from .files import read_json, write_json_atomic
from .keychain import Keychain, KeychainError
from .lock import switch_lock
from .store import AccountStore

TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
TIMEOUT_SECONDS = 30
RENEW_WITHIN_MS = 5 * 60 * 1000
QUIET_AFTER_SWITCH_SECONDS = 10 * 60


class RenewError(Exception):
    """The login could not be renewed. The message is safe to show."""


Post = Callable[[dict[str, Any]], dict[str, Any]]


def _now_ms() -> float:
    return time.time() * 1000


def needs_renewal(oauth: dict[str, Any], now_ms: float) -> bool:
    expires_at = oauth.get("expiresAt")
    return not isinstance(expires_at, (int, float)) or expires_at - now_ms <= RENEW_WITHIN_MS


def renewal_ended(oauth: dict[str, Any], now_ms: float) -> bool:
    ends = oauth.get("refreshTokenExpiresAt")
    return not oauth.get("refreshToken") or (isinstance(ends, (int, float)) and ends <= now_ms)


def renewed_oauth(old: dict[str, Any], data: dict[str, Any], now_ms: float) -> dict[str, Any]:
    """The saved login after a renewal: new tokens and times, other fields kept."""
    new = dict(old)
    new["accessToken"] = data["access_token"]
    new["refreshToken"] = data.get("refresh_token") or old["refreshToken"]
    new["expiresAt"] = int(now_ms + data["expires_in"] * 1000)
    if isinstance(data.get("refresh_token_expires_in"), (int, float)):
        new["refreshTokenExpiresAt"] = int(now_ms + data["refresh_token_expires_in"] * 1000)
    if isinstance(data.get("scope"), str) and data["scope"].strip():
        new["scopes"] = data["scope"].split()
    return new


def post_refresh(oauth: dict[str, Any]) -> dict[str, Any]:
    """One renewal request, as Claude Code 2.1.332 sends it. No retry."""
    body = {
        "grant_type": "refresh_token",
        "refresh_token": oauth["refreshToken"],
        "client_id": CLIENT_ID,
        "scope": " ".join(oauth.get("scopes") or []),
    }

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    request = urllib.request.Request(
        TOKEN_URL,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "smartswap"},
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT_SECONDS) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise RenewError(f"refused:{error.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise RenewError("Could not reach Anthropic to renew this login. It will try again.") from None
    if not isinstance(data, dict) or not data.get("access_token") or not isinstance(data.get("expires_in"), (int, float)):
        raise RenewError("Anthropic answered the renewal in a format Smart-Swap does not know.")
    return data


# Refusals, remembered by a fingerprint of the refresh token, never the token.

def _failures_file():
    return paths.data_dir() / "renew-refused.json"


def _fingerprint(oauth: dict[str, Any]) -> str:
    return hashlib.sha256(str(oauth.get("refreshToken")).encode()).hexdigest()[:16]


def _refused(uuid: str, oauth: dict[str, Any]) -> bool:
    try:
        data = read_json(_failures_file(), default={})
    except ValueError:
        return False
    return isinstance(data, dict) and data.get(uuid) == _fingerprint(oauth)


def _remember_refusal(uuid: str, oauth: dict[str, Any]) -> None:
    try:
        data = read_json(_failures_file(), default={})
    except ValueError:
        data = {}
    data = data if isinstance(data, dict) else {}
    data[uuid] = _fingerprint(oauth)
    paths.ensure_data_dir()
    write_json_atomic(_failures_file(), data)


def forget(uuid: str) -> None:
    try:
        data = read_json(_failures_file(), default={})
    except ValueError:
        return
    if isinstance(data, dict) and data.pop(uuid, None) is not None:
        write_json_atomic(_failures_file(), data)


RETRY_AFTER_SECONDS = 15 * 60
TRY_LATER = "Login expired. Renewing did not work just now; it will try again in a few minutes."
# When a renewal failed for a passing reason (no network, server busy), the
# next attempt for that account waits until this time. Kept for this run only.
_retry_after: dict[str, float] = {}

SIGN_IN_AGAIN = "This login has ended. Sign in to this account with Claude Code again, then save it."
JUST_SWITCHED = "Login expired. It renews a few minutes after switching away."


def _recently_active(uuid: str, now: datetime) -> bool:
    account = AccountStore.load().by_uuid(uuid)
    for entry in history.load():
        if (now - entry.at).total_seconds() > QUIET_AFTER_SWITCH_SECONDS:
            break
        if account is not None and entry.from_number == account.number:
            return True
    return False


def renew_if_needed(keychain: Keychain, uuid: str, post: Post = post_refresh) -> dict[str, Any] | None:
    """Return the saved login for `uuid`, renewed first when it is about to
    expire. Returns the login unchanged when renewal is not needed or not
    allowed yet. Raises RenewError with a message to show when it failed."""
    held = runas.held_login(keychain, uuid)
    if held is not None:
        return held  # a run holds it; Claude Code there renews it
    saved = store.load_login(keychain, uuid)
    if saved is None or not needs_renewal(saved, _now_ms()):
        return saved
    with switch_lock():
        saved = store.load_login(keychain, uuid)
        now_ms = _now_ms()
        if saved is None or not needs_renewal(saved, now_ms):
            return saved
        active = claude_login.read_oauth_account() or {}
        live = claude_login.read_live_login(keychain)
        if active.get("accountUuid") == uuid or (live and live.oauth.get("refreshToken") == saved.get("refreshToken")):
            return saved
        if renewal_ended(saved, now_ms) or _refused(uuid, saved):
            raise RenewError(SIGN_IN_AGAIN)
        if _recently_active(uuid, datetime.now(timezone.utc)):
            raise RenewError(JUST_SWITCHED)
        if time.time() < _retry_after.get(uuid, 0):
            raise RenewError(TRY_LATER)
        try:
            data = post(saved)
        except RenewError as error:
            if str(error) in ("refused:400", "refused:401"):
                _remember_refusal(uuid, saved)
                raise RenewError(SIGN_IN_AGAIN) from None
            _retry_after[uuid] = time.time() + RETRY_AFTER_SECONDS
            raise RenewError(TRY_LATER) from None
        new = renewed_oauth(saved, data, now_ms)
        try:
            store.save_login(keychain, uuid, new)
        except KeychainError:
            store.save_login(keychain, uuid, new)  # retry the write, never the request
        return new
