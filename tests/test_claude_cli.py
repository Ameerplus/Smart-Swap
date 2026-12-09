import importlib

import pytest

from smartswap import paths


@pytest.fixture
def real_claude_cli():
    """The module itself, without the test guard's stand-in."""
    import smartswap.claude_cli as module

    return importlib.reload(module)


def test_found_in_local_bin_with_the_short_login_path(real_claude_cli, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")  # what macOS gives the app at login
    program = paths.home() / ".local" / "bin" / "claude"
    program.parent.mkdir(parents=True)
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    assert real_claude_cli.claude() == str(program)
    env = real_claude_cli.env(CLAUDE_CONFIG_DIR="/x")
    assert env["CLAUDE_CONFIG_DIR"] == "/x" and str(program.parent) in env["PATH"].split(":")
    assert env["PATH"].startswith("/usr/bin:/bin")


def test_a_clear_message_when_missing(real_claude_cli, monkeypatch):
    from smartswap.claude_login import LoginError

    monkeypatch.setenv("PATH", "/nonexistent")
    monkeypatch.setattr(real_claude_cli, "_places", lambda: [])
    with pytest.raises(LoginError, match="Install Claude Code"):
        real_claude_cli.claude()
