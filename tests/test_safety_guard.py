"""The autouse guard in conftest.py must stop a test from reaching the real
Keychain, the real home folder or the network."""

import subprocess
import urllib.request
from pathlib import Path

import pytest
from conftest import REAL_HOME

from smartswap import keychain
from smartswap.keychain import MemoryKeychain, SecurityKeychain


def test_home_is_temporary():
    assert Path.home() != REAL_HOME


def test_real_security_tool_is_blocked():
    with pytest.raises(pytest.fail.Exception):
        SecurityKeychain().read("smartswap-guard-test-missing")
    with pytest.raises(pytest.fail.Exception):
        subprocess.run(["/usr/bin/security", "help"])


def test_network_is_blocked():
    with pytest.raises(pytest.fail.Exception):
        urllib.request.urlopen("https://example.com")


def test_command_keychain_is_fake():
    assert isinstance(keychain.default_keychain(), MemoryKeychain)
