from datetime import datetime, timedelta, timezone

from smartswap import forecast, usage_history
from smartswap.usage import Usage, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
RESET = NOW + timedelta(hours=2)


def readings(points, label="5-hour", reset=RESET):
    """points: (minutes ago, percent)."""
    return [((NOW - timedelta(minutes=m)).timestamp(), {label: (p, reset)}) for m, p in points]


def test_pace_over_the_recent_window():
    r = readings([(30, 40), (20, 45), (10, 50), (0, 55)])
    assert abs(forecast.pace(r, "5-hour", NOW) - 0.5) < 1e-9  # 15 points in 30 minutes


def test_no_pace_when_too_short_flat_or_old():
    assert forecast.pace(readings([(2, 40), (0, 45)]), "5-hour", NOW) is None  # under 5 minutes
    assert forecast.pace(readings([(30, 40), (0, 41)]), "5-hour", NOW) is None  # 2% an hour
    assert forecast.pace(readings([(120, 10), (100, 40)]), "5-hour", NOW) is None  # all older than 45 min
    assert forecast.pace([], "5-hour", NOW) is None


def test_a_reset_never_looks_like_negative_use():
    old_reset = NOW - timedelta(minutes=10)
    r = readings([(30, 90)], reset=old_reset) + readings([(9, 1), (0, 10)])
    assert abs(forecast.pace(r, "5-hour", NOW) - 1.0) < 1e-9


def test_forecast_picks_the_window_that_runs_out_first_before_its_reset():
    usage = Usage([Window("5-hour", 80, RESET), Window("Weekly", 40, NOW + timedelta(days=3))])
    r = readings([(30, 65), (0, 80)])  # 0.5%/min → 40 min to full, reset in 120 min
    f = forecast.forecast(usage, r, NOW)
    assert f.label == "5-hour" and round(f.minutes_to(100)) == 40 and f.runs_out_first(NOW)
    assert forecast.text(f) == "5-hour runs out in ~40 min at this pace"
    assert forecast.short_text(f) == "out in ~40 min" and not forecast.urgent(f)


def test_no_forecast_when_the_reset_comes_first():
    usage = Usage([Window("5-hour", 80, NOW + timedelta(minutes=20))])
    r = readings([(30, 65), (0, 80)], reset=NOW + timedelta(minutes=20))
    assert forecast.forecast(usage, r, NOW) is None


def test_short_minutes():
    assert forecast.short_minutes(0.4) == "under a minute"
    assert forecast.short_minutes(25) == "25 min"
    assert forecast.short_minutes(120) == "2h"
    assert forecast.short_minutes(135) == "2h 15m"


def test_history_keeps_recent_readings_only():
    usage = Usage([Window("5-hour", 10, RESET)])
    start = NOW.timestamp()
    usage_history.record("u", usage, start - 9 * 3600)
    usage_history.record("u", usage, start - 60)
    usage_history.record("u", usage, start)
    got = usage_history.readings("u")
    assert len(got) == 2 and got[-1][1]["5-hour"] == (10.0, RESET)
    usage_history.forget("u")
    assert usage_history.readings("u") == []


def test_no_pace_once_the_account_is_no_longer_used():
    # Climbed fast, then flat for 15 minutes (switched away): no forecast.
    r = readings([(40, 50), (30, 60), (20, 70), (15, 75), (10, 75), (5, 75), (0, 75)])
    assert forecast.pace(r, "5-hour", NOW) is None
    # Still rising recently: a pace.
    r = readings([(40, 50), (30, 60), (20, 70), (8, 75), (0, 75)])
    assert forecast.pace(r, "5-hour", NOW) is not None
