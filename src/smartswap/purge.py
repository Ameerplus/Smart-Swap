"""Remove everything Smart-Swap stored on this Mac.

Removed: saved logins in the Keychain, the Keychain items of run folders, the
data folder, the login item, and the app in /Applications. Claude Code's own
login and ~/.claude.json are not touched, so Claude Code stays signed in to
the account it is using.
"""

import shutil

from . import app_bundle, claude_hooks, login_item, paths, runas, store
from .claude_login import service_for
from .keychain import Keychain
from .store import AccountStore


def purge(keychain: Keychain) -> list[str]:
    done = []
    runas.reclaim(keychain)
    accounts = AccountStore.load().accounts
    for account in accounts:
        store.delete_login(keychain, account.uuid)
    # Claude Code keeps a Keychain item per run or sign-in folder. Go by the
    # folders on disk, so one left by an earlier version or a stopped sign-in goes too.
    for folder in [*runas.runs_dir().glob("*"), *paths.data_dir().glob("sign-in-*")]:
        service = service_for(folder)
        holder = keychain.account_of(service) if folder.is_dir() else None
        if holder is not None:
            keychain.delete(service, holder)
    done.append(f"removed {len(accounts)} saved login(s)")
    if claude_hooks.is_installed():  # else Claude Code would keep calling a removed command
        claude_hooks.remove()
        done.append("removed Smart-Swap's hook from Claude Code's settings")
    if login_item.is_on():
        login_item.stop_now()
        login_item.turn_off()
        done.append("removed the login item")
    if paths.data_dir().exists():
        shutil.rmtree(paths.data_dir())
        done.append("removed the data folder")
    if app_bundle.APP_PATH.exists():
        shutil.rmtree(app_bundle.APP_PATH)
        done.append(f"removed {app_bundle.APP_PATH}")
    return done
