"""Smart-Swap's own settings: whether auto-switch is on, and its limit.

They live in `settings.json` in the data folder, written atomically.
"""

from dataclasses import asdict, dataclass

from . import paths
from .files import read_json, write_json_atomic

DEFAULT_LIMIT = 90


class SettingsError(Exception):
    """A setting value is out of range."""


@dataclass
class Settings:
    auto_switch: bool = False
    limit: int = DEFAULT_LIMIT

    @classmethod
    def load(cls) -> "Settings":
        data = read_json(paths.settings_file(), default={}) or {}
        settings = cls()
        if isinstance(data.get("auto_switch"), bool):
            settings.auto_switch = data["auto_switch"]
        if isinstance(data.get("limit"), int) and 1 <= data["limit"] <= 100:
            settings.limit = data["limit"]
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
