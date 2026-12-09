import json

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, MCP_OAUTH, live_value, oauth_for, sign_in

from smartswap import claude_login, lock, paths, store, switch
from smartswap.claude_login import LIVE_SERVICE, LoginError
from smartswap.store import AccountStore, StoreError


@pytest.fixture
def two_accounts(kc):
    """B saved earlier, then Claude Code signed in to A and A saved."""
    sign_in(kc, ACCOUNT_B, oauth_for("b-old"))
    switch.save_current(kc, "home")
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc, "work")
    return kc


def test_save_current(kc, claude_home):
    result = switch.save_current(kc, "work")
    assert result.created and result.account.number == 1 and result.account.name == "work"
    assert store.load_login(kc, "uuid-aaaa") == oauth_for("a")
    again = switch.save_current(kc)
    assert not again.created and again.account.name == "work"


def test_save_when_signed_out(kc):
    with pytest.raises(LoginError):
        switch.save_current(kc)


def test_switch_changes_only_the_two_allowed_values(two_accounts):
    kc = two_accounts
    claude_json_before = json.loads(paths.claude_json().read_text())
    live_before = claude_login.read_live_login(kc)
    mcp_bytes = json.dumps(live_before.data["mcpOAuth"], separators=(",", ":"), ensure_ascii=False)

    result = switch.switch_to(kc, "uuid-bbbb")

    assert not result.already_active and result.target.uuid == "uuid-bbbb"
    live_after = live_value(kc)
    assert live_after["claudeAiOauth"] == oauth_for("b-old")
    assert live_after["mcpOAuth"] == MCP_OAUTH
    assert json.dumps(live_after["mcpOAuth"], separators=(",", ":"), ensure_ascii=False) == mcp_bytes
    assert list(live_after) == list(live_before.data)
    assert [k for k in kc.items if k[0] == LIVE_SERVICE] == [(LIVE_SERVICE, "macuser")]

    claude_json_after = json.loads(paths.claude_json().read_text())
    assert claude_json_after["oauthAccount"] == ACCOUNT_B
    for key, value in claude_json_before.items():
        if key != "oauthAccount":
            assert claude_json_after[key] == value
    assert list(claude_json_after) == list(claude_json_before)


def test_outgoing_login_saved_before_switch(two_accounts):
    kc = two_accounts
    # Claude Code refreshed A's login after it was saved.
    live = live_value(kc)
    live["claudeAiOauth"] = oauth_for("a-refreshed")
    kc.items[(LIVE_SERVICE, "macuser")] = json.dumps(live)

    switch.switch_to(kc, "uuid-bbbb")
    assert store.load_login(kc, "uuid-aaaa") == oauth_for("a-refreshed")

    switch.switch_to(kc, "uuid-aaaa")
    assert live_value(kc)["claudeAiOauth"] == oauth_for("a-refreshed")
    assert live_value(kc)["mcpOAuth"] == MCP_OAUTH


def test_outgoing_save_happens_before_live_write(two_accounts, monkeypatch):
    kc = two_accounts
    order = []
    real_save, real_write = store.save_login, claude_login.write_live_oauth
    monkeypatch.setattr(store, "save_login", lambda *a: (order.append("save outgoing"), real_save(*a)))
    monkeypatch.setattr(claude_login, "write_live_oauth", lambda *a: (order.append("write live"), real_write(*a)))
    switch.switch_to(kc, "uuid-bbbb")
    assert order == ["save outgoing", "write live"]


def test_unsaved_outgoing_account_is_saved_first(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a-unsaved"))
    result = switch.switch_to(kc, "uuid-bbbb")
    assert result.outgoing.created and result.outgoing.account.uuid == "uuid-aaaa"
    assert store.load_login(kc, "uuid-aaaa") == oauth_for("a-unsaved")


def test_switch_to_active_account_only_refreshes_saved_copy(two_accounts):
    kc = two_accounts
    before = paths.claude_json().read_text()
    result = switch.switch_to(kc, "uuid-aaaa")
    assert result.already_active
    assert paths.claude_json().read_text() == before


def test_failed_claude_json_write_restores_keychain(two_accounts, monkeypatch):
    kc = two_accounts
    raw_before = kc.items[(LIVE_SERVICE, "macuser")]
    json_before = paths.claude_json().read_text()

    def broken(block):
        raise OSError("disk full")

    monkeypatch.setattr(claude_login, "write_oauth_account", broken)
    with pytest.raises(OSError):
        switch.switch_to(kc, "uuid-bbbb")
    assert kc.items[(LIVE_SERVICE, "macuser")] == raw_before
    assert paths.claude_json().read_text() == json_before


def test_failed_keychain_write_leaves_claude_json(two_accounts):
    kc = two_accounts
    json_before = paths.claude_json().read_text()
    kc.fail_writes_to.add(LIVE_SERVICE)
    with pytest.raises(Exception):
        switch.switch_to(kc, "uuid-bbbb")
    assert paths.claude_json().read_text() == json_before


def test_missing_target_login_changes_nothing(two_accounts):
    kc = two_accounts
    del kc.items[(store.SAVED_SERVICE, "uuid-bbbb")]
    raw_before = kc.items[(LIVE_SERVICE, "macuser")]
    with pytest.raises(StoreError):
        switch.switch_to(kc, "uuid-bbbb")
    assert kc.items[(LIVE_SERVICE, "macuser")] == raw_before


def test_missing_account_details_and_an_unknown_login_stop_before_any_write(two_accounts):
    kc = two_accounts
    data = json.loads(paths.claude_json().read_text())
    del data["oauthAccount"]
    paths.claude_json().write_text(json.dumps(data))
    live = live_value(kc)
    live["claudeAiOauth"] = oauth_for("refreshed-by-claude-code")
    kc.items[(LIVE_SERVICE, "macuser")] = json.dumps(live)
    raw_before = kc.items[(LIVE_SERVICE, "macuser")]
    with pytest.raises(LoginError):
        switch.switch_to(kc, "uuid-bbbb")
    assert kc.items[(LIVE_SERVICE, "macuser")] == raw_before


def test_missing_account_details_but_a_known_login_still_switches(two_accounts):
    kc = two_accounts
    data = json.loads(paths.claude_json().read_text())
    del data["oauthAccount"]
    paths.claude_json().write_text(json.dumps(data))
    result = switch.switch_to(kc, "uuid-bbbb")
    assert result.outgoing.account.uuid == "uuid-aaaa" and not result.outgoing.created
    assert json.loads(paths.claude_json().read_text())["oauthAccount"]["accountUuid"] == "uuid-bbbb"


def test_switch_takes_the_lock(two_accounts, monkeypatch):
    entered = []
    real = lock.switch_lock

    def spy(*a, **k):
        entered.append(True)
        return real(*a, **k)

    monkeypatch.setattr(switch, "switch_lock", spy)
    switch.switch_to(two_accounts, "uuid-bbbb")
    switch.rename("1", "x")
    switch.forget(two_accounts, "uuid-aaaa")
    assert len(entered) == 3


def test_forget_leaves_the_live_login_alone(two_accounts):
    kc = two_accounts
    live_before = kc.items[(LIVE_SERVICE, "macuser")]
    removed = switch.forget(kc, "uuid-aaaa")
    assert removed.uuid == "uuid-aaaa"
    assert store.load_login(kc, "uuid-aaaa") is None
    assert AccountStore.load().by_uuid("uuid-aaaa") is None
    assert kc.items[(LIVE_SERVICE, "macuser")] == live_before


def test_forget_removes_everything_kept_for_the_account(two_accounts):
    from smartswap import desktop, folders, renew, runas, usage_cache
    from smartswap.usage import Usage

    kc = two_accounts
    uuid = "uuid-bbbb"
    runas.check_out(kc, "home", 111, alive=lambda p: True)
    service = claude_login.service_for(runas.folder_for(uuid))
    item = json.loads(kc.read(service))
    item["mcpOAuth"] = MCP_OAUTH  # a connector signed in to during the run
    kc.items[(service, kc.account_of(service))] = json.dumps(item)
    runas.check_in(kc, uuid, 111, alive=lambda p: False)
    desktop.profile_for(uuid).mkdir(parents=True)
    folders.link(paths.home(), uuid)
    usage_cache.record_read(uuid, Usage([]), 1.0)
    renew._remember_refusal(uuid, oauth_for("b-old"))
    kept_before = {k: v for k, v in kc.items.items() if k[0] in (LIVE_SERVICE, store.SAVED_SERVICE) and k[1] != uuid}

    switch.forget(kc, uuid)

    assert kc.items == kept_before  # only the live login and the other account's saved login
    assert not runas.folder_for(uuid).exists() and not desktop.profile_for(uuid).exists()
    assert folders.load() == {}
    for file in (usage_cache.cache_file(), renew._failures_file()):
        assert uuid not in json.loads(file.read_text())


def test_switch_when_signed_out_creates_login(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    del kc.items[(LIVE_SERVICE, "macuser")]
    switch.switch_to(kc, "uuid-bbbb")
    live = [v for (s, _), v in kc.items.items() if s == LIVE_SERVICE]
    assert json.loads(live[0]) == {"claudeAiOauth": oauth_for("b")}


def test_set_disabled_is_saved(claude_home, kc):
    from smartswap.store import AccountStore

    switch.save_current(kc)
    uuid = AccountStore.load().accounts[0].uuid
    assert switch.set_disabled(uuid, True).disabled is True
    assert AccountStore.load().accounts[0].disabled is True
    switch.set_disabled(uuid, False)
    assert AccountStore.load().accounts[0].disabled is False


def test_a_switch_is_recorded_in_history(kc):
    from smartswap import history

    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    switch.switch_to(kc, "uuid-aaaa")
    switch.switch_to(kc, "uuid-aaaa")  # already active: not recorded
    entries = history.load()
    assert [(e.from_number, e.to_number) for e in entries] == [(2, 1)]


def test_auto_save_adds_the_active_account_once(kc, claude_home):
    added = switch.auto_save_active(kc)
    assert added.created and added.account.uuid == "uuid-aaaa"
    assert switch.auto_save_active(kc) is None


def test_auto_save_leaves_out_an_account_removed_on_purpose(kc, claude_home):
    switch.save_current(kc)
    switch.forget(kc, "uuid-aaaa")
    assert switch.auto_save_active(kc) is None and AccountStore.load().accounts == []
    switch.save_current(kc)  # saving it by hand brings it back for good
    assert "uuid-aaaa" not in AccountStore.load().removed


def test_auto_save_does_nothing_when_signed_out(kc):
    assert switch.auto_save_active(kc) is None


def test_plans_are_recorded_and_filled_in(kc, claude_home):
    result = switch.save_current(kc)
    assert result.account.plan == "Max 20x"  # oauth_for(): max, default_claude_max_20x
    accounts = AccountStore.load()
    accounts.accounts[0].plan = ""
    accounts.save()
    switch.fill_missing_plans(kc)
    assert AccountStore.load().accounts[0].plan == "Max 20x"
