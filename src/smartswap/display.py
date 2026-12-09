"""Plain-text lines for the terminal. Nothing here ever receives a token."""

from datetime import datetime

from .overview import AccountUsage
from .store import Account
from .usage import Usage, Window

LABEL_WIDTH = 8


def duration(seconds: float) -> str:
    """`2h 43m`, `3d 4h` or `12m`. Anything under a minute is `under 1m`."""
    minutes = int(seconds // 60)
    if minutes < 1:
        return "under 1m"
    days, rest = divmod(minutes, 60 * 24)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def window_line(window: Window, now: datetime) -> str:
    percent = f"{round(window.percent):>3}%"
    if window.resets_at is None:
        reset = ""
    elif window.resets_at <= now:
        reset = "  has reset"
    else:
        reset = f"  resets in {duration((window.resets_at - now).total_seconds())}"
    return f"  {window.label:<{LABEL_WIDTH}} {percent}{reset}"


def usage_lines(usage: Usage | None, error: str | None, now: datetime) -> list[str]:
    if usage is None:
        return [f"  Usage unknown: {error}"] if error else []
    if not usage.windows:
        return ["  No usage reported yet."]
    return [window_line(w, now) for w in usage.windows]


def account_heading(account: Account, active: bool) -> str:
    """For example `2  work  me@example.com  (Acme)  Active`."""
    org = f"({account.org_name})" if account.org_name else ""
    parts = [str(account.number), account.name, account.email, org, "Active" if active else ""]
    return "  ".join(p for p in parts if p)


def account_block(item: AccountUsage, now: datetime) -> list[str]:
    return [account_heading(item.account, item.active), *usage_lines(item.usage, item.error, now)]


def account_data(item: AccountUsage, now: datetime) -> dict:
    """One account for `--json` output. Never holds a token."""
    account = item.account
    windows = []
    if item.usage is not None:
        for w in item.usage.windows:
            windows.append({
                "label": w.label,
                "percent": w.percent,
                "resets_at": w.resets_at.isoformat() if w.resets_at else None,
                "live": w.is_live(now),
            })
    return {
        "number": account.number,
        "name": account.name or None,
        "email": account.email,
        "organization": account.org_name or None,
        "active": item.active,
        "disabled": account.disabled,
        "limit": account.limit,
        "priority": account.priority,
        "usage": windows if item.usage is not None else None,
        "error": item.error,
    }
