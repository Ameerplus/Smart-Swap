from datetime import datetime, timedelta, timezone

from smartswap import display
from smartswap.overview import AccountUsage
from smartswap.store import Account
from smartswap.usage import Usage, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def test_duration():
    assert display.duration(30) == "under 1m"
    assert display.duration(12 * 60) == "12m"
    assert display.duration(2 * 3600 + 43 * 60 + 10) == "2h 43m"
    assert display.duration(3 * 86400 + 4 * 3600) == "3d 4h"


def test_window_line():
    w = Window("5-hour", 18.4, NOW + timedelta(hours=2, minutes=43))
    assert display.window_line(w, NOW) == "  5-hour    18%  resets in 2h 43m"
    assert display.window_line(Window("Fable", 25, NOW - timedelta(minutes=1)), NOW).endswith("has reset")
    assert display.window_line(Window("Weekly", 5, None), NOW) == "  Weekly     5%"


def test_heading_and_block():
    account = Account(2, "u", "me@example.com", "Acme", "work")
    assert display.account_heading(account, True) == "2  work  me@example.com  (Acme)  Active"
    assert display.account_heading(Account(3, "u"), False) == "3"
    block = display.account_block(AccountUsage(account, False, None, "Login expired."), NOW)
    assert block == ["2  work  me@example.com  (Acme)", "  Usage unknown: Login expired."]
    assert display.usage_lines(Usage([]), None, NOW) == ["  No usage reported yet."]
