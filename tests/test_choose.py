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
    assert choose.auto_switch_target(candidates, "uuid-a", 90, NOW) is C


def test_auto_target_stays_when_under_limit_or_nowhere_to_go():
    assert choose.auto_switch_target([(A, u(50)), (B, u(0))], "uuid-a", 90, NOW) is None
    assert choose.auto_switch_target([(A, u(95)), (B, u(91)), (C, None)], "uuid-a", 90, NOW) is None
    assert choose.auto_switch_target([(A, None), (B, u(0))], "uuid-a", 90, NOW) is None


def test_auto_target_counts_per_model_window():
    candidates = [(A, u(10, 20, 93)), (B, u(40))]
    assert choose.auto_switch_target(candidates, "uuid-a", 90, NOW) is B
