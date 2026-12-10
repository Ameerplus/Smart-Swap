import json

from smartswap import claude_hooks


def test_install_adds_only_our_entries_and_remove_takes_only_them_out():
    path = claude_hooks.settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    theirs = {"hooks": {"Stop": [{"matcher": "", "hooks": [{"type": "command", "command": "/x/notify.sh"}]}]},
              "model": "fable", "permissions": {"allow": ["Bash(ls)"]}}
    path.write_text(json.dumps(theirs))
    assert not claude_hooks.is_installed()
    claude_hooks.install()
    claude_hooks.install()  # twice: still one entry each
    data = json.loads(path.read_text())
    assert claude_hooks.is_installed()
    assert data["model"] == "fable" and data["permissions"] == {"allow": ["Bash(ls)"]}
    assert data["hooks"]["Stop"][0]["hooks"][0]["command"] == "/x/notify.sh"
    for event in claude_hooks.EVENTS:
        ours = [h for e in data["hooks"][event] for h in e["hooks"] if claude_hooks._ours(h)]
        assert len(ours) == 1 and ours[0]["async"] is True
    claude_hooks.remove()
    assert json.loads(path.read_text()) == theirs


def test_install_creates_the_file_when_there_is_none():
    claude_hooks.install()
    assert claude_hooks.is_installed()
    claude_hooks.remove()
    assert json.loads(claude_hooks.settings_file().read_text()) == {}


def test_purge_takes_the_hook_out(kc):
    from smartswap import purge

    claude_hooks.install()
    done = purge.purge(kc)
    assert not claude_hooks.is_installed()
    assert "removed Smart-Swap's hook from Claude Code's settings" in done
