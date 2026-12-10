from datetime import datetime, timedelta, timezone

from smartswap import choose
from smartswap.store import Account
from smartswap.usage import Usage, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(hours=2)
EARLIER = NOW - timedelta(minutes=1)

A = Account(1, "uuid-a")
B = Account(2, "uuid-b")
C = Account(3, "uuid-c")


def auto_target(*args, **kwargs):
    decision = choose.auto_switch_decision(*args, **kwargs)
    return decision and decision.target


def u(*percents, resets=LATER):
    return Usage([Window(f"w{i}", p, resets) for i, p in enumerate(percents)])


def test_best_picks_lowest_highest_figure():
    assert choose.best_account([(A, u(10, 80)), (B, u(50, 50)), (C, u(60))], NOW) is B


def test_best_skips_unknown_and_breaks_ties_by_number():
    assert choose.best_account([(C, u(20)), (B, None), (A, u(20))], NOW) is A
    assert choose.best_account([(A, None)], NOW) is None


def test_best_ignores_reset_windows():
    assert choose.best_account([(A, u(99, resets=EARLIER)), (B, u(10))], NOW) is A


def test_next_wraps_and_skips_active():
    accounts = [C, A, B]
    assert choose.next_account(accounts, "uuid-a") is B
    assert choose.next_account(accounts, "uuid-c") is A
    assert choose.next_account(accounts, "unsaved") is A
    assert choose.next_account([A], "uuid-a") is None


def test_needs_switch_at_limit():
    assert choose.needs_switch(u(90), 90, NOW)
    assert not choose.needs_switch(u(89.9), 90, NOW)
    assert not choose.needs_switch(u(95, resets=EARLIER), 90, NOW)
    assert not choose.needs_switch(None, 90, NOW)


def test_auto_target_moves_to_best_under_limit():
    candidates = [(A, u(92)), (B, u(70)), (C, u(30))]
    assert auto_target(candidates, "uuid-a", 90, NOW) is C


def test_auto_target_stays_when_under_limit_or_nowhere_to_go():
    assert auto_target([(A, u(50)), (B, u(0))], "uuid-a", 90, NOW) is None
    assert auto_target([(A, u(95)), (B, u(91)), (C, None)], "uuid-a", 90, NOW) is None
    assert auto_target([(A, None), (B, u(0))], "uuid-a", 90, NOW) is None


def test_auto_target_counts_per_model_window():
    candidates = [(A, u(10, 20, 93)), (B, u(40))]
    assert auto_target(candidates, "uuid-a", 90, NOW) is B


D_OFF = Account(4, "uuid-d", disabled=True)


def test_disabled_accounts_are_skipped_everywhere():
    assert choose.best_account([(D_OFF, u(1)), (A, u(50))], NOW) is A
    assert choose.next_account([A, D_OFF], "uuid-a") is None
    assert choose.next_account([C, D_OFF, A], "uuid-c") is A
    assert auto_target([(A, u(95)), (D_OFF, u(1))], "uuid-a", 90, NOW) is None


def test_next_available_skips_full_unknown_and_disabled():
    candidates = [(A, u(10)), (B, u(95)), (C, None), (D_OFF, u(1))]
    assert choose.next_available(candidates, "uuid-a", 90, NOW) is None
    candidates.append((Account(5, "uuid-e"), u(40)))
    assert choose.next_available(candidates, "uuid-a", 90, NOW).uuid == "uuid-e"
    assert choose.next_available([(A, u(10)), (B, u(20)), (C, u(30))], "uuid-b", 90, NOW) is C
    assert choose.next_available([(A, u(10)), (B, u(20)), (C, u(95))], "uuid-b", 90, NOW) is A


def test_priority_wins_before_room_left():
    high = Account(5, "uuid-high", priority=2)
    assert choose.best_account([(A, u(5)), (high, u(60))], NOW) is high
    assert choose.best_account([(A, u(5)), (Account(6, "low", priority=-1), u(1))], NOW) is A


def test_own_limit_replaces_the_global_one():
    strict = Account(1, "uuid-a", limit=50)
    relaxed = Account(2, "uuid-b", limit=99)
    assert auto_target([(strict, u(55)), (B, u(10))], "uuid-a", 90, NOW) is B
    assert auto_target([(A, u(55)), (B, u(10))], "uuid-a", 90, NOW) is None
    assert auto_target([(A, u(95)), (relaxed, u(95))], "uuid-a", 90, NOW) is relaxed
    assert choose.next_available([(A, u(10)), (Account(2, "uuid-b", limit=20), u(30))], "uuid-a", 90, NOW) is None


def test_auto_decision_says_why():
    usage = Usage([Window("5-hour", 91.4, LATER), Window("Weekly", 40, LATER)])
    decision = choose.auto_switch_decision([(A, usage), (B, u(10))], "uuid-a", 90, NOW)
    assert decision.target is B and decision.reason == "5-hour reached 91%"


def test_auto_switches_ahead_when_the_pace_says_so():
    from smartswap.forecast import Forecast

    usage = Usage([Window("5-hour", 84, LATER)])
    soon = Forecast("5-hour", 84, 1.0, LATER)  # 1% a minute: 90% in 6 minutes
    decision = choose.auto_switch_decision([(A, usage), (B, u(10))], "uuid-a", 90, NOW, {"uuid-a": soon})
    assert decision.target is B and decision.reason == "5-hour would reach 90% in ~6 min"
    later = Forecast("5-hour", 84, 0.2, LATER)  # 30 minutes away: stay
    assert choose.auto_switch_decision([(A, usage), (B, u(10))], "uuid-a", 90, NOW, {"uuid-a": later}) is None
    resets_first = Forecast("5-hour", 84, 1.0, NOW + timedelta(minutes=3))
    assert choose.auto_switch_decision([(A, usage), (B, u(10))], "uuid-a", 90, NOW, {"uuid-a": resets_first}) is None


def five(percent, minutes, weekly=10):
    return Usage([Window("5-hour", percent, NOW + timedelta(minutes=minutes)), Window("Weekly", weekly, LATER)])


def test_use_it_or_lose_it():
    # B has less room, but its 5-hour room is gone in 20 minutes if unused.
    choice = choose.best_choice([(A, five(5, 200)), (B, five(60, 20))], NOW)
    assert choice.target is B and choice.reason == "use its room before it resets in ~20 min"
    # Not when too little is left, the reset is far off, or the weekly figure is high.
    assert choose.best_account([(A, five(5, 200)), (B, five(85, 20))], NOW) is A
    assert choose.best_account([(A, five(5, 200)), (B, five(60, 60))], NOW) is A
    assert choose.best_account([(A, five(5, 200)), (B, five(10, 20, weekly=90))], NOW) is A
    assert choose.best_choice([(A, five(5, 200))], NOW).reason == "most room left"
    # Priority still comes first.
    assert choose.best_account([(Account(1, "uuid-a", priority=1), five(5, 200)), (B, five(60, 20))], NOW).uuid == "uuid-a"
