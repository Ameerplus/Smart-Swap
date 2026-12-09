"""Finding Claude Code's `claude` command.

The menu bar app is started by macOS at login with a short search path
(`/usr/bin:/bin:/usr/sbin:/sbin`), which misses where Claude Code installs
itself. So the usual install places are searched as well.
"""

import os
import shutil
from pathlib import Path

from .claude_login import LoginError


def _places() -> list[str]:
    home = Path.home()
    return [
        str(home / ".local" / "bin"),
        str(home / ".claude" / "local"),
        "/opt/homebrew/bin",
        "/usr/local/bin",
        str(home / ".npm-global" / "bin"),
        str(home / ".bun" / "bin"),
        str(home / ".volta" / "bin"),
    ]


def search_path() -> str:
    """The current search path with the usual install places added."""
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return os.pathsep.join([*parts, *(p for p in _places() if p not in parts)])


def claude() -> str:
    found = shutil.which("claude", path=search_path())
    if found is None:
        raise LoginError("Claude Code's `claude` command was not found. Install Claude Code first.")
    return found


def env(**extra: str) -> dict[str, str]:
    """The environment to run `claude` with: this one, the fuller search path, and `extra`."""
    return {**os.environ, "PATH": search_path(), **extra}
