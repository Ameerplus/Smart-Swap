"""Where Smart-Swap and Claude Code keep their files.

Every path is worked out when it is asked for, from the current home folder,
so a test that points HOME at a temporary folder moves all of them with it.
"""

from pathlib import Path

DATA_DIR_NAME = "Smart-Swap"


def home() -> Path:
    return Path.home()


def claude_json() -> Path:
    """Claude Code's settings file, which holds `oauthAccount`."""
    return home() / ".claude.json"


def claude_projects() -> Path:
    """Where Claude Code writes each session's messages, one file per session."""
    return home() / ".claude" / "projects"


def data_dir() -> Path:
    return home() / "Library" / "Application Support" / DATA_DIR_NAME


def accounts_file() -> Path:
    return data_dir() / "accounts.json"


def settings_file() -> Path:
    return data_dir() / "settings.json"


def lock_file() -> Path:
    return data_dir() / "switch.lock"


def ensure_data_dir() -> Path:
    """Create the data folder, readable only by this user."""
    path = data_dir()
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)
    return path
