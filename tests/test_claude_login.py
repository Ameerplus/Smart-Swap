import json
import os

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, MCP_OAUTH, live_value, oauth_for, sign_in

from smartswap import claude_login, paths
from smartswap.claude_login import LIVE_SERVICE, LoginError


def test_read_live_login(kc, claude_home):
    live = claude_login.read_live_login(kc)
    assert live.keychain_account == "macuser"
    assert live.oauth == oauth_for("a")
    assert live.data["mcpOAuth"] == MCP_OAUTH


def test_signed_out_returns_none(kc):
    assert claude_login.read_live_login(kc) is None


def test_live_login_without_claude_account_is_refused(kc):
    kc.items[(LIVE_SERVICE, "macuser")] = json.dumps({"mcpOAuth": MCP_OAUTH})
    with pytest.raises(LoginError):
        claude_login.read_live_login(kc)


def test_merge_replaces_only_claude_ai_oauth(kc, claude_home):
    kc.items[(LIVE_SERVICE, "macuser")] = json.dumps(
        {"claudeAiOauth": oauth_for("a"), "mcpOAuth": MCP_OAUTH, "futureKey": {"k": [1]}}, separators=(",", ":")
    )
    live = claude_login.read_live_login(kc)
    before_mcp = json.dumps(json.loads(live.raw)["mcpOAuth"], separators=(",", ":"), ensure_ascii=False)
    claude_login.write_live_oauth(kc, live, oauth_for("b"))
    after = live_value(kc)
    assert list(after) == ["claudeAiOauth", "mcpOAuth", "futureKey"]
    assert after["claudeAiOauth"] == oauth_for("b")
    assert json.dumps(after["mcpOAuth"], separators=(",", ":"), ensure_ascii=False) == before_mcp
    assert after["futureKey"] == {"k": [1]}


def test_restore_puts_back_exact_bytes(kc, claude_home):
    live = claude_login.read_live_login(kc)
    claude_login.write_live_oauth(kc, live, oauth_for("b"))
    claude_login.restore_live_raw(kc, live)
    assert kc.items[(LIVE_SERVICE, "macuser")] == live.raw


def test_write_oauth_account_keeps_every_other_key(kc, claude_home):
    before = json.loads(claude_home.read_text())
    claude_home.chmod(0o644)
    claude_login.write_oauth_account(ACCOUNT_B)
    after = json.loads(claude_home.read_text())
    assert after["oauthAccount"] == ACCOUNT_B
    assert {k: v for k, v in after.items() if k != "oauthAccount"} == {
        k: v for k, v in before.items() if k != "oauthAccount"
    }
    assert list(after) == list(before)
    assert claude_home.stat().st_mode & 0o777 == 0o644
    assert os.listdir(claude_home.parent) == [".claude.json"]


def test_read_oauth_account(claude_home):
    assert claude_login.read_oauth_account() == ACCOUNT_A


def test_missing_claude_json(kc):
    assert claude_login.read_oauth_account() is None
    with pytest.raises(LoginError):
        claude_login.write_oauth_account(ACCOUNT_A)
    assert not paths.claude_json().exists()


def test_sign_in_helper_keeps_extra_keys(kc):
    sign_in(kc, ACCOUNT_A, oauth_for("a"), extra_keys={"custom": 1})
    assert json.loads(paths.claude_json().read_text())["custom"] == 1
