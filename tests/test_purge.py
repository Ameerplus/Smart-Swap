import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, live_value, oauth_for, sign_in

from smartswap import app_bundle, cli, login_item, paths, purge, runas, store, switch


@pytest.fixture
def setup(kc, monkeypatch, tmp_path):
    monkeypatch.setattr(app_bundle, "APP_PATH", tmp_path / "Smart-Swap.app")
    monkeypatch.setattr(login_item, "stop_now", lambda: None)
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc)
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc)
    runas.check_out(kc, "1", 1, alive=lambda p: True)
    app_bundle.build(python="/x/python")
    login_item.turn_on()
    return kc


def test_purge_removes_everything_but_the_live_login(setup, monkeypatch):
    kc = setup
    monkeypatch.setattr(runas, "_alive", lambda p: False)
    live_before = live_value(kc)
    purge.purge(kc)
    assert not paths.data_dir().exists() and not app_bundle.APP_PATH.exists() and not login_item.is_on()
    assert [k for k in kc.items if k[0] != "Claude Code-credentials"] == []
    assert live_value(kc) == live_before


def test_purge_asks_first(setup, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert cli.main(["purge"]) == 1
    assert paths.data_dir().exists() and store.load_login(setup, "uuid-aaaa") is not None


def test_purge_removes_keychain_items_of_folders_no_account_owns(setup, monkeypatch):
    from smartswap.claude_login import service_for

    kc = setup
    monkeypatch.setattr(runas, "_alive", lambda p: False)
    for folder in (runas.runs_dir() / "0ld0ld0l", paths.data_dir() / "sign-in-1234abcd"):
        folder.mkdir(parents=True)
        kc.items[(service_for(folder), "macuser")] = "{}"
    purge.purge(kc)
    assert [k for k in kc.items if k[0] != "Claude Code-credentials"] == []
