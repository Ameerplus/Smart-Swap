"""One short line for Claude Code's status line, for example
`⇄ Work  5h 72% · Week 38% · out in ~25 min`.

Claude Code runs the status line command often, so this reads only what the
menu bar app already saved: no Keychain, no network. In a `smartswap run`
terminal it shows that terminal's account. Figures older than 15
minutes say how old they are.
"""

import os
import time
from datetime import datetime, timezone
from pathlib import Path

from . import menu_model, overview, runas, usage_cache, usage_history
from .display_time import duration
from .forecast import forecast, short_text, urgent
from .store import AccountStore, display_title
from .usage import FIVE_HOUR, WEEKLY

STALE_SECONDS = 15 * 60
SHORT = {FIVE_HOUR: "5h", WEEKLY: "Week"}
COLOURS = {menu_model.OK: "32", menu_model.LOW: "38;5;208", menu_model.OUT: "31"}


def _paint(text: str, code: str, colour: bool) -> str:
    return f"\033[{code}m{text}\033[0m" if colour else text


def _account():
    """The account this Claude Code uses: in a `smartswap run` terminal, the
    one whose folder is CLAUDE_CONFIG_DIR; otherwise the active one."""
    accounts = AccountStore.load()
    folder = os.environ.get("CLAUDE_CONFIG_DIR")
    if folder:
        here = Path(folder).expanduser().resolve()
        for account in accounts.accounts:
            if runas.folder_for(account.uuid).resolve() == here:
                return account
    uuid = overview.active_uuid()
    return accounts.by_uuid(uuid) if uuid else None


def line(colour: bool = True, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    account = _account()
    if account is None:
        return ""
    entry = usage_cache.get(account.uuid)
    head = f"⇄ {display_title(account)}"
    if entry.usage is None:
        return head
    parts = []
    for window in entry.usage.live_windows(now):
        if window.label in SHORT:
            figure = f"{round(window.percent)}%"
            parts.append(f"{SHORT[window.label]} {_paint(figure, COLOURS[menu_model.level(window.percent)], colour)}")
    ahead = forecast(entry.usage, usage_history.readings(account.uuid), now)
    if ahead is not None:
        level = menu_model.OUT if urgent(ahead) else menu_model.LOW
        parts.append(_paint(short_text(ahead), COLOURS[level], colour))
    age = None if entry.read_at is None else time.time() - entry.read_at
    if age is not None and age >= STALE_SECONDS:
        parts.append(_paint(f"read {duration(age)} ago", "2", colour))
    return f"{head}  " + " · ".join(parts) if parts else head


def run(colour: bool = True) -> int:
    """Print the line. A status line must never fail loudly: on any problem
    it prints nothing."""
    try:
        text = line(colour)
    except Exception:  # never break Claude Code's status line
        text = ""
    if text:
        print(text)
    return 0
