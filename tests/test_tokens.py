import json

import pytest
from conftest import SECRET_MARK, live_value

from smartswap import cli, paths, store, switch, tokens
from smartswap.store import AccountStore, StoreError

TOKEN = f"sk-ant-oat01-{SECRET_MARK}-setup"


def test_add_token_makes_its_own_account(claude_home, kc):
    switch.save_current(kc)
    result = tokens.add_token(kc, TOKEN + "\n", name="ci")
    account = result.account
    assert result.created and tokens.is_token_account(account.uuid) and account.name == "ci"
    assert account.email.endswith("@smart-swap.invalid")  # .invalid: reserved, never a real address
    saved = store.load_login(kc, account.uuid)
    assert saved["accessToken"] == TOKEN and saved["refreshToken"] == "" and saved["scopes"] == ["user:inference"]
    assert tokens.add_token(kc, TOKEN).created is False  # the same token is the same account


@pytest.mark.parametrize("text, message", [("sk-ant-api03-xyz", "API key"), ("hello", "sk-ant-oat")])
def test_add_token_rejects_other_text(kc, text, message):
    with pytest.raises(StoreError, match=message):
        tokens.add_token(kc, text)


def test_switch_to_a_token_account_and_back(claude_home, kc):
    switch.save_current(kc)
    token_account = tokens.add_token(kc, TOKEN).account
    switch.switch_to(kc, token_account.uuid)
    assert live_value(kc)["claudeAiOauth"]["accessToken"] == TOKEN
    assert "mcpOAuth" in live_value(kc)
    # Claude Code may drop the account details for such a login
    data = json.loads(paths.claude_json().read_text())
    del data["oauthAccount"]
    paths.claude_json().write_text(json.dumps(data))
    result = switch.switch_to(kc, "uuid-aaaa")
    assert result.outgoing.account.uuid == token_account.uuid
    assert json.loads(paths.claude_json().read_text())["oauthAccount"]["accountUuid"] == "uuid-aaaa"


def test_usage_says_it_cannot_be_read(claude_home, kc):
    from smartswap import usage

    switch.save_current(kc)
    account = tokens.add_token(kc, TOKEN).account
    with pytest.raises(usage.UsageError, match="setup-token"):
        usage.fetch_usage(store.load_login(kc, account.uuid))


def test_cli_reads_the_token_from_stdin_and_never_prints_it(claude_home, kc, capsys, monkeypatch):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(TOKEN + "\n"))
    code = cli.main(["add-token", "--name", "ci"])
    out, err = capsys.readouterr()
    assert code == 0 and "Added account" in out and SECRET_MARK not in out + err


def test_two_token_accounts_never_share_a_folder():
    from smartswap import desktop, runas

    first, second = "token-ab0000000000", "token-ab1111111111"  # same first 8 characters
    assert runas.folder_for(first) != runas.folder_for(second)
    assert runas._lease_file(first) != runas._lease_file(second)
    assert desktop.profile_for(first) != desktop.profile_for(second)
    assert runas.folder_for("1a2b3c4d-1111-2222-3333-444444444444").name == "1a2b3c4d"


def test_cli_refuses_the_token_as_an_argument(kc, capsys):
    with pytest.raises(SystemExit):
        cli.main(["add-token", TOKEN])
    assert AccountStore.load().accounts == []
