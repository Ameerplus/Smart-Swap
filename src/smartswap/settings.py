"""Smart-Swap's own settings.

They live in `settings.json` in the data folder, written atomically. A value
that is missing or out of range falls back to its default, so an older file
still loads.
"""

from dataclasses import asdict, dataclass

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

    @classmethod
    def load(cls) -> "Settings":
        data = read_json(paths.settings_file(), default={}) or {}
        settings = cls()
        for key in ("auto_switch", "show_name", "show_models"):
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
