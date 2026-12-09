"""The Smart-Swap.app bundle in /Applications.

It is a small wrapper: its program starts the menu bar app with the Python
that built it, so the app, the terminal command and the login item all use
the same installed copy of Smart-Swap. Building it again replaces it.
"""

import plistlib
import shutil
import sys
from pathlib import Path

from . import __version__

APP_PATH = Path("/Applications/Smart-Swap.app")
BUNDLE_ID = "com.ameerplus.smartswap"
EXECUTABLE = "Smart-Swap"
ICON = Path(__file__).with_name("AppIcon.icns")


def executable(app: Path | None = None) -> Path:
    return (app or APP_PATH) / "Contents" / "MacOS" / EXECUTABLE


def info() -> dict:
    return {
        "CFBundleName": "Smart-Swap",
        "CFBundleDisplayName": "Smart-Swap",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleExecutable": EXECUTABLE,
        "CFBundleIconFile": "AppIcon",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": __version__,
        "CFBundleVersion": __version__,
        "LSUIElement": True,
        "LSMinimumSystemVersion": "13.0",
    }


def launcher(python: str) -> str:
    return f'#!/bin/sh\nexec "{python}" -m smartswap.cli menubar run\n'


def build(app: Path | None = None, python: str | None = None) -> Path:
    """Write the bundle, replacing any older copy. Returns its path."""
    app = app or APP_PATH
    contents = app / "Contents"
    if app.exists():
        shutil.rmtree(app)
    (contents / "MacOS").mkdir(parents=True)
    (contents / "Resources").mkdir()
    (contents / "Info.plist").write_bytes(plistlib.dumps(info()))
    shutil.copyfile(ICON, contents / "Resources" / "AppIcon.icns")
    program = executable(app)
    program.write_text(launcher(python or sys.executable))
    program.chmod(0o755)
    return app
