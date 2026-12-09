import plistlib
import sys

from smartswap import login_item, paths


def test_on_and_off_in_the_test_home():
    assert not login_item.is_on()
    login_item.turn_on()
    assert login_item.is_on()
    assert str(login_item.plist_path()).startswith(str(paths.home()))
    data = plistlib.loads(login_item.plist_path().read_bytes())
    assert data["Label"] == "com.ameerplus.smartswap.menubar"
    assert data["ProgramArguments"] == [sys.executable, "-m", "smartswap.cli", "menubar", "run"]
    assert data["RunAtLoad"] is True and data["KeepAlive"] is False
    login_item.turn_off()
    assert not login_item.is_on()
    login_item.turn_off()
