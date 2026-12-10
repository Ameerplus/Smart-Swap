"""Add Smart-Swap's hook to Claude Code's settings, or take it out again.

With the hook, Claude Code runs `smartswap hook` in the background when a
session finishes its turn (Stop), asks for permission (PermissionRequest) or
waits for you (Notification), so the menu can count it as waiting. Only
Smart-Swap's own entries are added or removed; every other setting and hook
in ~/.claude/settings.json stays exactly as it was.
"""

import json
import shutil
import sys
from pathlib import Path

from . import paths
from .files import write_json_atomic

EVENTS = ("Stop", "PermissionRequest", "Notification")
MARK = "smartswap"


def settings_file() -> Path:
    return paths.home() / ".claude" / "settings.json"


def command() -> str:
    """The hook command: the installed `smartswap`, else this Python."""
    found = shutil.which("smartswap") or str(paths.home() / ".local" / "bin" / "smartswap")
    if Path(found).exists():
        return f'"{found}" hook'
    return f'"{sys.executable}" -m smartswap.cli hook'


def _ours(hook: dict) -> bool:
    text = str(hook.get("command", ""))
    return MARK in text and text.rstrip().endswith(" hook")


def _load() -> dict:
    path = settings_file()
    if not path.exists():
        return {}
    data = json.loads(path.read_text())  # a damaged file is left alone: the error says so
    if not isinstance(data, dict):
        raise ValueError("Claude Code's settings file is not a JSON object.")
    return data


def is_installed() -> bool:
    try:
        hooks = _load().get("hooks", {})
    except (OSError, ValueError):
        return False
    return all(any(_ours(h) for entry in hooks.get(event, []) for h in entry.get("hooks", []))
               for event in EVENTS)


def install() -> None:
    data = _load()
    hooks = data.setdefault("hooks", {})
    mine = {"type": "command", "command": command(), "async": True}
    for event in EVENTS:
        entries = hooks.setdefault(event, [])
        if not any(_ours(h) for entry in entries for h in entry.get("hooks", [])):
            entries.append({"matcher": "", "hooks": [dict(mine)]})
    _save(data)


def remove() -> None:
    data = _load()
    hooks = data.get("hooks", {})
    for event in list(hooks):
        kept = []
        for entry in hooks[event]:
            inner = [h for h in entry.get("hooks", []) if not _ours(h)]
            if inner:
                kept.append({**entry, "hooks": inner})
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if not hooks and "hooks" in data:
        del data["hooks"]
    _save(data)


def _save(data: dict) -> None:
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    write_json_atomic(path, data, mode=mode)
