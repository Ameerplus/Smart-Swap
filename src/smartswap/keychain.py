"""Generic-password items in the macOS Keychain.

`SecurityKeychain` talks to the Keychain through the `security` command-line
tool. `MemoryKeychain` keeps items in a dictionary; tests use it so they never
reach the real Keychain.

Secrets never go on the command line when they fit on stdin. A write is sent
as one line to `security -i` with the value hex-encoded, as Claude Code
2.1.332 does. `security -i` accepts lines of at most 4096 characters
(measured on a scratch keychain, see SPEC.md), so a longer write falls back to
`add-generic-password -X <hex>` as an argument, which is also what Claude Code
does. macOS shows a process's arguments only to the same user and to root.
"""

import re
import subprocess
from collections.abc import Callable
from typing import Protocol

# Longest command line `security -i` accepts, newline excluded.
STDIN_LINE_LIMIT = 4096

NOT_FOUND_EXIT = 44
TIMEOUT_SECONDS = 20

_HEX = re.compile(r"[0-9a-fA-F]+")


class KeychainError(Exception):
    """The `security` tool failed for a reason other than a missing item."""


class Keychain(Protocol):
    def read(self, service: str, account: str | None = None) -> str | None:
        """Return the item's value, or None if there is no such item."""

    def account_of(self, service: str) -> str | None:
        """Return the account attribute of the first item with `service`."""

    def write(self, service: str, account: str, value: str) -> None:
        """Create the item, or replace its value if it exists."""

    def delete(self, service: str, account: str) -> bool:
        """Remove the item. Return False if it did not exist."""


Runner = Callable[..., subprocess.CompletedProcess]


def _quote(text: str) -> str:
    """Quote an argument for a `security -i` command line."""
    if '"' in text or "\\" in text or "\n" in text:
        raise KeychainError("A Keychain name contains a character Smart-Swap cannot pass on.")
    return f'"{text}"'


def _decode_output(out: str) -> str:
    """`security -w` prints a value that is not plain printable ASCII as hex.

    A hex string that decodes to plain printable ASCII is left alone, because
    `security` would have printed such a value as it is.
    """
    value = out[:-1] if out.endswith("\n") else out
    if value and len(value) % 2 == 0 and _HEX.fullmatch(value):
        try:
            decoded = bytes.fromhex(value).decode("utf-8")
        except UnicodeDecodeError:
            return value
        if any(not (" " <= ch <= "~") for ch in decoded):
            return decoded
    return value


class SecurityKeychain:
    """The login keychain, through `/usr/bin/security`."""

    def __init__(self, runner: Runner | None = None, keychain_path: str | None = None):
        self._runner = runner
        self._keychain_path = keychain_path

    def _run(self, args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
        """Run `security`. A failure to start or a timeout becomes a KeychainError
        without the command text, because the command may hold a secret."""
        runner = self._runner or subprocess.run
        try:
            return runner(
                ["security", *args],
                input=stdin,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            raise KeychainError(
                "The Keychain did not answer in time. If macOS is asking for permission, answer it and try again."
            ) from None
        except OSError:
            raise KeychainError("Could not run the macOS `security` tool.") from None

    def _target(self) -> list[str]:
        return [self._keychain_path] if self._keychain_path else []

    def read(self, service: str, account: str | None = None) -> str | None:
        args = ["find-generic-password", "-s", service]
        if account is not None:
            args += ["-a", account]
        result = self._run([*args, "-w", *self._target()])
        if result.returncode == NOT_FOUND_EXIT:
            return None
        if result.returncode != 0:
            raise KeychainError(f"Could not read the Keychain item {service!r} (security exit {result.returncode}).")
        return _decode_output(result.stdout)

    def account_of(self, service: str) -> str | None:
        result = self._run(["find-generic-password", "-s", service, *self._target()])
        if result.returncode == NOT_FOUND_EXIT:
            return None
        if result.returncode != 0:
            raise KeychainError(f"Could not read the Keychain item {service!r} (security exit {result.returncode}).")
        match = re.search(r'"acct"<blob>="(.*)"\s*$', result.stdout, re.MULTILINE)
        return match.group(1) if match else None

    def write(self, service: str, account: str, value: str) -> None:
        hex_value = value.encode("utf-8").hex()
        target = f" {_quote(self._keychain_path)}" if self._keychain_path else ""
        line = f"add-generic-password -U -a {_quote(account)} -s {_quote(service)} -X {hex_value}{target}"
        if len(line) <= STDIN_LINE_LIMIT:
            result = self._run(["-i"], stdin=line + "\n")
            failed = result.returncode != 0 or bool(result.stderr.strip())
        else:
            result = self._run(
                ["add-generic-password", "-U", "-a", account, "-s", service, "-X", hex_value, *self._target()]
            )
            failed = result.returncode != 0
        if failed:
            raise KeychainError(f"Could not write the Keychain item {service!r} (security exit {result.returncode}).")

    def delete(self, service: str, account: str) -> bool:
        result = self._run(["delete-generic-password", "-s", service, "-a", account, *self._target()])
        if result.returncode == NOT_FOUND_EXIT:
            return False
        if result.returncode != 0:
            raise KeychainError(f"Could not remove the Keychain item {service!r} (security exit {result.returncode}).")
        return True


class MemoryKeychain:
    """An in-memory Keychain for tests. Items are keyed by (service, account)."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}
        self.fail_writes_to: set[str] = set()

    def read(self, service: str, account: str | None = None) -> str | None:
        for (svc, acct), value in self.items.items():
            if svc == service and (account is None or acct == account):
                return value
        return None

    def account_of(self, service: str) -> str | None:
        for svc, acct in self.items:
            if svc == service:
                return acct
        return None

    def write(self, service: str, account: str, value: str) -> None:
        if service in self.fail_writes_to:
            raise KeychainError(f"Could not write the Keychain item {service!r}.")
        self.items[(service, account)] = value

    def delete(self, service: str, account: str) -> bool:
        return self.items.pop((service, account), None) is not None


def default_keychain() -> Keychain:
    """The Keychain the command uses. Tests replace this function."""
    return SecurityKeychain()
