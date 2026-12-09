from datetime import datetime, timedelta, timezone

from smartswap import menu_model, watch
from smartswap.overview import AccountUsage
from smartswap.store import Account
from smartswap.usage import Usage, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def test_bar():
    assert watch.bar(50, menu_model.OK, colour=False) == "█" * 10 + "░" * 10
    assert watch.bar(0, menu_model.OK, colour=False) == "░" * 20
    assert watch.bar(150, menu_model.OUT, colour=False) == "█" * 20
    assert watch.bar(75, menu_model.LOW).startswith("\033[38;5;208m")


def test_screen_without_colour():
    usage = Usage([Window("5-hour", 76, NOW + timedelta(hours=1))])
    items = [AccountUsage(Account(1, "u", "a@b.c"), True, usage), AccountUsage(Account(2, "v", "d@e.f"), False, None, "Login expired.")]
    lines = watch.screen(items, NOW, NOW.timestamp(), colour=False)
    text = "\n".join(lines)
    assert "1  a@b.c  Active" in text and " 76%" in text and "resets in 1h 0m" in text
    assert "Login expired." in text and "\033" not in text
