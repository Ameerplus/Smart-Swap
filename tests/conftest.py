"""Shared fixtures and the safety guard every test runs under.

The guard is autouse, so it applies from the first test on:

- HOME points at a fresh temporary folder, so every path Smart-Swap works
  out lands there instead of in the real home folder.
- Running the real `security` tool fails the test, because HOME does not
  redirect the Keychain.
- Opening a network connection fails the test.
- The command's Keychain is an in-memory fake.
- `claude` is found as plain "claude", whatever is installed.
"""

import json
import subprocess
import urllib.request
from pathlib import Path

import pytest

from smartswap import keychain, paths
from smartswap.claude_login import LIVE_SERVICE
from smartswap.keychain import MemoryKeychain

REAL_HOME = Path.home()

ACCOUNT_A = {
    "accountUuid": "uuid-aaaa",
    "emailAddress": "alice@example.com",
    "displayName": "Alice",
    "organizationUuid": "org-1",
    "organizationName": "Alice's Org",
    "organizationType": "claude_max",
    "billingType": "stripe_subscription",
    "seatTier": None,
}
ACCOUNT_B = {
    "accountUuid": "uuid-bbbb",
    "emailAddress": "bob@example.com",
    "displayName": "Bob",
    "organizationUuid": "org-2",
    "organizationName": "Bob's Org",
    "organizationType": "claude_pro",
    "billingType": "stripe_subscription",
    "seatTier": None,
}

# Recognisable fake secrets, so tests can check that none ever reaches output.
SECRET_MARK = "SECRET-DO-NOT-PRINT"


def oauth_for(tag: str, expires_at: int = 4_102_444_800_000) -> dict:
    return {
        "accessToken": f"{SECRET_MARK}-access-{tag}",
        "refreshToken": f"{SECRET_MARK}-refresh-{tag}",
        "expiresAt": expires_at,
        "refreshTokenExpiresAt": expires_at,
        "scopes": ["user:inference", "user:profile"],
        "subscriptionType": "max",
        "subscriptionTypeSource": "profile",
        "rateLimitTier": "default_claude_max_20x",
    }


MCP_OAUTH = {
    "server-one|abc": {"serverName": "one", "accessToken": f"{SECRET_MARK}-mcp-1", "expiresAt": 123, "nested": [1, {"x": "é"}]},
    "server-two|def": {"serverName": "two", "accessToken": f"{SECRET_MARK}-mcp-2", "scope": ""},
}


@pytest.fixture(autouse=True)
def _safety_guard(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    assert Path.home() == home and paths.home() != REAL_HOME

    real_run = subprocess.run

    def guarded_run(cmd, *args, **kwargs):
        program = cmd[0] if isinstance(cmd, (list, tuple)) else str(cmd).split()[0]
        if Path(str(program)).name == "security":
            pytest.fail("A test tried to run the real `security` tool.")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", guarded_run)

    def no_network(*args, **kwargs):
        pytest.fail("A test tried to open a network connection.")

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", no_network)
    monkeypatch.setattr(urllib.request, "urlopen", no_network)

    fake = MemoryKeychain()
    monkeypatch.setattr(keychain, "default_keychain", lambda: fake)
    # Tests never depend on where (or whether) Claude Code is installed.
    from smartswap import claude_cli

    monkeypatch.setattr(claude_cli, "claude", lambda: "claude")
    yield fake
    assert paths.home() != REAL_HOME


@pytest.fixture
def kc(_safety_guard) -> MemoryKeychain:
    """The in-memory Keychain the command is using in this test."""
    return _safety_guard


@pytest.fixture
def claude_home(kc):
    """A home folder where Claude Code is signed in to account A."""
    return sign_in(kc, ACCOUNT_A, oauth_for("a"))


def sign_in(kc: MemoryKeychain, oauth_account: dict, oauth: dict, extra_keys: dict | None = None) -> Path:
    """Make the fake home look like Claude Code signed in to `oauth_account`."""
    live = {"claudeAiOauth": oauth, "mcpOAuth": MCP_OAUTH}
    kc.items[(LIVE_SERVICE, "macuser")] = json.dumps(live, separators=(",", ":"))
    path = paths.claude_json()
    existing = json.loads(path.read_text()) if path.exists() else {
        "numStartups": 42,
        "projects": {"/tmp/x": {"allowedTools": [], "history": ["one", "two"]}},
        "theme": "dark",
        "userID": "abc123",
        "zeta": {"deep": [1, 2.5, None, True]},
    }
    existing.update(extra_keys or {})
    existing["oauthAccount"] = oauth_account
    path.write_text(json.dumps(existing, indent=2))
    path.chmod(0o600)
    return path


def live_value(kc: MemoryKeychain) -> dict:
    return json.loads(kc.items[(LIVE_SERVICE, "macuser")])
