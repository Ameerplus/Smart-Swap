import json

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, MCP_OAUTH, SECRET_MARK, live_value, oauth_for, sign_in
from test_usage import SAMPLE

from smartswap import cli, overview, paths, usage
from smartswap.settings import Settings
from smartswap.store import AccountStore


@pytest.fixture(autouse=True)
def fake_endpoint(monkeypatch):
    """Answer every usage request; account B is fuller than account A."""

    def answer(url, headers):
        data = json.loads(json.dumps(SAMPLE))
        if "-b" in headers["Authorization"]:
            data["five_hour"]["utilization"] = 80.0
        return 200, data

    monkeypatch.setattr(usage, "http_get_json", answer)


def run(capsys, *argv):
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    assert SECRET_MARK not in out and SECRET_MARK not in err
    return code, out, err


@pytest.fixture
def two_saved(kc, capsys):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    run(capsys, "save", "home")
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    run(capsys, "save", "work")
    return kc


def test_status_signed_out(capsys):
    code, out, _ = run(capsys)
    assert code == 1 and "not signed in" in out


def test_status_unsaved_and_saved(kc, claude_home, capsys):
    code, out, _ = run(capsys)
    assert code == 0 and "not saved yet" in out and "5-hour" in out and "Fable" in out
    run(capsys, "save", "work")
    code, out, _ = run(capsys)
    assert out.splitlines()[0] == "1  work  alice@example.com  (Alice's Org)  Active"


def test_save_messages(kc, claude_home, capsys):
    assert run(capsys, "save")[1] == "Saved account 1 (alice@example.com).\n"
    assert run(capsys, "save", "work")[1] == "Updated account 1 (work, alice@example.com).\n"


def test_accounts_lists_all(two_saved, capsys):
    code, out, _ = run(capsys, "accounts")
    assert code == 0
    assert "1  home  bob@example.com  (Bob's Org)" in out
    assert "2  work  alice@example.com  (Alice's Org)  Active" in out
    assert out.count("Weekly") == 2


def test_accounts_empty(capsys):
    assert "No saved accounts yet" in run(capsys, "accounts")[1]


def test_use_by_name_and_number(two_saved, capsys):
    code, out, _ = run(capsys, "use", "home")
    assert code == 0 and out == "Switched to account 1 (home, bob@example.com).\n"
    assert overview.active_uuid() == "uuid-bbbb"
    assert live_value(two_saved)["mcpOAuth"] == MCP_OAUTH
    assert run(capsys, "use", "1")[1] == "Already using account 1 (home, bob@example.com).\n"


def test_use_unknown(two_saved, capsys):
    code, out, err = run(capsys, "use", "nobody")
    assert code == 1 and "No saved account 'nobody'" in err


def test_next_and_best(two_saved, capsys):
    assert run(capsys, "next")[1].startswith("Switched to account 1")
    code, out, _ = run(capsys, "best")
    assert out == "Switched to account 2 (work, alice@example.com).\n"
    assert "Already on the account with the most room left" in run(capsys, "best")[1]


def test_next_with_one_account(kc, claude_home, capsys):
    run(capsys, "save")
    code, out, _ = run(capsys, "next")
    assert code == 1 and "no other saved account" in out


def test_name(two_saved, capsys):
    assert run(capsys, "name", "1", "house")[1] == "Account 1 is now called 'house'.\n"
    code, _, err = run(capsys, "name", "1", "work")
    assert code == 1 and "already called" in err


def test_forget_asks_first(two_saved, capsys, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    code, out, _ = run(capsys, "forget", "home")
    assert code == 1 and "Nothing removed" in out
    assert len(AccountStore.load().accounts) == 2

    asked = []
    monkeypatch.setattr("builtins.input", lambda prompt: asked.append(prompt) or "y")
    code, out, _ = run(capsys, "forget", "home")
    assert code == 0 and "Removed account 1" in out and "not changed" in asked[0]
    assert len(AccountStore.load().accounts) == 1


def test_forget_yes_skips_question(two_saved, capsys, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: pytest.fail("should not ask"))
    assert run(capsys, "forget", "1", "--yes")[0] == 0
    assert [a.uuid for a in AccountStore.load().accounts] == ["uuid-aaaa"]


def test_auto_and_limit(capsys):
    assert run(capsys, "auto")[1] == "Auto-switch is off. Limit: 90%.\n"
    assert run(capsys, "auto", "on")[1] == "Auto-switch is on. Limit: 90%.\n"
    assert run(capsys, "limit", "75%")[1] == "Auto-switch limit set to 75%.\n"
    assert run(capsys, "auto", "status")[1] == "Auto-switch is on. Limit: 75%.\n"
    assert Settings.load() == Settings(True, 75)
    code, _, err = run(capsys, "limit", "150")
    assert code == 1 and "1 to 100" in err


def test_menubar_login_item_not_built_yet(capsys):
    code, out, _ = run(capsys, "menubar", "status")
    assert code == 1 and "smartswap menubar run" in out


def test_other_commands_do_not_load_appkit(capsys):
    import sys

    run(capsys, "auto")
    assert "smartswap.menubar" not in sys.modules and "AppKit" not in sys.modules


def test_no_token_anywhere_in_files_or_output(two_saved, capsys):
    for argv in (["accounts"], ["use", "1"], ["next"], ["best"], []):
        run(capsys, *argv)
    for path in paths.data_dir().iterdir():
        if path.is_file():
            assert SECRET_MARK not in path.read_text()


def test_best_says_when_other_usage_is_unknown(two_saved, capsys, monkeypatch):
    def answer(url, headers):
        if "-b" in headers["Authorization"]:
            return 401, None
        return 200, json.loads(json.dumps(SAMPLE))

    monkeypatch.setattr(usage, "http_get_json", answer)
    code, out, _ = run(capsys, "best")
    assert code == 0 and "Already on the account with the most room left" in out
    assert "could not be read for 1 other account" in out
