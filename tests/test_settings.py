import json

import pytest

from smartswap import paths
from smartswap.settings import DEFAULT_LIMIT, Settings, SettingsError, parse_limit


def test_defaults():
    s = Settings.load()
    assert s.auto_switch is False and s.limit == DEFAULT_LIMIT == 90
    assert (s.show_name, s.title_mode, s.show_models, s.refresh_seconds) == (False, "both", True, 60)
    assert s.menu_style == "cards"


def test_an_older_file_still_loads():
    paths.ensure_data_dir()
    paths.settings_file().write_text(json.dumps({"auto_switch": True, "limit": 95}))
    assert Settings.load() == Settings(auto_switch=True, limit=95)


def test_save_and_load():
    Settings(auto_switch=True, limit=80, show_name=True, title_mode="weekly", show_models=False, refresh_seconds=300,
             menu_style="rings").save()
    assert Settings.load() == Settings(True, 80, True, "weekly", False, 300, "rings")
    assert paths.settings_file().stat().st_mode & 0o777 == 0o600


def test_bad_values_in_file_fall_back_to_defaults():
    paths.ensure_data_dir()
    paths.settings_file().write_text(
        json.dumps({"auto_switch": "yes", "limit": 500, "title_mode": "loud", "refresh_seconds": 7, "show_models": 1})
    )
    assert Settings.load() == Settings()


@pytest.mark.parametrize("text, value", [("85", 85), ("85%", 85), (" 100 ", 100), ("1", 1)])
def test_parse_limit(text, value):
    assert parse_limit(text) == value


@pytest.mark.parametrize("text", ["0", "101", "abc", "", "-5", "8.5"])
def test_parse_limit_rejects(text):
    with pytest.raises(SettingsError):
        parse_limit(text)


def test_alert_settings_and_quiet_hours():
    from smartswap.settings import parse_quiet

    s = Settings.load()
    assert (s.alerts_on, s.alert_levels, s.alert_sound, s.alert_scope, s.quiet_hours) == (False, [70, 90], "Glass", "active", "")
    paths.ensure_data_dir()
    paths.settings_file().write_text(json.dumps({"alert_levels": [90, 70, 500, "x"], "alert_events": ["level", "nope"],
                                                 "quiet_hours": "25:00-01:00", "alert_volume": 101}))
    s = Settings.load()
    assert s.alert_levels == [70, 90] and s.alert_events == ["level"] and s.quiet_hours == "" and s.alert_volume == 75
    assert parse_quiet("22:00-08:00") == (1320, 480) and parse_quiet("bad") is None
