"""Build the whole menu, every style and submenu, as the app does: a mistake
anywhere in it (a missing name, a bad layout value) fails here, not in the app."""

import time
from datetime import datetime, timedelta, timezone

import pytest

from smartswap.overview import AccountUsage
from smartswap.sessions import Session
from smartswap.settings import STYLE_CARDS, STYLE_COMPACT, STYLE_RINGS
from smartswap.store import Account
from smartswap.usage import Usage, Window


def walk(menu):
    count = 0
    for i in range(menu.numberOfItems()):
        item = menu.itemAtIndex_(i)
        count += 1
        if item.view() is not None:
            item.view().displayIfNeeded()
        if item.submenu() is not None:
            count += walk(item.submenu())
    return count


@pytest.mark.parametrize("style", [STYLE_CARDS, STYLE_COMPACT, STYLE_RINGS])
def test_every_style_builds(style):
    # Loaded here, not at the top: other tests check that commands never load AppKit.
    AppKit = pytest.importorskip("AppKit")
    from smartswap import menubar

    AppKit.NSApplication.sharedApplication()
    now = datetime.now(timezone.utc)
    soon, week = now + timedelta(hours=2), now + timedelta(days=3)

    def usage(five, weekly):
        return Usage([Window("5-hour", five, soon), Window("Weekly", weekly, week)])

    controller = menubar.Controller.alloc().init()
    controller.menu = AppKit.NSMenu.alloc().init()
    controller.settings.menu_style = style
    controller.items = [
        AccountUsage(Account(1, "a", "a@x.example", "Work"), True, usage(92, 40)),
        AccountUsage(Account(2, "b", "b@x.example", "Home"), False, usage(10, 20)),
        AccountUsage(Account(3, "c", "c@x.example", "Client"), False, None, error="Login expired."),
    ]
    controller.sessions = [Session(1, "ttys001", "/p/web", None, "Terminal", 9, "waiting", "Needs your approval"),
                           Session(2, "ttys002", "/p/api", "b", "Terminal", 9, "working")]
    controller.updated_at = time.time()
    controller.rebuild()
    assert walk(controller.menu) > 20
