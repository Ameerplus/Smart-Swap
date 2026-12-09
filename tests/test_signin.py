import hashlib
import json
import subprocess

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, SECRET_MARK, live_value, oauth_for, sign_in

from smartswap import paths, signin, store
from smartswap.claude_login import LIVE_SERVICE, LoginError
from smartswap.store import AccountStore


def fake_claude(kc, oauth_account=ACCOUNT_B, oauth=None, code=0, write=True):
    """Act like `claude auth login` with CLAUDE_CONFIG_DIR set."""
    seen = {}

    def run(command, env):
        seen["command"], seen["folder"] = command, env["CLAUDE_CONFIG_DIR"]
        folder = env["CLAUDE_CONFIG_DIR"]
        if write:
            kc.items[(signin.service_for(folder), "macuser")] = json.dumps(
                {"claudeAiOauth": oauth or oauth_for("b-new")}
            )
            with open(f"{folder}/.claude.json", "w") as handle:
                json.dump({"oauthAccount": oauth_account}, handle)
        return subprocess.CompletedProcess(command, code)

    return run, seen


def test_service_name_matches_claude_code():
    folder = "/Users/me/Library/Application Support/Smart-Swap/sign-in-1"
    expected = "Claude Code-credentials-" + hashlib.sha256(folder.encode()).hexdigest()[:8]
    assert signin.service_for(folder) == expected


def test_sign_in_adds_the_account_and_leaves_the_live_login(claude_home, kc):
    before = live_value(kc)
    run, seen = fake_claude(kc)
    result = signin.sign_in(kc, email="bob@example.com", sso=True, run=run)
    assert result.created and result.account.email == "bob@example.com"
    assert seen["command"] == ["claude", "auth", "login", "--email", "bob@example.com", "--sso"]
    assert store.load_login(kc, "uuid-bbbb")["accessToken"] == f"{SECRET_MARK}-access-b-new"
    assert live_value(kc) == before
    assert json.loads(paths.claude_json().read_text())["oauthAccount"]["accountUuid"] == "uuid-aaaa"
    # the temporary Keychain item and folder are gone
    assert all(not svc.startswith(f"{LIVE_SERVICE}-") for svc, _ in kc.items)
    assert not [p for p in paths.data_dir().iterdir() if p.name.startswith("sign-in-")]


def test_signing_in_again_updates_an_existing_account(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b-old"))
    from smartswap import switch

    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    run, _ = fake_claude(kc)
    result = signin.sign_in(kc, run=run)
    assert not result.created and result.account.number == 1
    assert store.load_login(kc, "uuid-bbbb")["accessToken"].endswith("b-new")


@pytest.mark.parametrize("code, write, message", [(1, False, "stopped or failed"), (0, False, "did not finish")])
def test_a_stopped_sign_in_adds_nothing_and_cleans_up(claude_home, kc, code, write, message):
    run, _ = fake_claude(kc, code=code, write=write)
    with pytest.raises(LoginError, match=message):
        signin.sign_in(kc, run=run)
    assert AccountStore.load().accounts == []
    assert not [p for p in paths.data_dir().iterdir() if p.name.startswith("sign-in-")]


def test_missing_account_details(claude_home, kc):
    run, _ = fake_claude(kc, oauth_account={})
    with pytest.raises(LoginError, match="which account"):
        signin.sign_in(kc, run=run)
    assert all(not svc.startswith(f"{LIVE_SERVICE}-") for svc, _ in kc.items)


def test_quiet_runner_opens_the_link_when_the_browser_did_not_open(tmp_path):
    import sys

    script = tmp_path / "fake_claude.py"
    script.write_text(
        "import sys, time\n"
        "print('Opening browser to sign in…')\n"
        "print(\"Browser didn't open? Use the URL below to sign in\")\n"
        "print('https://claude.example/oauth?x=1')\n"
        "sys.stdout.flush(); time.sleep(0.3)\n"
    )
    opened = []
    result = signin.quiet_runner([sys.executable, str(script)], env={}, timeout=10, opener=opened.append)
    assert result.returncode == 0 and opened == ["https://claude.example/oauth?x=1"]


def test_quiet_runner_stops_after_the_timeout(tmp_path):
    import sys
    import time

    started = time.monotonic()
    result = signin.quiet_runner([sys.executable, "-c", "import time; time.sleep(30)"], env={}, timeout=1, opener=print)
    assert result.returncode != 0 and time.monotonic() - started < 10
