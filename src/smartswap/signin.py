"""Signing in to another account without touching the active login.

Claude Code 2.1.332 keeps a login made with `CLAUDE_CONFIG_DIR` set in its own
Keychain item, `Claude Code-credentials-<first 8 hex of sha256(folder)>`, and
writes `oauthAccount` to `<folder>/.claude.json` (SPEC.md, "Signing in to
another account"). So Smart-Swap runs `claude auth login` with a fresh,
private folder, copies the new login into its own storage, then deletes the
temporary Keychain item and folder. The active login is never read or written.
"""

import json
import os
import pty
import re
import select
import shutil
import subprocess
import time
import uuid as uuidlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import claude_login, paths, switch
from .claude_login import LoginError, service_for
from .keychain import Keychain

Runner = Callable[..., subprocess.CompletedProcess]

QUIET_TIMEOUT_SECONDS = 10 * 60
_URL = re.compile(rb"https://[^\s\x1b\x07]+")


def quiet_runner(command: list[str], env: dict, timeout: float = QUIET_TIMEOUT_SECONDS, opener=None) -> subprocess.CompletedProcess:
    """Run Claude Code's sign-in with no window: give it a terminal of its own
    that nobody types into. It opens the browser itself; if it says the
    browser did not open, open the sign-in link it shows. Stops after `timeout`."""
    master, slave = pty.openpty()
    try:
        proc = subprocess.Popen(command, env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    finally:
        os.close(slave)
    seen = bytearray()
    opened = False
    deadline = time.monotonic() + timeout
    try:
        while proc.poll() is None and time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.5)
            if not ready:
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break
            seen += chunk
            if not opened and b"Browser didn't open" in seen:
                match = _URL.search(bytes(seen[seen.find(b"Browser didn't open"):]))
                if match:
                    (opener or (lambda url: subprocess.run(["open", url], capture_output=True)))(match.group().decode())
                    opened = True
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
    finally:
        os.close(master)
    return subprocess.CompletedProcess(command, proc.returncode if proc.returncode is not None else 1)


def login_command(email: str | None, sso: bool) -> list[str]:
    command = ["claude", "auth", "login"]
    if email:
        command += ["--email", email]
    if sso:
        command.append("--sso")
    return command


def _read_new_login(keychain: Keychain, folder: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = keychain.read(service_for(folder))
    if raw is None:
        file = folder / ".credentials.json"  # used when the Keychain is not available
        raw = file.read_text(encoding="utf-8") if file.exists() else None
    if raw is None:
        raise LoginError("The sign-in did not finish, so no account was added.")
    oauth = json.loads(raw).get(claude_login.OAUTH_KEY)
    try:
        block = json.loads((folder / ".claude.json").read_text(encoding="utf-8")).get(claude_login.ACCOUNT_KEY)
    except (FileNotFoundError, ValueError):
        block = None
    if not isinstance(oauth, dict) or not isinstance(block, dict) or not block.get("accountUuid"):
        raise LoginError("The sign-in finished, but Claude Code did not record which account it was.")
    return block, oauth


def sign_in(
    keychain: Keychain, email: str | None = None, sso: bool = False, name: str | None = None, run: Runner = subprocess.run
) -> switch.SaveResult:
    """Run Claude Code's sign-in in this terminal and save the account it signs in to."""
    folder = paths.ensure_data_dir() / f"sign-in-{uuidlib.uuid4().hex[:8]}"
    folder.mkdir(mode=0o700)
    service = service_for(folder)
    try:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(folder)}
        try:
            result = run(login_command(email, sso), env=env)
        except FileNotFoundError:
            raise LoginError("Claude Code's `claude` command was not found. Install Claude Code first.") from None
        if result.returncode != 0:
            raise LoginError("The sign-in was stopped or failed, so no account was added.")
        block, oauth = _read_new_login(keychain, folder)
        return switch.add_login(keychain, block, oauth, name)
    finally:
        account = keychain.account_of(service)
        if account is not None:
            keychain.delete(service, account)
        shutil.rmtree(folder, ignore_errors=True)
