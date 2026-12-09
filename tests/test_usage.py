import json
import urllib.error
from datetime import datetime, timezone

import pytest
from conftest import SECRET_MARK, oauth_for

from smartswap import usage
from smartswap.usage import BETA_HEADER, USAGE_URL, Usage, UsageError, Window, parse_usage

# Shape measured on 2026-12-09 (Claude Code 2.1.332); values made up. Reset times are far in
# the future so the windows always count as live, whatever day the tests run.
SAMPLE = {
    "five_hour": {"utilization": 14.0, "utilization_precise": 13.4, "resets_at": "2099-12-09T15:00:00.436780+00:00",
                  "limit_dollars": None, "used_dollars": None, "remaining_dollars": None, "locked_reason": None},
    "seven_day": {"utilization": 33.0, "utilization_precise": 32.7, "resets_at": "2099-12-10T06:00:00.436800+00:00",
                  "limit_dollars": None, "used_dollars": None, "remaining_dollars": None, "locked_reason": None},
    "seven_day_opus": None,
    "seven_day_sonnet": None,
    "extra_usage": {"is_enabled": True, "monthly_limit": 0, "used_credits": 0.0, "utilization": None},
    "limits": [
        {"kind": "k1", "group": "g1", "percent": 14, "severity": "s", "resets_at": "2099-12-09T15:00:00.436780+00:00",
         "scope": None, "is_active": False, "percent_precise": 13.4},
        {"kind": "k2", "group": "g2", "percent": 33, "severity": "s", "resets_at": "2099-12-10T06:00:00.436800+00:00",
         "scope": None, "is_active": True, "percent_precise": 32.7},
        {"kind": "k3", "group": "g2", "percent": 27, "severity": "s", "resets_at": "2099-12-10T06:00:00.436970+00:00",
         "scope": {"model": {"id": None, "display_name": "Fable"}, "surface": None},
         "is_active": False, "percent_precise": 26.9},
    ],
}

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def test_parse_measured_shape():
    result = parse_usage(SAMPLE)
    assert [(w.label, w.percent) for w in result.windows] == [("5-hour", 14.0), ("Weekly", 33.0), ("Fable", 27.0)]
    assert result.windows[0].resets_at == datetime(2099, 12, 9, 15, 0, 0, 436780, tzinfo=timezone.utc)


def test_parse_tolerates_missing_and_null_parts():
    assert parse_usage({}).windows == []
    data = {"five_hour": None, "seven_day": {"utilization": 5, "resets_at": None}, "limits": [None, {"scope": {}}]}
    assert [(w.label, w.percent, w.resets_at) for w in parse_usage(data).windows] == [("Weekly", 5.0, None)]


def test_highest_ignores_windows_that_have_reset():
    past = datetime(2026, 12, 9, 11, 0, tzinfo=timezone.utc)
    future = datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc)
    u = Usage([Window("5-hour", 95, past), Window("Weekly", 40, future), Window("Fable", 60, None)])
    assert u.highest(NOW) == 60
    assert Usage([Window("5-hour", 95, past)]).highest(NOW) == 0


def test_fetch_sends_expected_request(monkeypatch):
    seen = {}

    def fake_get(url, headers):
        seen.update(url=url, headers=headers)
        return 200, SAMPLE

    monkeypatch.setattr(usage, "http_get_json", fake_get)
    result = usage.fetch_usage(oauth_for("a"))
    assert seen["url"] == USAGE_URL == "https://api.anthropic.com/api/oauth/usage"
    assert seen["headers"]["anthropic-beta"] == BETA_HEADER
    assert seen["headers"]["Authorization"] == f"Bearer {oauth_for('a')['accessToken']}"
    assert len(result.windows) == 3


def test_expired_login_is_not_sent_or_refreshed(monkeypatch):
    monkeypatch.setattr(usage, "http_get_json", lambda *a: pytest.fail("should not send"))
    with pytest.raises(UsageError, match="expired"):
        usage.fetch_usage(oauth_for("a", expires_at=1000))


@pytest.mark.parametrize(
    "answer, message",
    [((401, None), "no longer accepted"), ((500, None), "status 500"), ((200, ["x"]), "status 200")],
)
def test_bad_answers_become_plain_errors(monkeypatch, answer, message):
    monkeypatch.setattr(usage, "http_get_json", lambda *a: answer)
    with pytest.raises(UsageError, match=message) as info:
        usage.fetch_usage(oauth_for("a"))
    assert SECRET_MARK not in str(info.value)


def test_network_failure_is_plain_error(monkeypatch):
    def offline(*a):
        raise urllib.error.URLError("no route")

    monkeypatch.setattr(usage, "http_get_json", offline)
    with pytest.raises(UsageError, match="internet"):
        usage.fetch_usage(oauth_for("a"))


def test_missing_token():
    with pytest.raises(UsageError):
        usage.fetch_usage({})


def test_http_get_json_refuses_redirects(monkeypatch):
    """The real opener is blocked by the guard; check our handler declines redirects."""
    import urllib.request

    captured = {}

    def fake_open(self, request, timeout=None):
        handler = next(h for h in self.handlers if isinstance(h, urllib.request.HTTPRedirectHandler))
        captured["redirect"] = handler.redirect_request(request, None, 302, "Found", {}, "https://elsewhere")
        raise urllib.error.HTTPError(request.full_url, 302, "Found", {}, None)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", fake_open)
    assert usage.http_get_json("https://api.anthropic.com/x", {}) == (302, None)
    assert captured["redirect"] is None


def test_token_expired():
    assert usage.token_expired({"expiresAt": 1000}, now_ms=2000)
    assert not usage.token_expired({"expiresAt": 3000}, now_ms=2000)
    assert not usage.token_expired({}, now_ms=2000)


def test_sample_round_trips_through_json():
    assert parse_usage(json.loads(json.dumps(SAMPLE))).windows == parse_usage(SAMPLE).windows
