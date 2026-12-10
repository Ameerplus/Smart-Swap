import os
import time

from smartswap import paths, runas, sessions


def fake_run(ps, lsof, env=""):
    def run(command):
        if command[:2] == ["ps", "-axo"]:
            return ps
        if command[0] == "lsof":
            return lsof
        if command[:2] == ["ps", "eww"]:
            return env
        return ""
    return run


PS = """\
    1     0 ??       /sbin/launchd
  100     1 ??       /Applications/Visual Studio Code.app/Contents/MacOS/Code
  101   100 ??       /Applications/Visual Studio Code.app/Contents/Frameworks/Code Helper.app/Contents/MacOS/Code Helper
  102   101 ttys001  /bin/zsh
  103   102 ttys001  claude
  104   103 ttys001  claude
  200     1 ??       /System/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal
  201   200 ttys002  /bin/zsh
  202   201 ttys002  /Users/me/.local/bin/claude
  300     1 ??       claude
"""
LSOF = "p103\nfcwd\nn/Users/me/web\np202\nfcwd\nn/Users/me/api\n"


def test_finds_sessions_their_apps_and_states(tmp_path):
    now = time.time()
    web = sessions.project_dir("/Users/me/web")
    web.mkdir(parents=True)
    (web / "a.jsonl").write_text("{}\n")  # written just now: working
    api = sessions.project_dir("/Users/me/api")
    api.mkdir(parents=True)
    old = api / "b.jsonl"
    old.write_text("{}\n")
    os.utime(old, (now - 600, now - 600))  # quiet for 10 minutes: idle
    found = sessions.scan([], fake_run(PS, LSOF), now)
    by_pid = {s.pid: s for s in found}
    assert set(by_pid) == {103, 202}  # the inner claude and the one without a terminal are left out
    assert (by_pid[103].app, by_pid[103].app_pid, by_pid[103].project) == ("Visual Studio Code", 100, "web")
    assert by_pid[103].state == sessions.WORKING
    assert (by_pid[202].app, by_pid[202].state) == ("Terminal", sessions.IDLE)
    assert sessions.counts(found, None) == {"working": 1, "waiting": 0, "idle": 1}


def test_waiting_comes_from_hook_events_until_the_session_moves_on():
    now = 10_000.0
    note = {"event": "Notification", "at": now - 30, "message": "Claude needs your permission to use Bash"}
    assert sessions.state_of(note, now - 31, now) == (sessions.WAITING, "Claude needs your permission to use Bash")
    assert sessions.state_of(note, now - 5, now)[0] == sessions.WORKING  # written after: moved on
    done = {"event": "Stop", "at": now - 60}
    assert sessions.state_of(done, now - 60, now) == (sessions.WAITING, "Finished: your turn")
    stale = {"event": "Stop", "at": now - 3600}
    assert sessions.state_of(stale, now - 3600, now)[0] == sessions.IDLE


def test_a_run_terminal_belongs_to_its_account():
    folder = str(runas.folder_for("uuid-bbbb"))
    env = f"  202 claude TERM=xterm CLAUDE_CONFIG_DIR={folder} HOME=/Users/me\n"
    found = sessions.scan(["uuid-aaaa", "uuid-bbbb"], fake_run(PS, LSOF, env))
    by_pid = {s.pid: s for s in found}
    assert by_pid[202].account_uuid == "uuid-bbbb" and by_pid[103].account_uuid is None


def test_hook_events_are_kept_per_session():
    sessions.record_event({"hook_event_name": "Stop", "transcript_path": "/t.jsonl"}, os.getpid(), now=5.0)
    sessions.record_event({"hook_event_name": "Stop"}, None)  # no session found: ignored
    assert sessions.load_events() == {str(os.getpid()): {"event": "Stop", "at": 5.0, "transcript": "/t.jsonl", "message": ""}}
    assert paths.data_dir().exists()
