"""Starting the menu bar app at login, with a LaunchAgent.

The agent runs the program inside Smart-Swap.app (see `app_bundle`). It does
not restart the app after Quit.
"""

import os
import plistlib
import subprocess
from pathlib import Path

from . import app_bundle, paths

LABEL = "com.ameerplus.smartswap.menubar"


def plist_path() -> Path:
    return paths.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def agent() -> dict:
    logs = paths.home() / "Library" / "Logs"
    return {
        "Label": LABEL,
        "ProgramArguments": [str(app_bundle.executable())],
        "RunAtLoad": True,
        "KeepAlive": False,
        "ProcessType": "Interactive",
        "StandardOutPath": str(logs / "Smart-Swap.log"),
        "StandardErrorPath": str(logs / "Smart-Swap.log"),
    }


def is_on() -> bool:
    return plist_path().exists()


def turn_on() -> None:
    """Start at login from now on. Takes effect at the next login."""
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(agent()))


def turn_off() -> None:
    plist_path().unlink(missing_ok=True)


def _domain() -> str:
    return f"gui/{os.getuid()}"


def is_loaded() -> bool:
    result = subprocess.run(["launchctl", "print", f"{_domain()}/{LABEL}"], capture_output=True, text=True)
    return result.returncode == 0


def start_now() -> bool:
    """Load the agent, which starts the app. False if launchd refused."""
    if is_loaded():
        subprocess.run(["launchctl", "kickstart", "-k", f"{_domain()}/{LABEL}"], capture_output=True, text=True)
        return True
    result = subprocess.run(["launchctl", "bootstrap", _domain(), str(plist_path())], capture_output=True, text=True)
    return result.returncode == 0


def stop_now() -> None:
    subprocess.run(["launchctl", "bootout", f"{_domain()}/{LABEL}"], capture_output=True, text=True)
