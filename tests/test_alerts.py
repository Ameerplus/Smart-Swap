from datetime import datetime, timedelta, timezone

from smartswap import alerts
from smartswap.overview import AccountUsage
from smartswap.settings import Settings
from smartswap.store import Account
from smartswap.usage import Usage, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
SOON = NOW + timedelta(hours=2)
LATER = NOW + timedelta(days=5)

A = Account(1, "uuid-a", "a@work.example", "Acme")
B = Account(2, "uuid-b", "b@home.example", name="home")


def item(account, five, week=10, active=False, error=None, resets=SOON):
    usage = None if five is None else Usage([Window("5-hour", five, resets), Window("Weekly", week, LATER)])
    return AccountUsage(account, active, usage, error)


LEVELS_ONLY = Settings(alert_events=["level"])


def run(items, settings=None, state=None, now=NOW):
    state = {} if state is None else state
    return [a.message for a in alerts.evaluate(items, settings or LEVELS_ONLY, state, now)], state


def test_levels_are_said_once_per_window():
    said, state = run([item(A, 72, active=True)])
    assert said == ["a@work.example: 5h usage reached 70%."]
    assert run([item(A, 75, active=True)], state=state)[0] == []
    assert run([item(A, 91, active=True)], state=state)[0] == ["a@work.example: 5h usage reached 90%."]
    assert run([item(A, 93, active=True)], state=state)[0] == []


def test_a_jump_past_two_levels_says_the_higher_once():
    said, state = run([item(A, 95, active=True)])
    assert said == ["a@work.example: 5h usage reached 90%."]
    assert run([item(A, 96, active=True)], state=state)[0] == []


def test_a_new_window_starts_over():
    _, state = run([item(A, 95, active=True)])
    nxt = SOON + timedelta(hours=5)
    said, _ = run([item(A, 72, active=True, resets=nxt)], state=state, now=SOON + timedelta(minutes=1))
    assert said == ["a@work.example: 5h usage reached 70%."]


def test_scope_active_or_all():
    assert run([item(B, 80)])[0] == []
    assert run([item(B, 80)], Settings(alert_scope="all", alert_events=["level"]))[0] == ["home: 5h usage reached 70%."]


def test_available_again_and_all_full():
    full = [item(A, 95, active=True), item(B, 92)]
    said, state = run(full, Settings(alert_events=["available", "all_full"]))
    assert said == ["Every account is at its limit."]
    assert run(full, Settings(alert_events=["available", "all_full"]), state)[0] == []
    eased = [item(A, 95, active=True), item(B, 5, resets=SOON + timedelta(hours=5))]
    assert run(eased, Settings(alert_events=["available", "all_full"]), state)[0] == ["home is available again."]


def test_login_ended_once():
    gone = [item(B, None, error="This login has ended. Sign in to this account with Claude Code again, then save it.")]
    said, state = run(gone, Settings(alert_events=["login"]))
    assert said == ["home: the login has ended. Sign in again."]
    assert run(gone, Settings(alert_events=["login"]), state)[0] == []


def test_events_can_be_turned_off():
    assert run([item(A, 95, active=True)], Settings(alert_events=["switched"]))[0] == []


def test_quiet_hours():
    s = Settings(alerts_on=True, quiet_hours="22:00-08:00")
    assert alerts.in_quiet_hours(s, datetime(2026, 1, 1, 23, 30))
    assert alerts.in_quiet_hours(s, datetime(2026, 1, 1, 7, 59))
    assert not alerts.in_quiet_hours(s, datetime(2026, 1, 1, 8, 0))
    assert not alerts.should_sound(Settings(alerts_on=False), datetime(2026, 1, 1, 12, 0))
    assert alerts.should_sound(Settings(alerts_on=True), datetime(2026, 1, 1, 12, 0))
    assert alerts.in_quiet_hours(Settings(quiet_hours="09:00-17:00"), datetime(2026, 1, 1, 12, 0))
