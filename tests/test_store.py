import json

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, oauth_for

from smartswap import paths, store
from smartswap.store import SAVED_SERVICE, AccountStore, StoreError


def test_upsert_adds_then_updates():
    accounts = AccountStore()
    a, created = accounts.upsert(ACCOUNT_A, "work")
    assert created and a.number == 1 and a.name == "work"
    assert a.email == "alice@example.com" and a.org_name == "Alice's Org" and a.uuid == "uuid-aaaa"
    again, created = accounts.upsert({**ACCOUNT_A, "emailAddress": "new@example.com"})
    assert not created and again is a and a.email == "new@example.com" and a.name == "work"


def test_numbers_are_not_reused_while_saved():
    accounts = AccountStore()
    a, _ = accounts.upsert(ACCOUNT_A)
    b, _ = accounts.upsert(ACCOUNT_B)
    accounts.remove(a)
    c, _ = accounts.upsert({**ACCOUNT_A, "accountUuid": "uuid-cccc"})
    assert (b.number, c.number) == (2, 3)


def test_save_and_load_file_is_private_and_has_no_secrets(kc):
    accounts = AccountStore()
    account, _ = accounts.upsert(ACCOUNT_A, "work")
    accounts.save()
    store.save_login(kc, account.uuid, oauth_for("a"))
    text = paths.accounts_file().read_text()
    assert paths.accounts_file().stat().st_mode & 0o777 == 0o600
    assert "SECRET" not in text
    loaded = AccountStore.load()
    assert loaded.accounts[0] == account
    assert json.loads(text)["accounts"][0]["oauth_account"] == ACCOUNT_A


def test_logins_live_in_keychain_under_uuid(kc):
    store.save_login(kc, "uuid-aaaa", oauth_for("a"))
    assert (SAVED_SERVICE, "uuid-aaaa") in kc.items
    assert store.load_login(kc, "uuid-aaaa") == oauth_for("a")
    assert store.delete_login(kc, "uuid-aaaa") is True
    assert store.load_login(kc, "uuid-aaaa") is None


def test_find_by_number_or_name():
    accounts = AccountStore()
    accounts.upsert(ACCOUNT_A, "Work")
    accounts.upsert(ACCOUNT_B)
    assert accounts.find("2").uuid == "uuid-bbbb"
    assert accounts.find("work").uuid == "uuid-aaaa"
    with pytest.raises(StoreError):
        accounts.find("9")
    with pytest.raises(StoreError):
        accounts.find("home")


def test_rename_rules():
    accounts = AccountStore()
    a, _ = accounts.upsert(ACCOUNT_A, "work")
    b, _ = accounts.upsert(ACCOUNT_B)
    for bad in ("", "  ", "12", "WORK"):
        with pytest.raises(StoreError):
            accounts.rename(b, bad)
    accounts.rename(a, "Work")
    assert a.name == "Work"


def test_load_empty_and_broken_file():
    assert AccountStore.load().accounts == []
    paths.ensure_data_dir()
    paths.accounts_file().write_text(json.dumps({"accounts": [{"bad": 1}]}))
    with pytest.raises(StoreError):
        AccountStore.load()


def test_upsert_requires_uuid():
    with pytest.raises(StoreError):
        AccountStore().upsert({"emailAddress": "x@example.com"})


def test_label():
    accounts = AccountStore()
    a, _ = accounts.upsert(ACCOUNT_A, "work")
    assert a.label == "1 (work, alice@example.com)"


def test_plan_label_and_display_title():
    from smartswap.store import Account, display_title, plan_label

    assert plan_label({"subscriptionType": "team", "rateLimitTier": "default_claude_max_5x"}) == "Team"
    assert plan_label({"subscriptionType": "max", "rateLimitTier": "default_claude_max_5x"}) == "Max 5x"
    assert plan_label({"subscriptionType": "max", "rateLimitTier": "default_claude_max_20x"}) == "Max 20x"
    assert plan_label({"subscriptionType": "pro"}) == "Pro" and plan_label({}) == ""
    assert display_title(Account(1, "u", "a@b.c", "Acme")) == "Acme"
    assert display_title(Account(1, "u", "a@b.c", "a@b.c's Organization")) == "Personal"
    assert display_title(Account(1, "u", "a@b.c", "Acme", name="work")) == "work"
    assert display_title(Account(1, "u", "a@b.c")) == "Personal"
