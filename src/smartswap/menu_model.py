"""What the menu bar shows, as plain data. No AppKit here, so it is easy to test.

The drawing layer (`menubar.py`) turns these values into an icon, a title and
menu rows. Colour rule from the user's design (SPEC.md, "Menu bar design"):
under 70% is fine, 70-89% is getting low, 90% or more is almost out. A window
whose reset time has passed does not count.
"""

import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from . import choose, forecast
from .display_time import duration
from .overview import AccountUsage
from .store import display_title
from .settings import TITLE_BOTH, TITLE_SESSION, TITLE_WEEKLY
from .usage import FIVE_HOUR, WEEKLY, Usage, Window

OK = "ok"
LOW = "low"
OUT = "out"

LOW_FROM = 70
OUT_FROM = 90

# Figures read less than this long ago are shown without a note, even while
# Smart-Swap waits for Anthropic: they are still close enough.
STALE_NOTE_SECONDS = 300
TREND_HOURS = 5


def level(percent: float) -> str:
    if percent >= OUT_FROM:
        return OUT
    if percent >= LOW_FROM:
        return LOW
    return OK


def _whole(percent: float) -> str:
    return f"{round(percent)}%"


def title_text(
    usage: Usage | None,
    now: datetime,
    mode: str = TITLE_BOTH,
    show_models: bool = True,
    name: str = "",
) -> str:
    """For example `18% · 22% · Fable 25%`. `mode` picks the 5-hour and weekly
    figures, `show_models` adds per-model figures with the model name, and
    `name` goes in front. Empty means the icon stands alone."""
    parts = [name] if name else []
    if usage is None:
        return " · ".join([*parts, "–"])
    wanted = {TITLE_SESSION: {FIVE_HOUR}, TITLE_WEEKLY: {WEEKLY}, TITLE_BOTH: {FIVE_HOUR, WEEKLY}}.get(mode, set())
    for window in usage.live_windows(now):
        if window.label in (FIVE_HOUR, WEEKLY):
            if window.label in wanted:
                parts.append(_whole(window.percent))
        elif show_models:
            parts.append(f"{window.label} {_whole(window.percent)}")
    return " · ".join(parts)


def icon_level(usage: Usage | None, now: datetime) -> str:
    """The highest live figure sets the icon colour. Unknown usage stays plain."""
    return OK if usage is None else level(usage.highest(now))


def reset_text(window: Window, now: datetime) -> str:
    if window.resets_at is None:
        return ""
    if window.resets_at <= now:
        return "has reset"
    return f"resets in {duration((window.resets_at - now).total_seconds())}"


@dataclass
class Meter:
    label: str
    percent: float
    level: str
    figure: str
    reset: str
    # The same, short, for a column: "2h 16m", "6d 9h"; empty when said above.
    reset_short: str = ""


# Avatar colours: distinct in lightness as well as hue, white text readable on each.
AVATAR_COLOURS = ("#1f6feb", "#0f8a6a", "#8a3ffc", "#c2410c", "#be185d", "#475569")


@dataclass
class Block:
    uuid: str
    heading: str
    active: bool
    disabled: bool = False
    in_run: bool = False
    meters: list[Meter] = field(default_factory=list)
    message: str | None = None
    title: str = ""
    subtitle: str = ""
    initial: str = ""
    colour: str = AVATAR_COLOURS[0]
    badge: str = ""
    # When it runs out at the current pace, if before its reset: a full line,
    # a short one, and whether it is close (red) or not (orange).
    forecast: str = ""
    forecast_short: str = ""
    urgent: bool = False
    # The top card and the other accounts' rows (Cards style): the highest
    # live window, a plain sentence and its colour level ("" = grey), a
    # second line, and the trend of that window as (0-1 across the last
    # 5 hours, percent) points.
    top_percent: float | None = None
    top_label: str = ""
    top_level: str = OK
    status: str = ""
    status_level: str = ""
    detail: str = ""
    trend: list = field(default_factory=list)
    sentence: str = ""
    sentence_level: str = ""
    # Claude Code sessions on this account: {"working": n, "waiting": n,
    # "idle": n}; empty when it has none.
    sessions: dict = field(default_factory=dict)
    # Room that would go unused soon: "Use it first: 60% left, resets in ~20 min".
    use_it: str = ""
    use_it_short: str = ""


def avatar_colour(number: int) -> str:
    """Account 1 gets the first colour, and so on, so colours stay put."""
    return AVATAR_COLOURS[(max(number, 1) - 1) % len(AVATAR_COLOURS)]


def badge(active: bool, disabled: bool, in_run: bool) -> str:
    if active:
        return "Active"
    if in_run:
        return "In a terminal"
    if disabled:
        return "Disabled"
    return "Switch"


def heading(item: AccountUsage) -> str:
    """For example `1  me@example.com`, or `1  work · me@example.com` with a name."""
    account = item.account
    details = [d for d in (account.name, account.email) if d]
    return f"{account.number}  " + " · ".join(details)


def top_window(usage: Usage | None, now: datetime) -> Window | None:
    """The live window with the highest figure: the one that runs out first."""
    return None if usage is None else max(usage.live_windows(now), key=lambda w: w.percent, default=None)


def _resets(window: Window, now: datetime) -> str:
    if window.resets_at is None or window.resets_at <= now:
        return ""
    return duration((window.resets_at - now).total_seconds())


def status(item: AccountUsage, now: datetime) -> tuple[str, str, str]:
    """The active account's sentence, its colour level ("" = grey) and a
    second line, for example ("Plenty of room", OK, "5-hour resets in 2h 16m")."""
    top = top_window(item.usage, now)
    if item.usage is None:
        return item.error or "Usage unknown.", "", ""
    if top is None:
        return "Plenty of room", OK, "No usage reported yet."
    resets = _resets(top, now)
    detail = f"{top.label} resets in {resets}" if resets else ""
    if item.forecast is not None:
        line = f"At this pace, out in ~{forecast.short_minutes(item.forecast.minutes_to(100))}"
        rate = f"Using about {round(item.forecast.per_minute * 60)}% an hour"
        return line, OUT if forecast.urgent(item.forecast) else LOW, rate
    if top.percent >= OUT_FROM:
        return "Almost out", OUT, detail
    if top.percent >= LOW_FROM:
        return "Getting low", LOW, detail
    return "Plenty of room", OK, detail


def sentence(item: AccountUsage, limit: float, now: datetime) -> tuple[str, str]:
    """Another account's one line and its colour level ("" = grey)."""
    if item.in_run:
        return "In use in a terminal", ""
    if item.account.disabled:
        return "Skipped when switching", ""
    if item.usage is None:
        return item.error or "Usage unknown.", ""
    at = free_at(item.usage, item.account.limit_or(limit), now)
    if at is not None:
        return f"At its limit · frees up in {duration((at - now).total_seconds())}", OUT
    minutes = choose.use_it_minutes(item.usage, now)
    room = round(100 - item.usage.highest(now))
    if minutes is not None:
        return f"Use it first · resets in {duration(minutes * 60)}", OK
    if room >= 70:
        return f"Lots of room · {room}% left", OK
    top = top_window(item.usage, now)
    resets = _resets(top, now) if top else ""
    return f"{room}% left" + (f" · resets in {resets}" if resets else ""), ""


def trend_points(readings: list, label: str, now: datetime) -> list[tuple[float, float]]:
    """(0-1 across the last 5 hours, percent) for one window. Empty when there
    are too few readings, or they cover under 10 minutes, to draw a line."""
    start = now.timestamp() - TREND_HOURS * 3600
    points = [(t, w[label][0]) for t, w in readings if label in w and t >= start]
    if len(points) < 3 or points[-1][0] - points[0][0] < 600:
        return []
    return [((t - start) / (TREND_HOURS * 3600), p) for t, p in points]


def block(item: AccountUsage, now: datetime, limit: float = 90) -> Block:
    account = item.account
    title = display_title(account)
    result = Block(
        uuid=account.uuid,
        heading=heading(item),
        active=item.active,
        disabled=account.disabled,
        in_run=item.in_run,
        title=title,
        subtitle=" · ".join(p for p in (account.email, account.plan) if p),
        initial=(title[:1] or str(account.number)).upper(),
        colour=avatar_colour(account.number),
        badge=badge(item.active, account.disabled, item.in_run),
    )
    minutes = choose.use_it_minutes(item.usage, now)
    if minutes is not None and not item.active and not account.disabled and not item.in_run:
        room = round(100 - item.usage.highest(now))
        result.use_it = f"Use it first: {room}% left, resets in ~{forecast.short_minutes(minutes)}"
        result.use_it_short = "use it first"
    if item.forecast is not None:
        result.forecast = forecast.text(item.forecast)
        result.forecast_short = forecast.short_text(item.forecast)
        result.urgent = forecast.urgent(item.forecast)
    top = top_window(item.usage, now)
    if top is not None:
        result.top_percent, result.top_label, result.top_level = top.percent, top.label, level(top.percent)
        result.trend = trend_points(item.trend, top.label, now)
    result.status, result.status_level, result.detail = status(item, now)
    result.sentence, result.sentence_level = sentence(item, limit, now)
    if item.usage is None:
        result.message = item.error or "Usage unknown."
        return result
    if not item.usage.windows:
        result.message = "No usage reported yet."
        return result
    age = None if item.read_at is None else time.time() - item.read_at
    if item.waiting and age is not None and age >= STALE_NOTE_SECONDS:
        result.message = f"Last read {ago_text(age)}."
    previous_reset = None
    for window in item.usage.windows:
        live = window.is_live(now)
        percent = window.percent if live else 0.0
        reset = reset_text(window, now)
        # A per-model window usually resets with the weekly one: say it once.
        shown = "" if reset and reset == previous_reset else reset
        previous_reset = reset
        short = shown.removeprefix("resets in ") if shown != "has reset" else "reset"
        result.meters.append(Meter(window.label, percent, level(percent), _whole(percent), shown, short))
    return result


def blocks(items: list[AccountUsage], now: datetime, limit: float = 90, running: list | None = None) -> list[Block]:
    """One block per account. `running` (from `sessions.scan`) adds each
    account's session counts; sessions on the active login count for the
    active account."""
    result = [block(item, now, limit) for item in items]
    for item, b in zip(items, result):
        counts = {"working": 0, "waiting": 0, "idle": 0}
        for session in running or []:
            if session.account_uuid == item.account.uuid or (session.account_uuid is None and item.active):
                counts[session.state] += 1
        b.sessions = counts if any(counts.values()) else {}
    return result


SESSION_WORDS = (("working", "working"), ("waiting", "waiting"), ("idle", "idle"))


def session_parts(counts: dict) -> list[tuple[str, str]]:
    """(state, text) for each state with sessions, for example
    [("working", "4 working"), ("waiting", "1 waiting")]."""
    return [(state, f"{counts[state]} {word}") for state, word in SESSION_WORDS if counts.get(state)]


@dataclass
class Waiting:
    pid: int
    project: str
    note: str
    app: str


MAX_WAITING_ROWS = 3


def waiting_rows(running: list | None) -> tuple[list[Waiting], int]:
    """Sessions waiting for you, at most MAX_WAITING_ROWS, and how many more."""
    waiting = [s for s in running or [] if s.state == "waiting"]
    rows = [Waiting(s.pid, s.project, s.note, s.app) for s in waiting[:MAX_WAITING_ROWS]]
    return rows, max(0, len(waiting) - MAX_WAITING_ROWS)


def waiting_alert(session) -> str:
    """For example `website is waiting for you: Needs your approval.`"""
    note = session.note.rstrip(".") if session.note else "your turn"
    return f"{session.project} is waiting for you: {note}."


def keep_last_known(new: list[AccountUsage], old: list[AccountUsage]) -> list[AccountUsage]:
    """When a read fails for an account that had usage before, keep the old
    figures, so a refused or failed read does not blank the menu. A window
    whose reset time has passed still stops counting, as everywhere else."""
    previous = {item.account.uuid: item.usage for item in old if item.usage is not None}
    kept = []
    for item in new:
        if item.usage is None and item.account.uuid in previous:
            item = replace(item, usage=previous[item.account.uuid], error=None)
        kept.append(item)
    return kept


def active_usage(items: list[AccountUsage]) -> Usage | None:
    for item in items:
        if item.active:
            return item.usage
    return None


def ago_text(seconds_ago: float) -> str:
    minutes = int(seconds_ago // 60)
    if minutes < 1:
        return "just now"
    return f"{duration(seconds_ago)} ago"


def header_text(auto_switch: bool, seconds_ago: float | None) -> str:
    """For example `Auto-switch off · usage read 1m ago`."""
    state = "on" if auto_switch else "off"
    usage = "reading usage…" if seconds_ago is None else f"usage read {ago_text(seconds_ago)}"
    return f"Auto-switch {state} · {usage}"


def title_name(account) -> str:
    """The short name for the menu bar: the account's name, else the part of
    the email before the @."""
    if account is None:
        return ""
    return account.name or account.email.split("@")[0]


def updated_text(seconds_ago: float | None) -> str:
    """For the menu header, for example `Updated 3 min ago`."""
    if seconds_ago is None:
        return "Reading usage…"
    minutes = int(seconds_ago // 60)
    if minutes < 1:
        return "Updated just now"
    if minutes < 60:
        return f"Updated {minutes} min ago"
    return f"Updated {duration(seconds_ago)} ago"


SHORT_LABELS = {"5-hour": "5h", "Weekly": "Week"}


def figures_line(block: Block) -> str:
    """For the Compact style: `5h 32% · Week 20% · Fable 7%`, or the message."""
    if not block.meters:
        return block.message or ""
    return " · ".join(f"{SHORT_LABELS.get(m.label, m.label)} {m.figure}" for m in block.meters)


def short_names(accounts) -> dict[int, str]:
    """A short name per account number, for "Recent switches" and the
    timeline: the card title, with the email before the @ added when two
    accounts share a title, for example `Team (sam)`."""
    titles = [display_title(a) for a in accounts]
    return {
        a.number: t if titles.count(t) == 1 else f"{t} ({title_name(a)})"
        for a, t in zip(accounts, titles)
    }


# The capacity timeline: when accounts at their limit can be used again.
HORIZON_MINUTES = 5 * 60


@dataclass
class FreeUp:
    name: str
    initial: str
    colour: str
    minutes: float


@dataclass
class Capacity:
    frees: list[FreeUp]  # soonest first
    text: str  # for example `Client frees up in 41m · Work in 2h 16m`


def free_at(usage: Usage, limit: float, now: datetime) -> datetime | None:
    """When every window at `limit`% or more has reset, so the account can be
    used again. None when it is under its limit, or a full window has no
    reset time."""
    full = [w for w in usage.live_windows(now) if w.percent >= limit]
    if not full or any(w.resets_at is None for w in full):
        return None
    return max(w.resets_at for w in full)


def capacity(items: list[AccountUsage], limit: float, now: datetime) -> Capacity | None:
    """Accounts at their limit and when each frees up, or None when none is."""
    names = short_names([item.account for item in items])
    frees = []
    for item in items:
        if item.usage is None or item.account.disabled:
            continue
        at = free_at(item.usage, item.account.limit_or(limit), now)
        if at is None:
            continue
        title = display_title(item.account)
        frees.append(FreeUp(names[item.account.number], (title[:1] or "?").upper(),
                            avatar_colour(item.account.number), (at - now).total_seconds() / 60))
    if not frees:
        return None
    frees.sort(key=lambda f: f.minutes)
    parts = [f"{f.name} {'frees up in ' if i == 0 else 'in '}{duration(f.minutes * 60)}" for i, f in enumerate(frees[:3])]
    return Capacity(frees, " · ".join(parts))


BUTTONS = ("Switch to best", "Switch to next", "Refresh")


def button_hints(items: list[AccountUsage], now: datetime) -> tuple[str, list[str]]:
    """What the three buttons will do, in plain words: the line shown under
    them, and one line per button for when the pointer is on it."""
    names = short_names([item.account for item in items])
    active_uuid = next((item.account.uuid for item in items if item.active), None)
    best = choose.best_choice([(i.account, i.usage) for i in items if not i.in_run], now)
    if best is None:
        idle = "Usage has not been read yet."
        best_hint = "Switches to the account with the most room left."
    elif best.target.uuid == active_uuid:
        idle = best_hint = "You are on the best account right now."
    else:
        name = names[best.target.number]
        idle = f"Best now: {name}, {best.reason}."
        best_hint = f"Switches to {name}: {best.reason}."
    after = choose.next_account([i.account for i in items if not i.in_run], active_uuid)
    next_hint = (f"Switches to {names[after.number]}, the next account in order." if after
                 else "There is no other account to switch to.")
    return idle, [best_hint, next_hint, "Reads every account's usage again now."]


def auto_note(on: bool, kept: str) -> str:
    """The line under the auto-switch toggle."""
    if kept:
        return kept
    return "Moves you before an account runs out" if on else "Off: you switch accounts yourself"


# Tooltips: what each option does, in plain words. Keyed by the item's title.
TIPS = {
    "Accounts": "Add, skip or forget accounts, and see recent switches.",
    "Settings": "How the menu looks, what the menu bar shows, auto-switch and sound alerts.",
    "Quit Smart-Swap": "Close Smart-Swap. Claude Code stays on the account it is using.",
    # Accounts ›
    "Next account with room": "Switch to the next account that is still under its limit.",
    "Sign in with another account…": "Opens your browser to sign in. The new account is saved; you stay on the current one.",
    "Use Claude Code's current account": "Save the account Claude Code is signed in to right now.",
    "Paste a setup token…": "Add an account from a token made with `claude setup-token`. Opens Terminal.",
    "Skip when switching": "Ticked accounts are never switched to, by you or by auto-switch.",
    "Forget an account": "Delete everything Smart-Swap kept for an account. Asks first.",
    "Save the current login again": "Store a fresh copy of the current login, for example after signing in again.",
    "Recent switches": "The last switches, newest first, and why each happened.",
    # Settings ›
    "Menu style": "How accounts look in this menu: cards, slim rows or rings.",
    "Cards": "A card per account with a bar for each usage window.",
    "Compact": "One slim row per account, like the Wi-Fi menu.",
    "Rings": "Large rings for the active account, small rings for the others.",
    "Menu bar shows": "What appears next to the ⇄ icon at the top of the screen.",
    "Usage ring": "A ring around the icon that fills as the active account's usage grows.",
    "Account name": "Show the active account's name next to the icon.",
    "No figures": "Show only the icon.",
    "5-hour only": "Show the 5-hour usage figure.",
    "Weekly only": "Show the weekly usage figure.",
    "5-hour and weekly": "Show both usage figures.",
    "Model figures": "Also show per-model figures, for example Fable 14%.",
    "Read usage every": "How often the active account's usage is read. Other accounts: every 5 minutes.",
    "Auto-switch": "When Smart-Swap moves Claude Code to another account by itself.",
    "On": "Turn auto-switch on or off.",
    "Also when Claude Code hits a limit": (
        "Switch within seconds when Claude Code says a limit was hit. With auto-switch off, it only tells you."
    ),
    "Sound alerts": "Play a sound, or speak, when something happens.",
    "Your turn alerts": "Show and chime when a Claude Code session finishes or needs your approval. Asks before changing Claude Code's settings.",
    "Open at login": "Start Smart-Swap when you log in to your Mac.",
    # Sound alerts ›
    "Sound alerts on": "Turn all sound alerts on or off.",
    "When": "Which events make a sound.",
    "Levels": "Usage levels that make a sound, once per usage window.",
    "Sound": "The sound to play.",
    "Speak the message": "Say the alert out loud instead of playing a sound.",
    "Choose a file…": "Use your own sound file.",
    "Volume": "How loud alerts are.",
    "Which accounts": "Alerts for the active account only, or for every account.",
    "Active account only": "Alerts only for the account Claude Code is using.",
    "All accounts": "Alerts for every saved account.",
    "Quiet hours": "No sounds during these hours.",
    "Play a test alert": "Play the chosen sound now.",
}
CARD_TIP = "Click to switch Claude Code to this account."
ACTIVE_CARD_TIP = "Claude Code is using this account."
RUNWAY_TIP = ("All your accounts' weekly room added up, against this week's pace. "
              "The mark shows what you need until the first weekly reset.")
TIMELINE_TIP = "When accounts at their limit can be used again, over the next 5 hours."


def auto_tip(limit: int) -> str:
    return (f"Moves Claude Code to another account by itself when this one reaches {limit}%, "
            "or when your pace says it will within about 10 minutes.")


def limit_tip(percent: int) -> str:
    return f"Auto-switch moves you when an account reaches {percent}%."


# The combined runway: all accounts' weekly room against this week's pace.
WEEK_SECONDS = 7 * 24 * 3600
MIN_ELAPSED_SECONDS = 24 * 3600  # a week this young has no steady pace yet


@dataclass
class Runway:
    headline: str
    detail: str
    level: str  # OK: lasts past the reset; OUT: runs out before it
    segments: list  # (avatar colour, share of the bar) per account, in order
    mark: float | None  # share of the bar needed until the reset


def _when(at: datetime, now: datetime, exact: bool = False) -> str:
    """For example `Fri 10am`, or `today 3pm`, in local time. A guess
    (not `exact`) is rounded to the hour."""
    local, today = at.astimezone(), now.astimezone().date()
    if not exact:
        local = (local + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
    hour = local.strftime("%-I%p").lower() if local.minute == 0 else local.strftime("%-I:%M%p").lower()
    day = "today" if local.date() == today else local.strftime("%a")
    return f"{day} {hour}"


def runway(items: list[AccountUsage], now: datetime) -> Runway | None:
    """Will all enabled accounts together last until the first weekly reset,
    at this week's pace? Each account's pace is its weekly figure over the
    time since its week began. None with fewer than two accounts to add up."""
    weekly = []
    for item in items:
        if item.usage is None or item.account.disabled:
            continue
        week = next((w for w in item.usage.live_windows(now) if w.label == WEEKLY and w.resets_at), None)
        if week is not None:
            weekly.append((item, week))
    if len(weekly) < 2:
        return None
    room = sum(100 - w.percent for _, w in weekly)
    per_second = 0.0
    for _, w in weekly:
        elapsed = WEEK_SECONDS - (w.resets_at - now).total_seconds()
        if elapsed >= MIN_ELAPSED_SECONDS:
            per_second += w.percent / elapsed
    reset = min(w.resets_at for _, w in weekly)
    to_reset = (reset - now).total_seconds()
    whole = 100 * len(weekly)
    segments = [(avatar_colour(i.account.number), (100 - w.percent) / whole) for i, w in weekly]
    count = f"{len(weekly)} accounts, {round(room)}% room left"
    if per_second <= 0:
        return Runway("Plenty of room this week", count, OK, segments, None)
    needed = per_second * to_reset
    per_day = f"using ~{round(per_second * 86400)}% a day"
    mark = min(needed / whole, 1.0)
    if needed <= room:
        return Runway(f"You will make it to the reset, {_when(reset, now, exact=True)}",
                      f"{count} · {per_day}", OK, segments, mark)
    out = now + timedelta(seconds=room / per_second)
    return Runway(f"Runs out {_when(out, now)}, before the reset {_when(reset, now, exact=True)}",
                  f"{count} · {per_day}", OUT, segments, mark)
