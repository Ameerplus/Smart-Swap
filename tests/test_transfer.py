import json

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, live_value, oauth_for, sign_in

from smartswap import paths, store, switch, transfer
from smartswap.store import AccountStore, StoreError


@pytest.fixture
def two(kc):
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc, "home")
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc, "work")
    switch.change_account("home", lambda a: setattr(a, "limit", 70))
    return kc


def test_export_then_import_on_a_fresh_mac(two, tmp_path):
    out = tmp_path / "accounts.json"
    assert transfer.export(two, out) == 2
    assert out.stat().st_mode & 0o777 == 0o600
    assert json.loads(out.read_text())["format"] == "smartswap-export"

    # a fresh Mac: no accounts, no saved logins
    paths.accounts_file().unlink()
    two.items = {k: v for k, v in two.items.items() if k[0] != store.SAVED_SERVICE}
    live_before = live_value(two)
    assert transfer.import_file(two, out) == (2, 0)
    home = AccountStore.load().find("home")
    assert home.limit == 70 and store.load_login(two, home.uuid)["accessToken"].endswith("access-b")
    assert live_value(two) == live_before


def test_import_skips_saved_accounts_unless_forced(two, tmp_path):
    out = tmp_path / "accounts.json"
    transfer.export(two, out, "home")
    assert transfer.import_file(two, out) == (0, 1)
    assert transfer.import_file(two, out, force=True) == (1, 0)


def test_import_rejects_other_files(two, tmp_path):
    bad = tmp_path / "x.json"
    bad.write_text('{"hello": 1}')
    with pytest.raises(StoreError, match="not a Smart-Swap export"):
        transfer.import_file(two, bad)
    bad.write_text("not json")
    with pytest.raises(StoreError):
        transfer.import_file(two, bad)


@pytest.mark.parametrize("bad_id", ["/tmp/abc", "../../..", "a b", 'a"b', "", 7])
def test_import_skips_an_account_id_that_is_not_safe_as_a_folder_name(kc, tmp_path, bad_id):
    file = tmp_path / "accounts.json"
    entry = {"oauth_account": {"accountUuid": bad_id, "emailAddress": "x@example.com"}, "login": oauth_for("x")}
    file.write_text(json.dumps({"format": transfer.FORMAT, "version": 1, "accounts": [entry]}))
    assert transfer.import_file(kc, file) == (0, 0)
    assert AccountStore.load().accounts == [] and kc.items == {}
