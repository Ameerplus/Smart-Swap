from conftest import ACCOUNT_A, ACCOUNT_B, oauth_for, sign_in

from smartswap import overview, switch
from smartswap.store import AccountStore
from smartswap.usage import Usage, UsageError, Window


def fake_fetch(oauth):
    tag = oauth["accessToken"].rsplit("-", 1)[-1]
    if tag == "bad":
        raise UsageError("Login expired.")
    return Usage([Window("5-hour", {"a": 10.0, "b": 20.0, "live": 5.0}[tag], None)])


def test_collect_uses_live_login_for_active_and_saved_for_others(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("live"))  # Claude Code refreshed A since it was saved

    results = overview.collect(kc, AccountStore.load().accounts, fake_fetch)
    by_uuid = {r.account.uuid: r for r in results}
    assert by_uuid["uuid-aaaa"].active and by_uuid["uuid-aaaa"].usage.windows[0].percent == 5.0
    assert not by_uuid["uuid-bbbb"].active and by_uuid["uuid-bbbb"].usage.windows[0].percent == 20.0


def test_collect_reports_errors_per_account(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("bad"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    results = overview.collect(kc, AccountStore.load().accounts, fake_fetch)
    assert results[0].usage is None and results[0].error == "Login expired."


def test_missing_saved_login(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    kc.items.pop(("Smart-Swap", "uuid-bbbb"))
    result = overview.collect(kc, AccountStore.load().accounts, fake_fetch)[0]
    assert result.usage is None and "smartswap save" in result.error


def test_active_uuid(kc, claude_home):
    assert overview.active_uuid() == "uuid-aaaa"


def test_a_renewal_failure_becomes_that_accounts_message(kc):
    from smartswap.renew import RenewError

    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc)

    def failing(keychain, uuid):
        raise RenewError("This login has ended.")

    results = overview.collect(kc, AccountStore.load().accounts, fake_fetch, failing)
    by_uuid = {r.account.uuid: r for r in results}
    assert by_uuid["uuid-bbbb"].error == "This login has ended."
    assert by_uuid["uuid-aaaa"].usage.windows[0].percent == 10.0
