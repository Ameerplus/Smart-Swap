"""Smart-Swap's own settings.

They live in `settings.json` in the data folder, written atomically. A value
that is missing or out of range falls back to its default, so an older file
still loads.
"""

from dataclasses import asdict, dataclass, field

from . import paths
from .files import read_json, write_json_atomic

DEFAULT_LIMIT = 90

# What the menu bar title shows (SPEC.md, "The menu the user uses today").
TITLE_NONE = "none"
TITLE_SESSION = "session"
TITLE_WEEKLY = "weekly"
TITLE_BOTH = "both"
TITLE_MODES = (TITLE_NONE, TITLE_SESSION, TITLE_WEEKLY, TITLE_BOTH)

REFRESH_CHOICES = (30, 60, 300)

# How the menu shows accounts (the three designs in the menu options canvas).
STYLE_CARDS = "cards"
STYLE_COMPACT = "compact"
STYLE_RINGS = "rings"
MENU_STYLES = (STYLE_CARDS, STYLE_COMPACT, STYLE_RINGS)

LIMIT_CHOICES = (80, 90, 95, 98)

# Sound alerts (alerts.py). Off until the person turns them on.
ALERT_EVENTS = ("level", "switched", "available", "login", "all_full", "waiting")
ALERT_LEVEL_CHOICES = (50, 70, 80, 90, 95)
ALERT_VOLUME_CHOICES = (25, 50, 75, 100)
ALERT_SCOPES = ("active", "all")
QUIET_CHOICES = ("", "22:00-08:00", "23:00-07:00", "00:00-07:00")
SPEAK = "Speak"


class SettingsError(Exception):
    """A setting value is out of range."""


@dataclass
class Settings:
    auto_switch: bool = False
    limit: int = DEFAULT_LIMIT
    show_name: bool = False
    title_mode: str = TITLE_BOTH
    show_models: bool = True
    refresh_seconds: int = 60
    menu_style: str = STYLE_CARDS
    alerts_on: bool = False
    alert_events: list[str] = field(default_factory=lambda: list(ALERT_EVENTS))
    alert_levels: list[int] = field(default_factory=lambda: [70, 90])
    alert_sound: str = "Glass"
    alert_volume: int = 75
    alert_scope: str = "active"
    quiet_hours: str = ""
    # Switch as soon as Claude Code says the active account hit a limit.
    catch_limits: bool = True
    # A ring around the menu bar icon that fills with the highest figure.
    show_ring: bool = True

    @classmethod
    def load(cls) -> "Settings":
        data = read_json(paths.settings_file(), default={}) or {}
        settings = cls()
        for key in ("auto_switch", "catch_limits", "show_ring", "show_name", "show_models"):
            if isinstance(data.get(key), bool):
                setattr(settings, key, data[key])
        if isinstance(data.get("limit"), int) and 1 <= data["limit"] <= 100:
            settings.limit = data["limit"]
        if data.get("title_mode") in TITLE_MODES:
            settings.title_mode = data["title_mode"]
        if data.get("refresh_seconds") in REFRESH_CHOICES:
            settings.refresh_seconds = data["refresh_seconds"]
        if data.get("menu_style") in MENU_STYLES:
            settings.menu_style = data["menu_style"]
        if isinstance(data.get("alerts_on"), bool):
            settings.alerts_on = data["alerts_on"]
        if isinstance(data.get("alert_events"), list):
            settings.alert_events = [e for e in ALERT_EVENTS if e in data["alert_events"]]
        if isinstance(data.get("alert_levels"), list):
            levels = sorted({v for v in data["alert_levels"] if isinstance(v, int) and 1 <= v <= 100})
            settings.alert_levels = levels
        if isinstance(data.get("alert_sound"), str) and data["alert_sound"].strip():
            settings.alert_sound = data["alert_sound"]
        if isinstance(data.get("alert_volume"), int) and 0 <= data["alert_volume"] <= 100:
            settings.alert_volume = data["alert_volume"]
        if data.get("alert_scope") in ALERT_SCOPES:
            settings.alert_scope = data["alert_scope"]
        if isinstance(data.get("quiet_hours"), str) and (data["quiet_hours"] == "" or parse_quiet(data["quiet_hours"])):
            settings.quiet_hours = data["quiet_hours"]
        return settings

    def save(self) -> None:
        paths.ensure_data_dir()
        write_json_atomic(paths.settings_file(), asdict(self))


def parse_limit(text: str) -> int:
    """Accept `85` or `85%`. The limit must be a whole number from 1 to 100."""
    cleaned = text.strip().rstrip("%").strip()
    if not cleaned.isdigit() or not 1 <= int(cleaned) <= 100:
        raise SettingsError("The limit must be a whole number from 1 to 100, for example `smartswap limit 90`.")
    return int(cleaned)


def parse_quiet(text: str) -> tuple[int, int] | None:
    """`22:00-08:00` as minutes after midnight (1320, 480), or None."""
    try:
        start, end = (part.strip() for part in text.split("-"))
        minutes = []
        for part in (start, end):
            hours, mins = part.split(":")
            if not (0 <= int(hours) < 24 and 0 <= int(mins) < 60):
                return None
            minutes.append(int(hours) * 60 + int(mins))
        return minutes[0], minutes[1]
    except (ValueError, AttributeError):
        return None
