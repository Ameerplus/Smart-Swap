"""A Claude Desktop window per account.

Claude Desktop (measured with 18.35363.2) ignores `CLAUDE_USER_DATA_DIR` in
signed builds, but honours Chromium's `--user-data-dir` switch, and a second
copy with its own folder runs on its own. So each account gets a profile
folder; the person signs in to that account in its window once, and Claude
Desktop remembers it there. Smart-Swap never reads or copies those logins.
"""

import shutil
import subprocess
from pathlib import Path

from . import paths
from .store import Account, folder_name

APP = Path("/Applications/Claude.app")


def profile_for(uuid: str) -> Path:
    return paths.data_dir() / "desktop" / folder_name(uuid)


def _pid(uuid: str, run=subprocess.run) -> int | None:
    result = run(["pgrep", "-o", "-f", f"--user-data-dir={profile_for(uuid)}"], capture_output=True, text=True)
    text = (result.stdout or "").strip()
    return int(text) if result.returncode == 0 and text.isdigit() else None


def is_open(uuid: str, run=subprocess.run) -> bool:
    return _pid(uuid, run) is not None


def discard(uuid: str) -> None:
    """Remove the account's Claude Desktop profile, with its sign-in."""
    shutil.rmtree(profile_for(uuid), ignore_errors=True)


def open_for(account: Account, run=subprocess.run) -> bool:
    """Open the account's Claude Desktop, or bring it to the front. Returns True on a first open."""
    if not APP.exists():
        raise FileNotFoundError("Claude Desktop is not installed in /Applications.")
    profile = profile_for(account.uuid)
    first = not profile.exists()
    profile.mkdir(parents=True, exist_ok=True, mode=0o700)
    pid = _pid(account.uuid, run)
    if pid is not None:
        script = f'tell application "System Events" to set frontmost of (first process whose unix id is {pid}) to true'
        run(["osascript", "-e", script], capture_output=True, text=True)
    else:
        run(["open", "-n", "-a", str(APP), "--args", f"--user-data-dir={profile}"], capture_output=True, text=True)
    return first
