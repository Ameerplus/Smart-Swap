"""Accounts added from a long-lived token made with `claude setup-token`.

Such a token signs in for about a year and can only send messages (scope
`user:inference`). It has no refresh token, and Anthropic does not say which
account it belongs to, so Smart-Swap gives it its own id. Usage cannot be
read with it.
"""

import hashlib
import time

from . import store, switch
from .keychain import Keychain
from .store import StoreError

TOKEN_PREFIX = "sk-ant-oat"
API_KEY_PREFIX = "sk-ant-api"
ID_PREFIX = store.TOKEN_ID_PREFIX
YEAR_MS = 365 * 24 * 60 * 60 * 1000


def is_token_account(uuid: str) -> bool:
    return uuid.startswith(ID_PREFIX)


def add_token(keychain: Keychain, token: str, email: str | None = None, name: str | None = None) -> switch.SaveResult:
    token = token.strip()
    if token.startswith(API_KEY_PREFIX):
        raise StoreError("That is an API key. Smart-Swap adds setup tokens from `claude setup-token`, not API keys.")
    if not token.startswith(TOKEN_PREFIX):
        raise StoreError("That does not look like a token from `claude setup-token`. It starts with sk-ant-oat.")
    uuid = ID_PREFIX + hashlib.sha256(token.encode()).hexdigest()[:12]
    block = {"accountUuid": uuid, "emailAddress": email or f"token-{uuid[len(ID_PREFIX):][:6]}@smart-swap.invalid"}
    expires = int(time.time() * 1000 + YEAR_MS)
    oauth = {
        "accessToken": token,
        "refreshToken": "",
        "expiresAt": expires,
        "refreshTokenExpiresAt": expires,
        "scopes": ["user:inference"],
        "subscriptionType": None,
        "rateLimitTier": None,
    }
    result = switch.add_login(keychain, block, oauth, name)
    switch.change_account(str(result.account.number), lambda a: setattr(a, "plan", "Setup token"))
    result.account.plan = "Setup token"
    return result
