import json
import subprocess

import pytest
from conftest import ACCOUNT_A, ACCOUNT_B, SECRET_MARK, live_value, oauth_for, sign_in

from smartswap import cli, folders, overview, paths, renew, runas, store, switch
from smartswap.claude_login import service_for
from smartswap.store import AccountStore, StoreError

UUID_B = "uuid-bbbb"


@pytest.fixture
def b_inactive(kc):
    """B saved, A active. ~/.claude has shared and account-only entries."""
    sign_in(kc, ACCOUNT_B, oauth_for("b"))
    switch.save_current(kc, "home")
    sign_in(kc, ACCOUNT_A, oauth_for("a"))
    switch.save_current(kc, "work")
    shared = paths.home() / ".claude"
    (shared / "skills").mkdir(parents=True)
    (shared / "settings.json").write_text("{}")
    (shared / "policy-limits.json").write_text("{}")
    (shared / "daemon").mkdir()
    return kc


def fake_claude(kc, during=None, refresh_to=None):
    """Act like claude running under CLAUDE_CONFIG_DIR; optionally renew the login."""
    seen = {}

    def run(command, env):
        folder = env["CLAUDE_CONFIG_DIR"]
        service = service_for(folder)
        item = json.loads(kc.read(service))
        seen.update(command=command, folder=folder, login=item["claudeAiOauth"]["accessToken"])
        seen["claude_json"] = json.loads(open(f"{folder}/.claude.json").read())["oauthAccount"]["accountUuid"]
        if during:
            during(folder)
        item["mcpOAuth"] = {"server|1": {"accessToken": f"{SECRET_MARK}-mcp-run"}}
        if refresh_to:
            item["claudeAiOauth"] = oauth_for(refresh_to)
        kc.items[(service, kc.account_of(service))] = json.dumps(item)
        return subprocess.CompletedProcess(command, 0)

    return run, seen


def test_run_hands_over_the_login_and_takes_it_back(b_inactive):
    kc = b_inactive
    live_before = live_value(kc)

    def during(folder):
        assert UUID_B in runas.checked_out()
        with pytest.raises(StoreError, match="in use by `smartswap run`"):
            switch.switch_to(kc, UUID_B)
        assert renew.renew_if_needed(kc, UUID_B)["accessToken"].endswith("access-b")

    run, seen = fake_claude(kc, during, refresh_to="b-renewed-in-run")
    assert runas.run(kc, "home", ["--resume"], runner=run) == 0
    assert seen["command"] == ["claude", "--resume"] and seen["login"].endswith("access-b")
    assert seen["claude_json"] == UUID_B
    # the renewal that happened in the run is kept, and the live login never changed
    assert store.load_login(kc, UUID_B)["accessToken"].endswith("b-renewed-in-run")
    assert live_value(kc) == live_before
    assert runas.checked_out() == set()
    item = json.loads(kc.read(service_for(seen["folder"])))
    assert "claudeAiOauth" not in item and "mcpOAuth" in item


def test_run_folder_shares_settings_but_not_account_files(b_inactive):
    run, seen = fake_claude(b_inactive)
    runas.run(b_inactive, "home", [], runner=run)
    folder = runas.folder_for(UUID_B)
    assert (folder / "skills").is_symlink() and (folder / "settings.json").is_symlink()
    assert not (folder / "policy-limits.json").exists() and not (folder / "daemon").exists()


def test_the_active_account_runs_plain_claude(b_inactive):
    calls = []

    def runner(command, env):
        calls.append((command, "CLAUDE_CONFIG_DIR" in env))
        return subprocess.CompletedProcess(command, 0)

    assert runas.run(b_inactive, "work", ["-p", "hi"], runner=runner) == 0
    assert calls == [(["claude", "-p", "hi"], False)] and runas.checked_out() == set()
    with pytest.raises(StoreError, match="active one"):
        runas.check_out(b_inactive, "work", 1)


def test_a_closed_terminal_is_checked_in_later(b_inactive):
    kc = b_inactive
    runas.check_out(kc, "home", pid=999_999, alive=lambda pid: True)
    assert UUID_B in runas.checked_out()
    item = json.loads(kc.read(service_for(runas.folder_for(UUID_B))))
    item["claudeAiOauth"] = oauth_for("b-renewed")
    service = service_for(runas.folder_for(UUID_B))
    kc.items[(service, kc.account_of(service))] = json.dumps(item)
    runas.reclaim(kc, alive=lambda pid: False)
    assert runas.checked_out() == set()
    assert store.load_login(kc, UUID_B)["accessToken"].endswith("b-renewed")


def test_two_runs_share_one_checkout(b_inactive):
    kc = b_inactive
    alive = {1: True, 2: True}
    runas.check_out(kc, "home", 1, alive=lambda p: alive.get(p, False))
    runas.check_out(kc, "home", 2, alive=lambda p: alive.get(p, False))
    runas.check_in(kc, UUID_B, 1, alive=lambda p: alive.get(p, False))
    assert UUID_B in runas.checked_out()
    runas.check_in(kc, UUID_B, 2, alive=lambda p: alive.get(p, False))
    assert runas.checked_out() == set()


def test_choosing_skips_an_account_held_by_a_run(b_inactive, monkeypatch):
    kc = b_inactive
    runas.check_out(kc, "home", 1, alive=lambda p: True)
    monkeypatch.setattr(runas, "_alive", lambda p: True)
    from smartswap.usage import Usage, Window

    items = overview.collect(kc, AccountStore.load().accounts, lambda o: Usage([Window("5-hour", 1.0, None)]))
    held = next(i for i in items if i.account.uuid == UUID_B)
    assert held.in_run and held.usage is not None
    assert [a.uuid for a, _ in overview.candidates(items)] == ["uuid-aaaa"]
    assert overview.switchable(AccountStore.load().accounts)[0].uuid == "uuid-aaaa"


def test_run_uses_the_linked_folder(b_inactive, tmp_path, monkeypatch, capsys):
    project = tmp_path / "project" / "sub"
    project.mkdir(parents=True)
    folders.link(tmp_path / "project", UUID_B)
    monkeypatch.chdir(project)
    calls = []
    monkeypatch.setattr(runas, "run", lambda kc, key, extra: calls.append((key, extra)) or 0)
    assert cli.main(["run", "--", "-p", "hi"]) == 0
    assert calls == [("1", ["-p", "hi"])]
    assert cli.main(["run", "work", "--", "--resume"]) == 0
    assert calls[-1] == ("work", ["--resume"])


def test_map_and_unmap(b_inactive, tmp_path, capsys):
    assert cli.main(["map", "home", str(tmp_path)]) == 0
    assert folders.account_for(tmp_path / "x") == (tmp_path.resolve(), UUID_B)
    cli.main(["map"])
    assert "home" in capsys.readouterr().out
    assert cli.main(["unmap", str(tmp_path)]) == 0
    assert folders.account_for(tmp_path) is None


def test_rc_runs_remote_control_as_the_account(b_inactive, monkeypatch):
    calls = []
    monkeypatch.setattr(runas, "run", lambda kc, key, extra: calls.append((key, extra)) or 0)
    assert cli.main(["rc", "home", "laptop"]) == 0
    assert calls == [("home", ["--remote-control", "laptop"])]
    cli.main(["rc", "home"])
    assert calls[-1] == ("home", ["--remote-control"])
