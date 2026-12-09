import time
from datetime import datetime, timedelta, timezone

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, SECRET_MARK, oauth_for, sign_in

from smartswap import history, renew, store, switch
from smartswap.renew import RenewError

UUID_B = "uuid-bbbb"


def soon_ms(minutes):
    return int(time.time() * 1000 + minutes * 60_000)


@pytest.fixture
def b_saved_inactive(kc):
    """B saved with a login that expires in 1 minute; A is active."""
    b = oauth_for("b", expires_at=soon_ms(1))
    b["refreshTokenExpiresAt"] = soon_ms(14 * 24 * 60)
    sign_in(kc, ACCOUNT_B, b)
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc)
    return kc


def answer(**extra):
    calls = []

    def post(oauth):
        calls.append(oauth["refreshToken"])
        return {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 28800,
                "refresh_token_expires_in": 1_000_000, "scope": "user:inference user:profile", **extra}

    return post, calls


def test_renewed_oauth_keeps_other_fields():
    old = oauth_for("x")
    new = renew.renewed_oauth(old, {"access_token": "a2", "expires_in": 3600}, 1000.0)
    assert new["accessToken"] == "a2" and new["refreshToken"] == old["refreshToken"]
    assert new["expiresAt"] == 1000 + 3_600_000 and new["subscriptionType"] == old["subscriptionType"]


def test_no_request_when_not_needed(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    post, calls = answer()
    assert renew.renew_if_needed(kc, UUID_B, post)["accessToken"].endswith("access-b")
    assert calls == []


def test_renews_and_saves_the_new_login_once(b_saved_inactive):
    post, calls = answer()
    new = renew.renew_if_needed(b_saved_inactive, UUID_B, post)
    assert calls == [f"{SECRET_MARK}-refresh-b"]
    assert store.load_login(b_saved_inactive, UUID_B) == new
    assert new["refreshToken"] == "new-refresh" and new["scopes"] == ["user:inference", "user:profile"]
    renew.renew_if_needed(b_saved_inactive, UUID_B, post)
    assert len(calls) == 1


def test_never_renews_the_active_account(kc):
    sign_in(kc, ACCOUNT_A, oauth_for("a", expires_at=soon_ms(1)))
    switch.save_current(kc)
    post, calls = answer()
    renew.renew_if_needed(kc, "uuid-aaaa", post)
    assert calls == []


def test_waits_after_switching_away(b_saved_inactive):
    history.record(2, 1)  # B (number 1) was not the one switched away from
    history.record(1, 2)  # B was just switched away from
    post, calls = answer()
    with pytest.raises(RenewError, match="few minutes"):
        renew.renew_if_needed(b_saved_inactive, UUID_B, post)
    assert calls == []


def test_an_old_switch_does_not_block(b_saved_inactive):
    history.record(1, 2, datetime.now(timezone.utc) - timedelta(minutes=30))
    post, calls = answer()
    renew.renew_if_needed(b_saved_inactive, UUID_B, post)
    assert len(calls) == 1


def test_a_refusal_is_remembered(b_saved_inactive):
    calls = []

    def refuse(oauth):
        calls.append(1)
        raise RenewError("refused:401")

    for _ in range(3):
        with pytest.raises(RenewError, match="Sign in to this account"):
            renew.renew_if_needed(b_saved_inactive, UUID_B, refuse)
    assert len(calls) == 1


@pytest.mark.parametrize("failure", ["refused:429", "refused:503", "Could not reach Anthropic."])
def test_a_passing_failure_waits_then_tries_again(b_saved_inactive, monkeypatch, failure):
    calls = []

    def flaky(oauth):
        calls.append(1)
        raise RenewError(failure)

    monkeypatch.setattr(renew, "_retry_after", {})
    for _ in range(2):
        with pytest.raises(RenewError, match="try again"):
            renew.renew_if_needed(b_saved_inactive, UUID_B, flaky)
    assert len(calls) == 1
    clock = time.time() + renew.RETRY_AFTER_SECONDS + 1
    monkeypatch.setattr(renew.time, "time", lambda: clock)
    with pytest.raises(RenewError, match="try again"):
        renew.renew_if_needed(b_saved_inactive, UUID_B, flaky)
    assert len(calls) == 2


def test_no_request_when_the_login_has_ended(kc):
    gone = oauth_for("b", expires_at=soon_ms(1))
    gone["refreshTokenExpiresAt"] = soon_ms(-1)
    sign_in(kc, ACCOUNT_B, gone)
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    post, calls = answer()
    with pytest.raises(RenewError, match="ended"):
        renew.renew_if_needed(kc, UUID_B, post)
    assert calls == []


def test_the_real_request_is_blocked_in_tests(b_saved_inactive):
    with pytest.raises(BaseException):
        renew.post_refresh(oauth_for("b"))
