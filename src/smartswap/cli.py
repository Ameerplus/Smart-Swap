"""The `smartswap` terminal command.

Each subcommand is a small function that returns an exit code. Expected
problems (no such account, not signed in, no network) are raised as the
module's own exceptions and printed as one plain line on stderr.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime, timezone

from . import choose, claude_login, display, keychain, overview, switch
from .claude_login import LoginError
from .keychain import KeychainError
from .lock import LockTimeout
from .settings import Settings, SettingsError, parse_limit
from .store import AccountStore, StoreError
from .switch import SwitchResult
from .usage import UsageError

EXPECTED_ERRORS = (LoginError, StoreError, KeychainError, LockTimeout, SettingsError, UsageError)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ask(prompt: str) -> bool:
    try:
        return input(prompt).strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _report_switch(result: SwitchResult) -> None:
    if result.already_active:
        print(f"Already using account {result.target.label}.")
        return
    if result.outgoing is not None and result.outgoing.created:
        print(f"Saved the previous login as account {result.outgoing.account.label} first.")
    print(f"Switched to account {result.target.label}.")


def cmd_status(args: argparse.Namespace) -> int:
    kc = keychain.default_keychain()
    block = claude_login.read_oauth_account()
    if claude_login.read_live_login(kc) is None or block is None:
        print("Claude Code is not signed in. Run `claude` and sign in.")
        return 1
    account = AccountStore.load().by_uuid(block.get("accountUuid"))
    if account is None:
        print(f"Active: {block.get('emailAddress') or 'unknown account'} (not saved yet; run `smartswap save`)")
    else:
        print(display.account_heading(account, active=True))
    usage, error = overview.live_usage(kc)
    for line in display.usage_lines(usage, error, _now()):
        print(line)
    return 0


def cmd_accounts(args: argparse.Namespace) -> int:
    accounts = AccountStore.load().accounts
    if not accounts:
        print("No saved accounts yet. Sign in with Claude Code, then run `smartswap save`.")
        return 0
    now = _now()
    for index, item in enumerate(overview.collect(keychain.default_keychain(), accounts)):
        if index:
            print()
        for line in display.account_block(item, now):
            print(line)
    return 0


def cmd_save(args: argparse.Namespace) -> int:
    result = switch.save_current(keychain.default_keychain(), args.name)
    verb = "Saved" if result.created else "Updated"
    print(f"{verb} account {result.account.label}.")
    return 0


def cmd_login(args: argparse.Namespace) -> int:
    from . import signin

    print("Signing in with Claude Code. The account Claude Code is using now stays as it is.")
    result = signin.sign_in(keychain.default_keychain(), args.email, args.sso, args.name)
    verb = "Added" if result.created else "Updated"
    print(f"{verb} account {result.account.label}. Switch to it with `smartswap use {result.account.number}`.")
    return 0


def cmd_use(args: argparse.Namespace) -> int:
    target = AccountStore.load().find(args.account)
    _report_switch(switch.switch_to(keychain.default_keychain(), target.uuid))
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    target = choose.next_account(AccountStore.load().accounts, overview.active_uuid())
    if target is None:
        print("There is no other saved account. Sign in to another one and run `smartswap save`.")
        return 1
    _report_switch(switch.switch_to(keychain.default_keychain(), target.uuid))
    return 0


def cmd_best(args: argparse.Namespace) -> int:
    kc = keychain.default_keychain()
    accounts = AccountStore.load().accounts
    gathered = overview.collect(kc, accounts)
    target = choose.best_account([(item.account, item.usage) for item in gathered], _now())
    if target is None:
        print("Could not read usage for any saved account. Run `smartswap accounts` to see why.")
        return 1
    if target.uuid == overview.active_uuid():
        print(f"Already on the account with the most room left: {target.label}.")
        unknown = sum(1 for item in gathered if item.usage is None)
        if unknown:
            print(f"Usage could not be read for {unknown} other account(s). Run `smartswap accounts` to see why.")
        return 0
    _report_switch(switch.switch_to(kc, target.uuid))
    return 0


def cmd_name(args: argparse.Namespace) -> int:
    account = switch.rename(args.account, args.name)
    print(f"Account {account.number} is now called {account.name!r}.")
    return 0


def cmd_forget(args: argparse.Namespace) -> int:
    account = AccountStore.load().find(args.account)
    question = (
        f"Remove account {account.label} from Smart-Swap? "
        "Claude Code's own login is not changed. [y/N] "
    )
    if not args.yes and not _ask(question):
        print("Nothing removed.")
        return 1
    switch.forget(keychain.default_keychain(), account.uuid)
    print(f"Removed account {account.label}.")
    return 0


def cmd_auto(args: argparse.Namespace) -> int:
    settings = Settings.load()
    if args.state in ("on", "off"):
        settings.auto_switch = args.state == "on"
        settings.save()
    state = "on" if settings.auto_switch else "off"
    print(f"Auto-switch is {state}. Limit: {settings.limit}%.")
    return 0


def cmd_limit(args: argparse.Namespace) -> int:
    settings = Settings.load()
    settings.limit = parse_limit(args.percent)
    settings.save()
    print(f"Auto-switch limit set to {settings.limit}%.")
    return 0


def cmd_menubar(args: argparse.Namespace) -> int:
    if args.action == "run":
        from . import menubar  # AppKit loads only here, never for other commands

        return menubar.run()
    from . import app_bundle, login_item

    if args.action == "start":
        app = app_bundle.build()
        login_item.turn_on()
        if not login_item.start_now():
            print(f"Installed {app}, but macOS did not start it. Open Smart-Swap from Applications.")
            return 1
        print(f"Smart-Swap is in the menu bar now and starts at login. App: {app}")
        return 0
    if args.action == "stop":
        login_item.stop_now()
        login_item.turn_off()
        print("Smart-Swap's menu bar app is stopped and no longer starts at login.")
        return 0
    running = login_item.is_loaded()
    at_login = "starts at login" if login_item.is_on() else "does not start at login"
    print(f"Menu bar app: {'running' if running else 'not running'}, {at_login}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="smartswap", description="Switch Claude Code between saved Claude accounts.")
    parser.set_defaults(func=cmd_status)
    sub = parser.add_subparsers(title="commands", metavar="<command>")

    sub.add_parser("accounts", help="list saved accounts with usage").set_defaults(func=cmd_accounts)

    p = sub.add_parser("save", help="save the account Claude Code is signed in to")
    p.add_argument("name", nargs="?", help="a short name for it")
    p.set_defaults(func=cmd_save)

    p = sub.add_parser("login", help="sign in to another account and save it; the active one stays")
    p.add_argument("--email", help="the address to fill in on the sign-in page")
    p.add_argument("--sso", action="store_true", help="sign in with SSO")
    p.add_argument("--name", help="a short name for it")
    p.set_defaults(func=cmd_login)

    p = sub.add_parser("use", help="switch to an account")
    p.add_argument("account", help="account number or name")
    p.set_defaults(func=cmd_use)

    sub.add_parser("next", help="switch to the next saved account").set_defaults(func=cmd_next)
    sub.add_parser("best", help="switch to the account with the most room left").set_defaults(func=cmd_best)

    p = sub.add_parser("name", help="give an account a short name")
    p.add_argument("account", help="account number")
    p.add_argument("name", help="the new name")
    p.set_defaults(func=cmd_name)

    p = sub.add_parser("forget", help="remove a saved account (asks first)")
    p.add_argument("account", help="account number or name")
    p.add_argument("--yes", "-y", action="store_true", help="do not ask")
    p.set_defaults(func=cmd_forget)

    p = sub.add_parser("auto", help="turn auto-switch on or off, or show it")
    p.add_argument("state", nargs="?", choices=["on", "off", "status"], default="status")
    p.set_defaults(func=cmd_auto)

    p = sub.add_parser("limit", help="set the auto-switch limit")
    p.add_argument("percent", help="a whole number from 1 to 100")
    p.set_defaults(func=cmd_limit)

    p = sub.add_parser("menubar", help="run the menu bar app, now and at login")
    p.add_argument("action", choices=["start", "stop", "status", "run"])
    p.set_defaults(func=cmd_menubar)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except EXPECTED_ERRORS as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
