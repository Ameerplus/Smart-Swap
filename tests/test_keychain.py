import subprocess

import pytest

from smartswap.keychain import (
    STDIN_LINE_LIMIT,
    KeychainError,
    MemoryKeychain,
    SecurityKeychain,
    _decode_output,
)


class FakeSecurity:
    """Records `security` calls and answers them from a dictionary."""

    def __init__(self):
        self.calls = []
        self.items = {}

    def __call__(self, cmd, input=None, **kwargs):
        self.calls.append((cmd, input))
        args = cmd[1:]
        if args[0] == "-i":
            parts = input.strip().split(" ")
            hex_value = parts[parts.index("-X") + 1]
            acct = input.split('-a "')[1].split('"')[0]
            svc = input.split('-s "')[1].split('"')[0]
            self.items[(svc, acct)] = bytes.fromhex(hex_value).decode()
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if args[0] == "add-generic-password":
            svc, acct = args[args.index("-s") + 1], args[args.index("-a") + 1]
            self.items[(svc, acct)] = bytes.fromhex(args[args.index("-X") + 1]).decode()
            return subprocess.CompletedProcess(cmd, 0, "", "")
        svc = args[args.index("-s") + 1]
        acct = args[args.index("-a") + 1] if "-a" in args else None
        match = [(k, v) for k, v in self.items.items() if k[0] == svc and (acct is None or k[1] == acct)]
        if not match:
            return subprocess.CompletedProcess(cmd, 44, "", "not found")
        (found_svc, found_acct), value = match[0]
        if args[0] == "delete-generic-password":
            del self.items[(found_svc, found_acct)]
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if "-w" in args:
            return subprocess.CompletedProcess(cmd, 0, value + "\n", "")
        attrs = f'keychain: "x"\nattributes:\n    "acct"<blob>="{found_acct}"\n    "svce"<blob>="{found_svc}"\n'
        return subprocess.CompletedProcess(cmd, 0, attrs, "")


def test_small_write_goes_through_stdin_not_argv():
    fake = FakeSecurity()
    kc = SecurityKeychain(runner=fake)
    kc.write("Smart-Swap", "uuid-1", '{"accessToken":"SECRET"}')
    cmd, stdin = fake.calls[0]
    assert cmd == ["security", "-i"]
    assert "SECRET" not in " ".join(cmd)
    assert "SECRET" not in stdin  # hex-encoded
    assert kc.read("Smart-Swap", "uuid-1") == '{"accessToken":"SECRET"}'


def test_large_write_falls_back_to_hex_argument():
    fake = FakeSecurity()
    kc = SecurityKeychain(runner=fake)
    value = "x" * STDIN_LINE_LIMIT
    kc.write("Claude Code-credentials", "macuser", value)
    cmd, stdin = fake.calls[0]
    assert cmd[1] == "add-generic-password" and "-X" in cmd and stdin is None
    assert kc.read("Claude Code-credentials") == value


def test_read_missing_returns_none_and_delete_reports_absence():
    kc = SecurityKeychain(runner=FakeSecurity())
    assert kc.read("nothing") is None
    assert kc.account_of("nothing") is None
    assert kc.delete("nothing", "a") is False


def test_account_of_reads_attribute():
    fake = FakeSecurity()
    fake.items[("Claude Code-credentials", "macuser")] = "{}"
    assert SecurityKeychain(runner=fake).account_of("Claude Code-credentials") == "macuser"


def test_other_failures_raise_without_value():
    def failing(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 51, "", "user interaction not allowed")

    kc = SecurityKeychain(runner=failing)
    with pytest.raises(KeychainError):
        kc.read("svc")
    with pytest.raises(KeychainError):
        kc.write("svc", "a", "secret-value")


def test_stdin_write_reporting_error_on_stderr_fails():
    def noisy(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, "", 'security: unknown command "abc"')

    with pytest.raises(KeychainError) as info:
        SecurityKeychain(runner=noisy).write("svc", "a", "secret-value")
    assert "secret-value" not in str(info.value)


def test_names_with_quotes_are_refused():
    with pytest.raises(KeychainError):
        SecurityKeychain(runner=FakeSecurity()).write('bad"name', "a", "v")


def test_hex_output_is_decoded_only_when_not_plain_text():
    text = '{"a":"x\ny"}'
    assert _decode_output(text.encode().hex() + "\n") == text
    assert _decode_output("abcd\n") == "abcd"
    assert _decode_output('{"plain":1}\n') == '{"plain":1}'


def test_memory_keychain_round_trip():
    kc = MemoryKeychain()
    kc.write("s", "a", "v")
    assert kc.read("s") == "v" and kc.read("s", "a") == "v" and kc.read("s", "b") is None
    assert kc.account_of("s") == "a"
    assert kc.delete("s", "a") is True and kc.read("s") is None


def test_timeout_error_does_not_carry_the_secret():
    def slow(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 20)

    value = "S" * STDIN_LINE_LIMIT
    with pytest.raises(KeychainError) as info:
        SecurityKeychain(runner=slow).write("Claude Code-credentials", "macuser", value)
    error = info.value
    assert value.encode().hex() not in str(error)
    assert error.__cause__ is None and error.__suppress_context__
