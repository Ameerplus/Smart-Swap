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
    assert "Already on the best account" in run(capsys, "best")[1]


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


@pytest.fixture
def fake_launchctl(monkeypatch, tmp_path):
    """Record launchctl calls instead of running them, and build the app in a
    temporary folder instead of /Applications."""
    import subprocess

    from smartswap import app_bundle

    calls = []
    loaded = {"yes": False}

    def fake_run(cmd, *args, **kwargs):
        assert cmd[0] == "launchctl", cmd
        calls.append(cmd[1])
        if cmd[1] == "bootstrap":
            loaded["yes"] = True
        if cmd[1] == "bootout":
            loaded["yes"] = False
        code = 0 if cmd[1] != "print" or loaded["yes"] else 113
        return subprocess.CompletedProcess(cmd, code, "", "")

    monkeypatch.setattr("smartswap.login_item.subprocess.run", fake_run)
    monkeypatch.setattr(app_bundle, "APP_PATH", tmp_path / "Smart-Swap.app")
    return calls


def test_menubar_start_status_stop(capsys, fake_launchctl, tmp_path):
    from smartswap import login_item

    code, out, _ = run(capsys, "menubar", "start")
    assert code == 0 and "starts at login" in out
    assert (tmp_path / "Smart-Swap.app" / "Contents" / "Info.plist").exists()
    assert login_item.is_on() and "bootstrap" in fake_launchctl
    code, out, _ = run(capsys, "menubar", "status")
    assert out.strip() == "Menu bar app: running, starts at login."
    code, out, _ = run(capsys, "menubar", "stop")
    assert code == 0 and not login_item.is_on() and "bootout" in fake_launchctl
    code, out, _ = run(capsys, "menubar", "status")
    assert out.strip() == "Menu bar app: not running, does not start at login."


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
    assert code == 0 and "Already on the best account" in out
    assert "could not be read for 1 other account" in out


def test_limit_global_and_per_account(two_saved, capsys):
    code, out, _ = run(capsys, "limit", "work", "70")
    assert code == 0 and "70%" in out
    assert AccountStore.load().find("work").limit == 70
    code, out, _ = run(capsys, "limit")
    assert "Global limit: 90%" in out and "work" in out and "70%" in out
    run(capsys, "limit", "work", "--unset")
    assert AccountStore.load().find("work").limit is None
    code, _, err = run(capsys, "limit", "work", "200")
    assert code == 1 and "1 to 100" in err


def test_priority(two_saved, capsys):
    code, out, _ = run(capsys, "priority", "home", "2")
    assert code == 0 and AccountStore.load().find("home").priority == 2
    code, out, _ = run(capsys, "priority")
    assert "home" in out and ": 2" in out
    code, _, err = run(capsys, "priority", "home", "high")
    assert code == 1 and "whole number" in err


def test_disable_and_enable(two_saved, capsys):
    run(capsys, "disable", "home")
    assert AccountStore.load().find("home").disabled
    code, out, _ = run(capsys, "next")
    assert code == 1
    run(capsys, "enable", "home")
    assert not AccountStore.load().find("home").disabled


def test_swap_and_move(two_saved, capsys):
    code, out, _ = run(capsys, "swap", "home", "work")
    assert code == 0 and AccountStore.load().find("home").number == 2 and AccountStore.load().find("work").number == 1
    run(capsys, "move", "home", "5")
    assert AccountStore.load().find("home").number == 5
    run(capsys, "move", "work", "5")
    store = AccountStore.load()
    assert store.find("work").number == 5 and store.find("home").number == 1
    code, _, err = run(capsys, "move", "work", "0")
    assert code == 1 and "start at 1" in err


def test_available_moves_only_under_the_limit(two_saved, capsys):
    run(capsys, "limit", "home", "50")  # home is account 1 at 80% in the fake usage
    code, out, _ = run(capsys, "available")
    assert code == 1 and "No other enabled account" in out
    run(capsys, "limit", "home", "--unset")
    code, out, _ = run(capsys, "available")
    assert code == 0 and "Switched to account 1" in out


def test_config_show_and_set(capsys):
    code, out, _ = run(capsys, "config")
    assert "auto-switch   off" in out and "refresh       60" in out and "show-ring     on" in out
    run(capsys, "config", "set", "title", "weekly")
    run(capsys, "config", "set", "auto-switch", "on")
    run(capsys, "config", "set", "show-ring", "off")
    run(capsys, "config", "set", "catch-limits", "off")
    settings = Settings.load()
    assert settings.title_mode == "weekly" and settings.auto_switch
    assert settings.show_ring is False and settings.catch_limits is False
    code, _, err = run(capsys, "config", "set", "refresh", "7")
    assert code == 1 and "30, 60, 300" in err


def test_export_message_warns_and_shows_no_secret(two_saved, capsys, tmp_path):
    code, out, _ = run(capsys, "export", str(tmp_path / "a.json"))
    assert code == 0 and "keep it private" in out


def test_json_output(two_saved, capsys):
    assert run(capsys, "--json", "accounts")[1] == run(capsys, "accounts", "--json")[1]
    code, out, _ = run(capsys, "accounts", "--json")
    data = json.loads(out)
    assert [a["name"] for a in data] == ["home", "work"] and data[1]["active"] is True
    assert data[0]["usage"][0]["label"] == "5-hour" and "login" not in out.lower()
    code, out, _ = run(capsys, "--json")
    status = json.loads(out)
    assert status["name"] == "work" and status["saved"] is True and status["active"] is True


def test_config_menu_style(capsys):
    assert run(capsys, "config", "set", "menu-style", "compact")[0] == 0
    assert Settings.load().menu_style == "compact"
    code, _, err = run(capsys, "config", "set", "menu-style", "fancy")
    assert code == 1 and "cards, compact, rings" in err


def test_alerts_command(capsys, monkeypatch):
    from smartswap import sounds

    code, out, _ = run(capsys, "alerts")
    assert code == 0 and "Sound alerts: off" in out and "levels:  70%, 90%" in out
    run(capsys, "alerts", "on")
    run(capsys, "alerts", "levels", "80", "95%")
    run(capsys, "alerts", "sound", "Smart-Swap", "Soft")
    run(capsys, "alerts", "volume", "50")
    run(capsys, "alerts", "scope", "all")
    run(capsys, "alerts", "quiet", "22:00-08:00")
    run(capsys, "alerts", "when", "level,login")
    s = Settings.load()
    assert (s.alerts_on, s.alert_levels, s.alert_sound, s.alert_volume, s.alert_scope, s.quiet_hours, s.alert_events) == (
        True, [80, 95], "Smart-Swap Soft", 50, "all", "22:00-08:00", ["level", "login"])
    for bad in (["levels", "x"], ["volume", "200"], ["scope", "some"], ["quiet", "25:00-1"], ["when", "boom"],
                ["sound", "No Such Sound"], ["dance"]):
        assert run(capsys, "alerts", *bad)[0] == 1, bad
    played = []
    monkeypatch.setattr(sounds, "play", lambda *a, **k: played.append(a) or True)
    assert run(capsys, "alerts", "test")[0] == 0 and played
