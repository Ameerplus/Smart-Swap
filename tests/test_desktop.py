import subprocess

import pytest

from smartswap import desktop
from smartswap.store import Account


@pytest.fixture
def fake(monkeypatch, tmp_path):
    app = tmp_path / "Claude.app"
    app.mkdir()
    monkeypatch.setattr(desktop, "APP", app)
    calls, running = [], {"yes": False}

    def run(command, **kwargs):
        calls.append(command)
        if command[0] == "pgrep":
            return subprocess.CompletedProcess(command, 0 if running["yes"] else 1, "4242\n" if running["yes"] else "")
        return subprocess.CompletedProcess(command, 0)

    return calls, running, run


def test_first_open_makes_a_profile_and_a_new_copy(fake):
    calls, running, run = fake
    account = Account(1, "uuid-aaaa1111", "a@b.c")
    assert desktop.open_for(account, run) is True
    profile = desktop.profile_for(account.uuid)
    assert profile.is_dir() and profile.stat().st_mode & 0o777 == 0o700
    assert calls[-1][:3] == ["open", "-n", "-a"] and calls[-1][-1] == f"--user-data-dir={profile}"
    running["yes"] = True
    assert desktop.open_for(account, run) is False
    assert calls[-1][0] == "osascript" and "4242" in calls[-1][-1]


def test_missing_app(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(desktop, "APP", tmp_path / "nope.app")
    with pytest.raises(FileNotFoundError):
        desktop.open_for(Account(1, "u"), fake[2])
