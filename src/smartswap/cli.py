"""The `smartswap` terminal command.

Each subcommand is a small function that returns an exit code. Expected
problems (no such account, not signed in, no network) are raised as the
module's own exceptions and printed as one plain line on stderr.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import datetime, timezone

from . import choose, claude_login, display, keychain, overview, switch
from .claude_login import LoginError
from .keychain import KeychainError
from .lock import LockTimeout
from .settings import Settings, SettingsError, parse_limit
from .store import Account, AccountStore, StoreError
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
    if args.json:
        usage, error = overview.live_usage(kc)
        item = overview.AccountUsage(account or Account(0, block.get("accountUuid", ""), block.get("emailAddress", "")), True, usage, error)
        print(json.dumps({**display.account_data(item, _now()), "saved": account is not None}, indent=2))
        return 0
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
    if args.json:
        now = _now()
        items = overview.collect(keychain.default_keychain(), accounts) if accounts else []
        print(json.dumps([display.account_data(item, now) for item in items], indent=2))
        return 0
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


def cmd_add_token(args: argparse.Namespace) -> int:
    import getpass

    from . import tokens

    # Never an argument: that would put the token in the shell history.
    if sys.stdin.isatty():
        token = getpass.getpass("Paste the token from `claude setup-token` (it stays hidden): ")
    else:
        token = sys.stdin.readline()
    result = tokens.add_token(keychain.default_keychain(), token, args.email, args.name)
    verb = "Added" if result.created else "Updated"
    print(f"{verb} account {result.account.label}. Usage cannot be read for setup-token accounts.")
    return 0


def cmd_use(args: argparse.Namespace) -> int:
    target = AccountStore.load().find(args.account)
    _report_switch(switch.switch_to(keychain.default_keychain(), target.uuid, "you chose it"))
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    target = choose.next_account(overview.switchable(AccountStore.load().accounts), overview.active_uuid())
    if target is None:
        print("There is no other saved account. Sign in to another one and run `smartswap save`.")
        return 1
    _report_switch(switch.switch_to(keychain.default_keychain(), target.uuid, "next account"))
    return 0


def cmd_best(args: argparse.Namespace) -> int:
    kc = keychain.default_keychain()
    accounts = AccountStore.load().accounts
    gathered = overview.collect(kc, accounts)
    choice = choose.best_choice(overview.candidates(gathered), _now())
    if choice is None:
        print("Could not read usage for any saved account. Run `smartswap accounts` to see why.")
        return 1
    target = choice.target
    if target.uuid == overview.active_uuid():
        print(f"Already on the best account: {target.label} ({choice.reason}).")
        unknown = sum(1 for item in gathered if item.usage is None)
        if unknown:
            print(f"Usage could not be read for {unknown} other account(s). Run `smartswap accounts` to see why.")
        return 0
    _report_switch(switch.switch_to(kc, target.uuid, choice.reason))
    return 0


def cmd_name(args: argparse.Namespace) -> int:
    account = switch.rename(args.account, args.name)
    print(f"Account {account.number} is now called {account.name!r}.")
    return 0


def cmd_forget(args: argparse.Namespace) -> int:
    account = AccountStore.load().find(args.account)
    question = (
        f"Forget account {account.label}? Smart-Swap deletes everything it kept for it. "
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
    values = args.values
    if not values and not args.unset:
        print(f"Global limit: {settings.limit}%.")
        for account in AccountStore.load().accounts:
            if account.limit is not None:
                print(f"  {account.label}: {account.limit}%")
        return 0
    if args.unset:
        if len(values) != 1:
            raise SettingsError("Use `smartswap limit <account> --unset`.")
        account = switch.change_account(values[0], lambda a: setattr(a, "limit", None))
        print(f"Account {account.label} now uses the global limit ({settings.limit}%).")
        return 0
    if len(values) == 1:
        settings.limit = parse_limit(values[0])
        settings.save()
        print(f"Auto-switch limit set to {settings.limit}%.")
        return 0
    if len(values) == 2:
        percent = parse_limit(values[1])
        account = switch.change_account(values[0], lambda a: setattr(a, "limit", percent))
        print(f"Account {account.label} now switches away at {percent}%.")
        return 0
    raise SettingsError("Use `smartswap limit <percent>` or `smartswap limit <account> <percent>`.")


def cmd_priority(args: argparse.Namespace) -> int:
    if args.account is None:
        for account in AccountStore.load().accounts:
            print(f"  {account.label}: {account.priority}")
        return 0
    if args.tier is None:
        raise SettingsError("Use `smartswap priority <account> <whole number>`. Higher goes first; the default is 0.")
    try:
        tier = int(args.tier)
    except ValueError:
        raise SettingsError("A priority is a whole number, for example 1 or -1. Higher goes first.") from None
    account = switch.change_account(args.account, lambda a: setattr(a, "priority", tier))
    print(f"Account {account.label} now has priority {tier}.")
    return 0


def cmd_enable(args: argparse.Namespace) -> int:
    disable = args.command == "disable"
    account = switch.change_account(args.account, lambda a: setattr(a, "disabled", disable))
    if disable:
        print(f"Account {account.label} is disabled. Next, best and auto-switch skip it.")
    else:
        print(f"Account {account.label} is enabled.")
    return 0


def cmd_swap(args: argparse.Namespace) -> int:
    target = AccountStore.load().find(args.second)
    first, second = switch.renumber(args.first, target.number)
    if second is None:
        print("That is the same account. Nothing changed.")
    else:
        print(f"Swapped: {first.label} and {second.label}.")
    return 0


def cmd_move(args: argparse.Namespace) -> int:
    try:
        number = int(args.number)
    except ValueError:
        raise StoreError("An account number is a whole number, for example 3.") from None
    account, other = switch.renumber(args.account, number)
    print(f"Account {account.label}." + (f" Account {other.label} took its old number." if other else ""))
    return 0


def cmd_available(args: argparse.Namespace) -> int:
    kc = keychain.default_keychain()
    gathered = overview.collect(kc, AccountStore.load().accounts)
    candidates = overview.candidates(gathered)
    target = choose.next_available(candidates, overview.active_uuid(), Settings.load().limit, _now())
    if target is None:
        print("No other enabled account is under its limit right now.")
        return 1
    _report_switch(switch.switch_to(kc, target.uuid, "next with room"))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from pathlib import Path

    from . import folders, runas

    words = list(args.words)
    key = None
    if words and words[0] != "--" and not words[0].startswith("-"):
        key, words = words[0], words[1:]
    extra = words[1:] if words[:1] == ["--"] else words
    if key is None:
        linked = folders.account_for(Path.cwd())
        if linked is None:
            raise StoreError("This folder is not linked to an account. Use `smartswap run <account>` or `smartswap map <account>`.")
        account = AccountStore.load().by_uuid(linked[1])
        if account is None:
            raise StoreError(f"{linked[0]} is linked to an account that is no longer saved. Run `smartswap unmap {linked[0]}`.")
        key = str(account.number)
    return runas.run(keychain.default_keychain(), key, extra)


def cmd_rc(args: argparse.Namespace) -> int:
    from . import runas

    extra = ["--remote-control", *([args.name] if args.name else [])]
    return runas.run(keychain.default_keychain(), args.account, extra)


def cmd_map(args: argparse.Namespace) -> int:
    from pathlib import Path

    from . import folders

    if args.account is None:
        accounts = {a.uuid: a for a in AccountStore.load().accounts}
        linked = folders.load()
        if not linked:
            print("No folders are linked to an account. Use `smartswap map <account> [folder]`.")
        for folder, uuid in sorted(linked.items()):
            account = accounts.get(uuid)
            print(f"{folder}  →  {account.label if account else 'an account that is no longer saved'}")
        return 0
    account = AccountStore.load().find(args.account)
    folder = folders.link(Path(args.folder or "."), account.uuid)
    print(f"{folder} now uses account {account.label} with `smartswap run`.")
    return 0


def cmd_unmap(args: argparse.Namespace) -> int:
    from pathlib import Path

    from . import folders

    folder = Path(args.folder or ".").expanduser().resolve()
    if folders.unlink(folder):
        print(f"{folder} is no longer linked to an account.")
        return 0
    print(f"{folder} was not linked to an account.")
    return 1


def cmd_desktop(args: argparse.Namespace) -> int:
    from . import desktop

    accounts = AccountStore.load().accounts
    if args.account is None:
        for account in accounts:
            if desktop.profile_for(account.uuid).exists():
                state = "open" if desktop.is_open(account.uuid) else "closed"
                print(f"  {account.label}: Claude Desktop window {state}")
        if not any(desktop.profile_for(a.uuid).exists() for a in accounts):
            print("No Claude Desktop windows yet. Use `smartswap desktop <account>`.")
        return 0
    account = AccountStore.load().find(args.account)
    try:
        first = desktop.open_for(account)
    except FileNotFoundError as error:
        raise StoreError(str(error)) from None
    if first:
        print(f"Opened Claude Desktop for account {account.label}. Sign in to {account.email or 'that account'} there once.")
        print("Known limit: a sign-in that goes through the browser returns to the main Claude Desktop, so it may not finish in this window.")
    else:
        print(f"Opened Claude Desktop for account {account.label}.")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    from . import watch

    return watch.run()


def cmd_statusline(args: argparse.Namespace) -> int:
    from . import statusline

    return statusline.run(colour=not args.plain)


def cmd_hook(args: argparse.Namespace) -> int:
    from . import sessions

    return sessions.hook_main()


def cmd_hooks(args: argparse.Namespace) -> int:
    from . import claude_hooks

    if args.action == "install":
        claude_hooks.install()
        print("Added Smart-Swap's hook to Claude Code's settings. New Claude Code sessions report when they wait for you.")
    elif args.action == "remove":
        claude_hooks.remove()
        print("Took Smart-Swap's hook out of Claude Code's settings. Everything else there is unchanged.")
    else:
        state = "on" if claude_hooks.is_installed() else "off"
        print(f"Counting waiting sessions is {state}. File: {claude_hooks.settings_file()}")
    return 0


def cmd_tokens(args: argparse.Namespace) -> int:
    from . import token_stats

    if args.hours <= 0:
        raise SettingsError("--hours must be more than 0.")
    for line in token_stats.report(args.hours):
        print(line)
    return 0


def cmd_purge(args: argparse.Namespace) -> int:
    from . import purge

    question = (
        "Remove all Smart-Swap data from this Mac: saved logins, settings, the menu bar app and its login item? "
        "Claude Code stays signed in to the account it uses now. This cannot be undone. [y/N] "
    )
    if not args.yes and not _ask(question):
        print("Nothing removed.")
        return 1
    for line in purge.purge(keychain.default_keychain()):
        print(f"Smart-Swap {line}.")
    print("To remove the command too: uv tool uninstall smartswap")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    from pathlib import Path

    from . import transfer

    count = transfer.export(keychain.default_keychain(), Path(args.path).expanduser(), args.account)
    print(f"Exported {count} account(s) to {args.path}. The file holds working logins: keep it private and delete it when done.")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    from pathlib import Path

    from . import transfer

    added, skipped = transfer.import_file(keychain.default_keychain(), Path(args.path).expanduser(), args.force)
    print(f"Imported {added} account(s)." + (f" Skipped {skipped} already saved; use --force to replace them." if skipped else ""))
    return 0


SETTING_NAMES = {
    "auto-switch": "auto_switch",
    "catch-limits": "catch_limits",
    "limit": "limit",
    "show-ring": "show_ring",
    "show-name": "show_name",
    "title": "title_mode",
    "show-models": "show_models",
    "refresh": "refresh_seconds",
    "menu-style": "menu_style",
}


def cmd_config(args: argparse.Namespace) -> int:
    from .settings import MENU_STYLES, REFRESH_CHOICES, TITLE_MODES

    settings = Settings.load()
    if args.action == "set":
        if args.key not in SETTING_NAMES or args.value is None:
            raise SettingsError(f"Use `smartswap config set <name> <value>`. Names: {', '.join(SETTING_NAMES)}.")
        field, value = SETTING_NAMES[args.key], args.value.strip().lower()
        if field in ("auto_switch", "catch_limits", "show_ring", "show_name", "show_models"):
            if value not in ("on", "off"):
                raise SettingsError(f"{args.key} is on or off.")
            setattr(settings, field, value == "on")
        elif field == "limit":
            settings.limit = parse_limit(value)
        elif field == "title_mode":
            if value not in TITLE_MODES:
                raise SettingsError(f"title is one of: {', '.join(TITLE_MODES)}.")
            settings.title_mode = value
        elif field == "menu_style":
            if value not in MENU_STYLES:
                raise SettingsError(f"menu-style is one of: {', '.join(MENU_STYLES)}.")
            settings.menu_style = value
        else:
            if not value.isdigit() or int(value) not in REFRESH_CHOICES:
                raise SettingsError(f"refresh is one of: {', '.join(map(str, REFRESH_CHOICES))} (seconds).")
            settings.refresh_seconds = int(value)
        settings.save()
    for name, field in SETTING_NAMES.items():
        value = getattr(settings, field)
        shown = ("on" if value else "off") if isinstance(value, bool) else value
        print(f"{name:<13} {shown}")
    return 0


ALERT_HELP = (
    "Use: smartswap alerts [on | off | test | sounds | sound <name or file> | levels <n> [<n> ...] | "
    "volume <0-100> | scope active|all | quiet <22:00-08:00 | off> | when <event,event,...>]"
)


def cmd_alerts(args: argparse.Namespace) -> int:
    from . import sounds
    from .settings import ALERT_EVENTS, ALERT_SCOPES, SPEAK, parse_quiet

    settings = Settings.load()
    action, values = args.action, args.values
    if action == "on" or action == "off":
        settings.alerts_on = action == "on"
    elif action == "test":
        if not sounds.play(settings.alert_sound, settings.alert_volume, "Smart-Swap test alert.", wait=True):
            raise SettingsError(f"The sound {settings.alert_sound!r} was not found. Pick one with `smartswap alerts sounds`.")
        print("Played a test alert.")
        return 0
    elif action == "sounds":
        print("Smart-Swap's own: " + ", ".join(sounds.CHIMES))
        print("This Mac's: " + ", ".join(sounds.system_sounds()))
        print(f"Also: {SPEAK} (says the alert out loud), or the path to your own sound file.")
        return 0
    elif action == "sound":
        choice = " ".join(values)
        if choice != SPEAK and sounds.sound_path(choice) is None:
            raise SettingsError(f"No sound called {choice!r}. See `smartswap alerts sounds`.")
        settings.alert_sound = choice if choice in (*sounds.CHIMES, *sounds.system_sounds(), SPEAK) else str(
            sounds.sound_path(choice)
        )
    elif action == "levels":
        try:
            levels = sorted({int(v.rstrip("%")) for v in values})
        except ValueError:
            raise SettingsError("Levels are whole numbers, for example `smartswap alerts levels 70 90`.") from None
        if not levels or not all(1 <= v <= 100 for v in levels):
            raise SettingsError("Levels are whole numbers from 1 to 100, for example `smartswap alerts levels 70 90`.")
        settings.alert_levels = levels
    elif action == "volume":
        if len(values) != 1 or not values[0].rstrip("%").isdigit() or not 0 <= int(values[0].rstrip("%")) <= 100:
            raise SettingsError("Volume is a whole number from 0 to 100.")
        settings.alert_volume = int(values[0].rstrip("%"))
    elif action == "scope":
        if values[:1] not in ([s] for s in ALERT_SCOPES):
            raise SettingsError("Scope is active (the active account only) or all.")
        settings.alert_scope = values[0]
    elif action == "quiet":
        text = values[0] if values else ""
        if text == "off":
            text = ""
        if text and parse_quiet(text) is None:
            raise SettingsError("Quiet hours look like 22:00-08:00, or off.")
        settings.quiet_hours = text
    elif action == "when":
        chosen = [e.strip() for e in ",".join(values).split(",") if e.strip()]
        unknown = [e for e in chosen if e not in ALERT_EVENTS]
        if unknown:
            raise SettingsError(f"Unknown event {unknown[0]!r}. Events: {', '.join(ALERT_EVENTS)}.")
        settings.alert_events = [e for e in ALERT_EVENTS if e in chosen]
    elif action not in (None, "status"):
        raise SettingsError(ALERT_HELP)
    settings.save()
    print(f"Sound alerts: {'on' if settings.alerts_on else 'off'}")
    print(f"  when:    {', '.join(settings.alert_events) or 'never'}")
    print(f"  levels:  {', '.join(f'{v}%' for v in settings.alert_levels) or 'none'}")
    print(f"  sound:   {settings.alert_sound}, volume {settings.alert_volume}%")
    print(f"  for:     {'the active account only' if settings.alert_scope == 'active' else 'all accounts'}")
    print(f"  quiet:   {settings.quiet_hours or 'off'}")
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
    parser.add_argument("--json", action="store_true", help="machine-readable output for status and accounts")
    sub = parser.add_subparsers(title="commands", metavar="<command>")

    p = sub.add_parser("accounts", help="list saved accounts with usage")
    p.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="machine-readable output")
    p.set_defaults(func=cmd_accounts)

    p = sub.add_parser("save", help="save the account Claude Code is signed in to")
    p.add_argument("name", nargs="?", help="a short name for it")
    p.set_defaults(func=cmd_save)

    p = sub.add_parser("login", help="sign in to another account and save it; the active one stays")
    p.add_argument("--email", help="the address to fill in on the sign-in page")
    p.add_argument("--sso", action="store_true", help="sign in with SSO")
    p.add_argument("--name", help="a short name for it")
    p.set_defaults(func=cmd_login)

    p = sub.add_parser("add-token", help="add an account from a `claude setup-token` token (asked for, or read from stdin)")
    p.add_argument("--email", help="an address to show for it")
    p.add_argument("--name", help="a short name for it")
    p.set_defaults(func=cmd_add_token)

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

    p = sub.add_parser("limit", help="show or set the auto-switch limit, globally or for one account")
    p.add_argument("values", nargs="*", metavar="[account] percent", help="a whole number from 1 to 100")
    p.add_argument("--unset", action="store_true", help="make the account use the global limit again")
    p.set_defaults(func=cmd_limit)

    p = sub.add_parser("priority", help="show priorities, or set one (higher goes first; default 0)")
    p.add_argument("account", nargs="?", help="account number or name")
    p.add_argument("tier", nargs="?", help="a whole number")
    p.set_defaults(func=cmd_priority)

    for command, text in (("disable", "keep an account but skip it when switching"), ("enable", "use a disabled account again")):
        p = sub.add_parser(command, help=text)
        p.add_argument("account", help="account number or name")
        p.set_defaults(func=cmd_enable, command=command)

    p = sub.add_parser("swap", help="exchange two accounts' numbers")
    p.add_argument("first")
    p.add_argument("second")
    p.set_defaults(func=cmd_swap)

    p = sub.add_parser("move", help="give an account a number (swaps if taken)")
    p.add_argument("account")
    p.add_argument("number")
    p.set_defaults(func=cmd_move)

    sub.add_parser(
        "available", help="switch to the next enabled account that is under its limit"
    ).set_defaults(func=cmd_available)

    p = sub.add_parser("run", help="run Claude Code as an account in this terminal only")
    p.add_argument(
        "words", nargs=argparse.REMAINDER, metavar="[account] [-- claude arguments]",
        help="account number or name (left out: the folder's linked account), then -- and arguments for claude",
    )
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("rc", help="start a Remote Control session as an account")
    p.add_argument("account", help="account number or name")
    p.add_argument("name", nargs="?", help="a name for the session")
    p.set_defaults(func=cmd_rc)

    p = sub.add_parser("map", help="link a folder to an account for `smartswap run`, or list links")
    p.add_argument("account", nargs="?")
    p.add_argument("folder", nargs="?", help="defaults to this folder")
    p.set_defaults(func=cmd_map)

    p = sub.add_parser("unmap", help="remove a folder's link")
    p.add_argument("folder", nargs="?", help="defaults to this folder")
    p.set_defaults(func=cmd_unmap)

    p = sub.add_parser("export", help="save accounts to a file, for example for another Mac")
    p.add_argument("path")
    p.add_argument("--account", help="export only this account")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("import", help="add accounts from an export file")
    p.add_argument("path")
    p.add_argument("--force", action="store_true", help="replace accounts that are already saved")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("config", help="show settings, or change one")
    p.add_argument("action", nargs="?", choices=["show", "set"], default="show")
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.set_defaults(func=cmd_config)

    sub.add_parser("watch", help="a live view of every account in the terminal").set_defaults(func=cmd_watch)

    sub.add_parser("hook", help="used by Claude Code's hooks; not for typing").set_defaults(func=cmd_hook)

    p = sub.add_parser("hooks", help="count waiting sessions, or stop (adds or removes Smart-Swap's Claude Code hook)")
    p.add_argument("action", nargs="?", choices=["install", "remove", "status"], default="status")
    p.set_defaults(func=cmd_hooks)

    p = sub.add_parser("statusline", help="one line for Claude Code's status line (saved figures only, fast)")
    p.add_argument("--plain", action="store_true", help="no colours")
    p.set_defaults(func=cmd_statusline)

    p = sub.add_parser("desktop", help="open a Claude Desktop window for an account, or list them")
    p.add_argument("account", nargs="?", help="account number or name")
    p.set_defaults(func=cmd_desktop)

    p = sub.add_parser("tokens", help="tokens sent and received per prompt on this Mac")
    p.add_argument("--hours", type=float, default=24, help="how far back to look (default 24)")
    p.set_defaults(func=cmd_tokens)

    p = sub.add_parser("purge", help="remove all Smart-Swap data from this Mac (asks first)")
    p.add_argument("--yes", "-y", action="store_true", help="do not ask")
    p.set_defaults(func=cmd_purge)

    p = sub.add_parser("alerts", help="sound alerts: show, turn on or off, test, or change them")
    p.add_argument("action", nargs="?", help="on, off, test, sounds, sound, levels, volume, scope, quiet or when")
    p.add_argument("values", nargs="*")
    p.set_defaults(func=cmd_alerts)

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
