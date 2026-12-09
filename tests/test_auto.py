from datetime import datetime, timezone

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, live_value, oauth_for, sign_in

from smartswap import usage_cache, auto, overview, switch
from smartswap.settings import Settings
from smartswap.usage import Usage, UsageError, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def fetch_with(percents):
    def fetch(oauth):
        tag = oauth["accessToken"].rsplit("-", 1)[-1]
        return Usage([Window("5-hour", percents[tag], None)])

    return fetch


@pytest.fixture
def saved(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc)
    return kc


def test_off_does_nothing(saved):
    result = auto.check_once(saved, NOW, fetch_with({"a": 99, "b": 0}))
    assert result.switched_to is None and "off" in result.message


def test_switches_when_over_limit(saved):
    Settings(auto_switch=True, limit=90).save()
    result = auto.check_once(saved, NOW, fetch_with({"a": 91, "b": 10}))
    assert result.switched_to.uuid == "uuid-bbbb"
    assert overview.active_uuid() == "uuid-bbbb"
    assert live_value(saved)["claudeAiOauth"] == oauth_for("b")


def test_stays_when_under_limit_or_all_full(saved):
    Settings(auto_switch=True, limit=90).save()
    assert auto.check_once(saved, NOW, fetch_with({"a": 50, "b": 0})).switched_to is None
    usage_cache.cache_file().unlink()  # a later read, after the paced interval
    result = auto.check_once(saved, NOW, fetch_with({"a": 95, "b": 92}))
    assert result.switched_to is None and "Every other account" in result.message
    assert overview.active_uuid() == "uuid-aaaa"


def test_unknown_usage_is_not_called_full(saved):
    Settings(auto_switch=True, limit=90).save()

    def fetch(oauth):
        if oauth["accessToken"].endswith("-b"):
            raise UsageError("Login expired.")
        return Usage([Window("5-hour", 95, None)])

    result = auto.check_once(saved, NOW, fetch)
    assert result.switched_to is None
    assert "could not be read for 1 other account" in result.message
    assert "Every other account" not in result.message
