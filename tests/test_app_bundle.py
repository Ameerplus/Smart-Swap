import os
import plistlib

from smartswap import app_bundle


def test_build_writes_a_complete_bundle(tmp_path):
    app = app_bundle.build(tmp_path / "Smart-Swap.app", python="/opt/py/bin/python3")
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == "com.ameerplus.smartswap"
    assert info["LSUIElement"] is True and info["CFBundleExecutable"] == "Smart-Swap"
    program = app_bundle.executable(app)
    assert program.read_text() == '#!/bin/sh\nexec "/opt/py/bin/python3" -m smartswap.cli menubar run\n'
    assert os.access(program, os.X_OK)
    assert (app / "Contents" / "Resources" / "AppIcon.icns").stat().st_size > 1000


def test_build_replaces_an_older_copy(tmp_path):
    app = tmp_path / "Smart-Swap.app"
    app_bundle.build(app, python="/old/python")
    (app / "Contents" / "stray.txt").write_text("old")
    app_bundle.build(app, python="/new/python")
    assert not (app / "Contents" / "stray.txt").exists()
    assert "/new/python" in app_bundle.executable(app).read_text()
