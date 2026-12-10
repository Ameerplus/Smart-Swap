import time
from datetime import datetime, timedelta, timezone

from smartswap import statusline, switch, usage_cache, usage_history
from smartswap.usage import Usage, Window

NOW = datetime.now(timezone.utc)


def usage(five):
    return Usage([Window("5-hour", five, NOW + timedelta(hours=2)), Window("Weekly", 38, NOW + timedelta(days=3)),
                  Window("Fable", 5, NOW + timedelta(days=3))])


def test_nothing_when_no_account_is_saved(claude_home):
    assert statusline.line(colour=False) == ""


def test_name_figures_and_forecast(kc, claude_home):
    switch.save_current(kc)
    switch.rename("1", "Work")
    assert statusline.line(colour=False) == "⇄ Work"  # nothing read yet
    start = time.time()
    usage_history.record("uuid-aaaa", usage(57), start - 20 * 60)
    usage_cache.record_read("uuid-aaaa", usage(72), start)
    assert statusline.line(colour=False) == "⇄ Work  5h 72% · Week 38% · out in ~37 min"
    assert "\033[38;5;208m72%\033[0m" in statusline.line(colour=True)


def test_old_figures_say_how_old(kc, claude_home):
    switch.save_current(kc)
    usage_cache.record_read("uuid-aaaa", usage(10), time.time() - 20 * 60)
    assert statusline.line(colour=False).endswith("· read 20m ago")


def test_a_run_terminal_shows_its_own_account(kc, claude_home, monkeypatch):
    from smartswap import runas
    from conftest import ACCOUNT_B, oauth_for, sign_in

    switch.save_current(kc)
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    switch.rename("1", "Work")
    switch.rename("2", "Home")
    assert statusline.line(colour=False) == "⇄ Home"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(runas.folder_for("uuid-aaaa")))
    assert statusline.line(colour=False) == "⇄ Work"
