from datetime import datetime, timedelta, timezone

from smartswap import menu_model as mm
from smartswap.overview import AccountUsage
from smartswap.store import Account
from smartswap.usage import Usage, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(hours=2, minutes=43)
PAST = NOW - timedelta(minutes=1)


def usage(five, week, fable, fable_reset=LATER):
    return Usage([Window("5-hour", five, LATER), Window("Weekly", week, LATER), Window("Fable", fable, fable_reset)])


def test_level_edges():
    assert mm.level(0) == mm.OK
    assert mm.level(69.9) == mm.OK
    assert mm.level(70) == mm.LOW
    assert mm.level(89.9) == mm.LOW
    assert mm.level(90) == mm.OUT
    assert mm.level(100) == mm.OUT


def test_title_keeps_all_three_figures():
    assert mm.title_text(usage(18.4, 22, 25), NOW) == "18% · 22% · Fable 25%"


def test_title_leaves_out_a_window_that_has_reset():
    assert mm.title_text(usage(18, 22, 95, fable_reset=PAST), NOW) == "18% · 22%"


def test_title_when_unknown_or_empty():
    assert mm.title_text(None, NOW) == "–"
    assert mm.title_text(Usage([]), NOW) == ""


def test_title_settings():
    u = usage(18, 22, 25)
    assert mm.title_text(u, NOW, "session") == "18% · Fable 25%"
    assert mm.title_text(u, NOW, "weekly", show_models=False) == "22%"
    assert mm.title_text(u, NOW, "none", show_models=False) == ""
    assert mm.title_text(u, NOW, "both", name="sam") == "sam · 18% · 22% · Fable 25%"
    assert mm.title_text(None, NOW, name="sam") == "sam · –"


def test_title_name():
    assert mm.title_name(Account(1, "u", "sam@example.com")) == "sam"
    assert mm.title_name(Account(1, "u", "sam@example.com", name="work")) == "work"
    assert mm.title_name(None) == ""


def test_icon_level_uses_the_highest_live_figure():
    assert mm.icon_level(usage(18, 22, 25), NOW) == mm.OK
    assert mm.icon_level(usage(18, 76, 25), NOW) == mm.LOW
    assert mm.icon_level(usage(18, 22, 94), NOW) == mm.OUT
    assert mm.icon_level(usage(18, 22, 94, fable_reset=PAST), NOW) == mm.OK
    assert mm.icon_level(None, NOW) == mm.OK


def test_block_with_meters():
    account = Account(1, "uuid-1", "me@example.com", "Acme", "work")
    block = mm.block(AccountUsage(account, True, usage(18, 76, 94)), NOW)
    assert block.heading == "1  work · me@example.com"
    assert block.active and block.uuid == "uuid-1" and block.message is None
    assert [(m.label, m.figure, m.level) for m in block.meters] == [
        ("5-hour", "18%", mm.OK),
        ("Weekly", "76%", mm.LOW),
        ("Fable", "94%", mm.OUT),
    ]
    assert block.meters[0].reset == "resets in 2h 43m"


def test_block_shows_a_reset_window_as_empty():
    block = mm.block(AccountUsage(Account(1, "u"), False, usage(5, 5, 95, fable_reset=PAST)), NOW)
    fable = block.meters[2]
    assert (fable.figure, fable.level, fable.reset) == ("0%", mm.OK, "has reset")


def test_block_with_an_error_or_no_windows():
    block = mm.block(AccountUsage(Account(2, "u", "a@b.c"), False, None, "Login expired."), NOW)
    assert block.heading == "2  a@b.c"
    assert block.message == "Login expired." and block.meters == []
    assert mm.block(AccountUsage(Account(3, "u"), False, Usage([])), NOW).message == "No usage reported yet."


def test_active_usage():
    a = AccountUsage(Account(1, "a"), False, usage(1, 1, 1))
    b = AccountUsage(Account(2, "b"), True, usage(2, 2, 2))
    assert mm.active_usage([a, b]) is b.usage
    assert mm.active_usage([a]) is None


def test_header_text():
    assert mm.header_text(False, 20) == "Auto-switch off · usage read just now"
    assert mm.header_text(True, 60) == "Auto-switch on · usage read 1m ago"
    assert mm.header_text(False, 2 * 3600) == "Auto-switch off · usage read 2h 0m ago"
    assert mm.header_text(False, None) == "Auto-switch off · reading usage…"


def test_disabled_shows_on_the_block():
    block = mm.block(AccountUsage(Account(1, "u", "a@b.c", disabled=True), False, usage(1, 1, 1)), NOW)
    assert block.disabled is True


def test_keep_last_known_after_a_failed_read():
    a, b = Account(1, "a"), Account(2, "b")
    old = [AccountUsage(a, True, usage(10, 10, 10)), AccountUsage(b, False, usage(20, 20, 20))]
    new = [AccountUsage(a, True, None, "Anthropic answered with status 429."), AccountUsage(b, False, usage(30, 30, 30))]
    kept = mm.keep_last_known(new, old)
    assert kept[0].usage is old[0].usage and kept[0].error is None and kept[0].active
    assert kept[1].usage is new[1].usage
    assert mm.keep_last_known([AccountUsage(a, True, None, "x")], [])[0].error == "x"


def test_in_run_shows_on_the_block():
    item = AccountUsage(Account(1, "u", "a@b.c"), False, usage(1, 1, 1), None, True)
    assert mm.block(item, NOW).in_run is True


def test_waiting_figures_say_how_old_they_are_only_when_old():
    import time as _time

    fresh = AccountUsage(Account(1, "u"), True, usage(10, 10, 10), None, False, _time.time() - 120, True)
    assert mm.block(fresh, NOW).message is None
    old = AccountUsage(Account(1, "u"), True, usage(10, 10, 10), None, False, _time.time() - 400, True)
    assert mm.block(old, NOW).message == "Last read 6m ago."


def test_card_details():
    account = Account(2, "uuid-2", "you@home.example", "you@home.example's Organization", plan="Max 5x")
    block = mm.block(AccountUsage(account, False, usage(1, 1, 1)), NOW)
    assert (block.title, block.subtitle, block.initial) == ("Personal", "you@home.example · Max 5x", "P")
    assert block.colour == mm.AVATAR_COLOURS[1] and block.badge == "Switch"
    named = Account(7, "u", "a@b.c", "Acme", "work", plan="Team")
    block = mm.block(AccountUsage(named, True, usage(1, 1, 1)), NOW)
    assert (block.title, block.initial, block.badge) == ("work", "W", "Active")
    assert block.colour == mm.AVATAR_COLOURS[0]


def test_badges():
    assert mm.badge(True, True, True) == "Active"
    assert mm.badge(False, True, True) == "In a terminal"
    assert mm.badge(False, True, False) == "Disabled"
    assert mm.badge(False, False, False) == "Switch"


def test_updated_text():
    assert mm.updated_text(None) == "Reading usage…"
    assert mm.updated_text(20) == "Updated just now"
    assert mm.updated_text(185) == "Updated 3 min ago"
    assert mm.updated_text(2 * 3600) == "Updated 2h 0m ago"


def test_a_reset_time_is_said_once():
    shared = NOW + timedelta(days=6)
    u = Usage([Window("5-hour", 10, LATER), Window("Weekly", 10, shared), Window("Fable", 10, shared)])
    meters = mm.block(AccountUsage(Account(1, "u"), True, u), NOW).meters
    assert [m.reset for m in meters] == ["resets in 2h 43m", "resets in 6d 0h", ""]


def test_short_reset_for_the_column():
    shared = NOW + timedelta(days=6)
    u = Usage([Window("5-hour", 10, LATER), Window("Weekly", 10, shared), Window("Fable", 10, shared), Window("Old", 5, PAST)])
    meters = mm.block(AccountUsage(Account(1, "u"), True, u), NOW).meters
    assert [m.reset_short for m in meters] == ["2h 43m", "6d 0h", "", "reset"]


def test_figures_line_for_compact():
    block = mm.block(AccountUsage(Account(1, "u"), True, usage(32.4, 20, 7)), NOW)
    assert mm.figures_line(block) == "5h 32% · Week 20% · Fable 7%"
    failed = mm.block(AccountUsage(Account(1, "u"), False, None, "Login expired."), NOW)
    assert mm.figures_line(failed) == "Login expired."


def test_capacity_lists_accounts_at_their_limit_soonest_first():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

    def usage(five, five_min, weekly, week_min=3 * 24 * 60):
        return Usage([Window("5-hour", five, now + timedelta(minutes=five_min)),
                      Window("Weekly", weekly, now + timedelta(minutes=week_min))])

    items = [
        AccountUsage(Account(1, "a", "a@x.example", "Work"), True, usage(95, 136, 40)),
        AccountUsage(Account(2, "b", "b@x.example", "Client"), False, usage(92, 41, 74)),
        AccountUsage(Account(3, "c", "c@x.example", "Spare"), False, usage(20, 100, 10)),  # not full
        AccountUsage(Account(4, "d", "d@x.example", "Old"), False, usage(95, 30, 99, 600)),  # weekly frees it later
    ]
    cap = mm.capacity(items, 90, now)
    assert [f.name for f in cap.frees] == ["Client", "Work", "Old"]
    assert cap.text == "Client frees up in 41m · Work in 2h 16m · Old in 10h 0m"
    assert mm.capacity(items[2:3], 90, now) is None


def test_short_names_tell_apart_accounts_with_the_same_title():
    accounts = [Account(1, "a", "sam@team.example", "Team"), Account(2, "b", "kim@team.example", "Team"),
                Account(3, "c", "me@home.example", "Home")]
    assert mm.short_names(accounts) == {1: "Team (sam)", 2: "Team (kim)", 3: "Home"}


def test_button_hints_say_what_each_button_does():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    later = now + timedelta(hours=3)

    def usage(p):
        return Usage([Window("5-hour", p, later)])

    work, home = Account(1, "a", "a@x.example", "Work"), Account(2, "b", "b@x.example", "Home")
    idle, hints = mm.button_hints([AccountUsage(work, True, usage(94)), AccountUsage(home, False, usage(5))], now)
    assert idle == "Best now: Home, most room left."
    assert hints == ["Switches to Home: most room left.", "Switches to Home, the next account in order.",
                     "Reads every account's usage again now."]
    idle, _ = mm.button_hints([AccountUsage(work, True, usage(5)), AccountUsage(home, False, usage(50))], now)
    assert idle == "You are on the best account right now."
    assert mm.auto_note(False, "") == "Off: you switch accounts yourself"
    assert mm.auto_note(True, "Kept you working once this week") == "Kept you working once this week"


def test_tooltips_are_short_plain_sentences():
    tips = [*mm.TIPS.values(), mm.CARD_TIP, mm.ACTIVE_CARD_TIP, mm.TIMELINE_TIP, mm.auto_tip(90), mm.limit_tip(95)]
    for tip in tips:
        assert tip.endswith(".") and len(tip) <= 130, tip


def test_status_sentence_follows_the_highest_window():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    later = now + timedelta(hours=2, minutes=16)
    acc = Account(1, "a", "a@x.example", "Work")

    def item(*windows, **kw):
        return AccountUsage(acc, True, Usage(list(windows)), **kw)

    assert mm.status(item(Window("5-hour", 20, later)), now) == ("Plenty of room", mm.OK, "5-hour resets in 2h 16m")
    # The weekly window is the highest, so it speaks, not the 5-hour one.
    assert mm.status(item(Window("5-hour", 10, later), Window("Weekly", 93, later)), now)[:2] == ("Almost out", mm.OUT)
    assert mm.status(item(Window("5-hour", 75, None)), now) == ("Getting low", mm.LOW, "")
    assert mm.status(AccountUsage(acc, True, None, error="Login expired."), now) == ("Login expired.", "", "")
    from smartswap.forecast import Forecast
    soon = Forecast("5-hour", 76, 0.8, later)
    assert mm.status(item(Window("5-hour", 76, later), forecast=soon), now) == (
        "At this pace, out in ~30 min", mm.OUT, "Using about 48% an hour")
    b = mm.block(item(Window("5-hour", 10, later), Window("Weekly", 93, later)), now)
    assert (b.top_label, b.top_percent, b.top_level) == ("Weekly", 93, mm.OUT)


def test_row_sentences_for_other_accounts():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

    def item(percent, minutes=200, **kw):
        acc = Account(2, "b", "b@x.example", "Home", **kw)
        return AccountUsage(acc, False, Usage([Window("5-hour", percent, now + timedelta(minutes=minutes))]))

    assert mm.sentence(item(92, 41), 90, now) == ("At its limit · frees up in 41m", mm.OUT)
    assert mm.sentence(item(41, 24), 90, now) == ("Use it first · resets in 24m", mm.OK)
    assert mm.sentence(item(8), 90, now) == ("Lots of room · 92% left", mm.OK)
    assert mm.sentence(item(55), 90, now) == ("45% left · resets in 3h 20m", "")
    assert mm.sentence(item(8, disabled=True), 90, now) == ("Skipped when switching", "")
    held = item(8)
    held.in_run = True
    assert mm.sentence(held, 90, now) == ("In use in a terminal", "")


def test_trend_needs_enough_readings():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    t = now.timestamp()
    readings = [(t - 3600, {"5-hour": (10, None)}), (t - 1800, {"5-hour": (20, None)}), (t, {"5-hour": (30, None)})]
    points = mm.trend_points(readings, "5-hour", now)
    assert [p for _, p in points] == [10, 20, 30] and points[-1][0] == 1.0
    assert mm.trend_points(readings[-2:], "5-hour", now) == []
    assert mm.trend_points(readings, "Weekly", now) == []


def test_runway_adds_up_every_account():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

    def item(n, weekly, days_left):
        acc = Account(n, f"u{n}", f"{n}@x.example", f"A{n}")
        return AccountUsage(acc, n == 1, Usage([Window("Weekly", weekly, now + timedelta(days=days_left))]))

    # 50% in 5 days (10% a day) plus 20% in 3 days (~7% a day); 2 days to the first reset.
    light = mm.runway([item(1, 50, 2), item(2, 20, 4)], now)
    assert light.level == mm.OK and light.headline.startswith("You will make it to the reset")
    assert light.detail == "2 accounts, 130% room left · using ~17% a day"
    heavy = mm.runway([item(1, 95, 2), item(2, 90, 2)], now)
    assert heavy.level == mm.OUT and heavy.headline.startswith("Runs out")
    assert 0 < heavy.mark <= 1 and len(heavy.segments) == 2
    assert mm.runway([item(1, 50, 2)], now) is None  # one account: nothing to add up
    fresh = mm.runway([item(1, 1, 6.9), item(2, 1, 6.9)], now)
    assert fresh.headline == "Plenty of room this week"


def test_session_counts():
    from smartswap.sessions import Session

    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    later = now + timedelta(hours=2)
    work, home = Account(1, "a", "a@x.example", "Work"), Account(2, "b", "b@x.example", "Home")
    items = [AccountUsage(work, True, Usage([Window("5-hour", 10, later)])),
             AccountUsage(home, False, Usage([Window("5-hour", 10, later)]))]

    def s(pid, state, uuid=None, project="web"):
        return Session(pid, "ttys001", f"/p/{project}", uuid, "Terminal", 9, state, "Needs your approval" if state == "waiting" else "")

    running = [s(1, "working"), s(2, "working"), s(3, "waiting", project="api"), s(4, "idle"), s(5, "working", "b")]
    b = mm.blocks(items, now, 90, running)
    assert b[0].sessions == {"working": 2, "waiting": 1, "idle": 1}
    assert mm.session_parts(b[0].sessions) == [("working", "2 working"), ("waiting", "1 waiting"), ("idle", "1 idle")]
    assert b[1].sessions == {"working": 1, "waiting": 0, "idle": 0}
    assert mm.blocks(items, now, 90, [])[1].sessions == {}
    assert mm.waiting_alert(running[2]) == "api is waiting for you: Needs your approval."


def test_reset_times_read_as_whole_minutes():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    early = datetime(2026, 12, 11, 23, 59, 59, tzinfo=timezone.utc)
    assert mm._when(early, now, exact=True) == mm._when(datetime(2026, 12, 12, 0, 0, tzinfo=timezone.utc), now, exact=True)
