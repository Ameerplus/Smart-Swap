"""Claude Code sessions running on this Mac, for the counts in the menu and
the "your turn" rows.

A session is a `claude` process with a terminal. Its folder comes from
`lsof`, its account from CLAUDE_CONFIG_DIR (set only by `smartswap run`;
otherwise it uses the active login), and the app it runs in from its parent
processes. Whether it is working comes from when its session file last
changed. Whether it is waiting for you comes from Claude Code's own hooks,
when the person has turned them on (`smartswap hooks install`): Claude Code
then runs `smartswap hook`, which records the event here.

Nothing is sent anywhere. Only times, folders and the hook's short message
are kept, in data_dir/session-events.json.
"""

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import paths, runas
from .files import read_json, write_json_atomic

WORKING = "working"
WAITING = "waiting"
IDLE = "idle"

WORKING_SECONDS = 60  # a session file written this recently: working
FINISHED_WAIT_SECONDS = 600  # a finished turn counts as waiting this long
QUIET_AFTER_EVENT = 3  # writes this soon after a hook event belong to it

Run = Callable[[list[str]], str]


def _run(command: list[str]) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


@dataclass
class Session:
    pid: int
    tty: str
    folder: str
    account_uuid: str | None  # None: the active login
    app: str  # for example "Terminal", "Visual Studio Code"; "" when unknown
    app_pid: int | None
    state: str = IDLE
    note: str = ""  # why it waits, for example "Claude needs your permission to use Bash"

    @property
    def project(self) -> str:
        return Path(self.folder).name or self.folder


def _processes(run: Run) -> dict[int, tuple[int, str, str]]:
    """pid -> (parent pid, terminal, executable path)."""
    table = {}
    for line in run(["ps", "-axo", "pid=,ppid=,tty=,comm="]).splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = (int(parts[1]), parts[2], parts[3])
    return table


def _is_claude(command: str) -> bool:
    return Path(command).name == "claude"


def claude_pid_above(pid: int, table: dict[int, tuple[int, str, str]]) -> int | None:
    """The nearest `claude` process at or above `pid`."""
    seen = set()
    while pid in table and pid not in seen:
        seen.add(pid)
        if _is_claude(table[pid][2]):
            return pid
        pid = table[pid][0]
    return None


def _app(pid: int, table: dict[int, tuple[int, str, str]]) -> tuple[str, int | None]:
    """The app a process runs in: the outermost `.app` among its parents."""
    found = ("", None)
    seen = set()
    while pid in table and pid not in seen:
        seen.add(pid)
        command = table[pid][2]
        if ".app/" in command:
            bundle = command.split(".app/")[0]
            found = (Path(bundle).name, pid)
        pid = table[pid][0]
    return found


def _folders(pids: list[int], run: Run) -> dict[int, str]:
    if not pids:
        return {}
    out, pid = {}, None
    for line in run(["lsof", "-a", "-p", ",".join(map(str, pids)), "-d", "cwd", "-Fpn"]).splitlines():
        if line.startswith("p") and line[1:].isdigit():
            pid = int(line[1:])
        elif line.startswith("n") and pid is not None:
            out[pid] = line[1:]
    return out


def _accounts(pids: list[int], run: Run, uuids: list[str]) -> dict[int, str]:
    """pid -> account uuid, for sessions started by `smartswap run`."""
    if not pids or not uuids:
        return {}
    folders = {str(runas.folder_for(u)): u for u in uuids}
    out = {}
    for line in run(["ps", "eww", "-o", "pid=,command=", "-p", ",".join(map(str, pids))]).splitlines():
        pid, _, rest = line.strip().partition(" ")
        if not pid.isdigit() or "CLAUDE_CONFIG_DIR=" not in rest:
            continue
        value = rest.split("CLAUDE_CONFIG_DIR=", 1)[1]
        for folder, uuid in folders.items():
            if value.startswith(folder):
                out[int(pid)] = uuid
    return out


def project_dir(folder: str, config_dir: Path | None = None) -> Path:
    """Where Claude Code keeps the session files of a folder."""
    base = (config_dir or paths.home() / ".claude") / "projects"
    return base / re.sub(r"[^A-Za-z0-9-]", "-", folder)


def events_file() -> Path:
    return paths.data_dir() / "session-events.json"


def load_events() -> dict[str, dict]:
    try:
        data = read_json(events_file(), default={})
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def record_event(payload: dict, claude_pid: int | None, now: float | None = None) -> None:
    """Keep the latest hook event of one session."""
    if claude_pid is None:
        return
    data = {pid: e for pid, e in load_events().items() if pid.isdigit() and _alive(int(pid))}
    data[str(claude_pid)] = {
        "event": str(payload.get("hook_event_name") or ""),
        "at": now or time.time(),
        "transcript": str(payload.get("transcript_path") or ""),
        "message": str(payload.get("message") or "")[:200],
    }
    paths.ensure_data_dir()
    write_json_atomic(events_file(), data)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _mtime(path: str | Path) -> float:
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return 0.0


def state_of(event: dict | None, written: float, now: float) -> tuple[str, str]:
    """(state, note) from the latest hook event and when the session file
    last changed. A write after the event means the session moved on."""
    if event and written <= event.get("at", 0) + QUIET_AFTER_EVENT:
        kind = event.get("event")
        if kind in ("Notification", "PermissionRequest"):
            return WAITING, event.get("message") or "Needs your approval"
        if kind == "Stop" and now - event.get("at", 0) <= FINISHED_WAIT_SECONDS:
            return WAITING, "Finished: your turn"
    if now - written <= WORKING_SECONDS:
        return WORKING, ""
    return IDLE, ""


def scan(uuids: list[str], run: Run = _run, now: float | None = None) -> list[Session]:
    """Every Claude Code session with a terminal, with its state."""
    now = now or time.time()
    table = _processes(run)
    pids = [pid for pid, (ppid, tty, command) in table.items()
            if _is_claude(command) and tty not in ("??", "") and not (ppid in table and _is_claude(table[ppid][2]))]
    folders = _folders(pids, run)
    accounts = _accounts(pids, run, uuids)
    events = load_events()
    sessions = []
    by_dir: dict[Path, list[int]] = {}
    for pid in pids:
        folder = folders.get(pid, "")
        uuid = accounts.get(pid)
        app, app_pid = _app(pid, table)
        sessions.append(Session(pid, table[pid][1], folder, uuid, app, app_pid))
        if folder:
            config = runas.folder_for(uuid) if uuid else None
            by_dir.setdefault(project_dir(folder, config), []).append(pid)
    # Each session's file: the one its hook named, else the newest files of
    # its folder, one per session there.
    files: dict[int, str] = {}
    for directory, group in by_dir.items():
        named = {pid: events[str(pid)]["transcript"] for pid in group
                 if str(pid) in events and events[str(pid)].get("transcript")}
        files.update(named)
        try:
            newest = sorted(directory.glob("*.jsonl"), key=_mtime, reverse=True)
        except OSError:
            newest = []
        spare = [str(f) for f in newest if str(f) not in named.values()]
        for pid in group:
            if pid not in files and spare:
                files[pid] = spare.pop(0)
    for session in sessions:
        written = _mtime(files[session.pid]) if session.pid in files else 0.0
        session.state, session.note = state_of(events.get(str(session.pid)), written, now)
    return sessions


def counts(sessions: list[Session], uuid: str | None) -> dict[str, int]:
    """{working, waiting, idle} for one account (None: the active login)."""
    out = {WORKING: 0, WAITING: 0, IDLE: 0}
    for session in sessions:
        if session.account_uuid == uuid:
            out[session.state] += 1
    return out


def hook_main() -> int:
    """`smartswap hook`: Claude Code runs this for its Notification,
    PermissionRequest and Stop hooks with a JSON event on stdin. It records the event and stays silent;
    it never fails Claude Code."""
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        table = _processes(_run)
        record_event(payload if isinstance(payload, dict) else {}, claude_pid_above(os.getppid(), table))
    except Exception:  # never break Claude Code
        pass
    return 0
