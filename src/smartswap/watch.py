"""A live view of every account in the terminal: `smartswap watch`.

It redraws every refresh interval (Settings) until Ctrl-C. Colours follow the
menu bar: green under 70%, orange from 70%, red from 90%.
"""

import shutil
import sys
import time
from datetime import datetime, timezone

from . import keychain, menu_model, overview
from .settings import Settings
from .store import AccountStore

COLOURS = {menu_model.OK: "\033[32m", menu_model.LOW: "\033[38;5;208m", menu_model.OUT: "\033[31m"}
DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"
BAR = 20


def bar(percent: float, level: str, colour: bool = True) -> str:
    filled = round(BAR * max(0.0, min(percent, 100.0)) / 100)
    body = "█" * filled + "░" * (BAR - filled)
    return f"{COLOURS[level]}{body}{RESET}" if colour else body


def screen(items, now: datetime, read_at: float, colour: bool = True) -> list[str]:
    bold, dim, reset = (BOLD, DIM, RESET) if colour else ("", "", "")
    settings = Settings.load()
    lines = [f"{dim}Smart-Swap · {menu_model.header_text(settings.auto_switch, time.time() - read_at)} · Ctrl-C to quit{reset}", ""]
    for block in menu_model.blocks(items, now):
        tags = [t for t, on in (("Active", block.active), ("Disabled", block.disabled), ("In a terminal", block.in_run)) if on]
        lines.append(f"{bold}{block.heading}{reset}" + (f"  {', '.join(tags)}" if tags else ""))
        for m in block.meters:
            lines.append(f"  {m.label:<8} {bar(m.percent, m.level, colour)} {m.figure:>4}  {dim}{m.reset}{reset}")
        if block.message:
            lines.append(f"  {dim}{block.message}{reset}")
        lines.append("")
    return lines


def run() -> int:
    colour = sys.stdout.isatty()
    kc = keychain.default_keychain()
    previous = []
    try:
        while True:
            items = menu_model.keep_last_known(overview.collect(kc, AccountStore.load().accounts), previous)
            previous = items
            lines = screen(items, datetime.now(timezone.utc), time.time(), colour)
            if colour:
                sys.stdout.write("\033[H\033[2J")
            width = shutil.get_terminal_size().columns
            sys.stdout.write("\n".join(line if colour else line[:width] for line in lines) + "\n")
            sys.stdout.flush()
            time.sleep(Settings.load().refresh_seconds)
    except KeyboardInterrupt:
        return 0

