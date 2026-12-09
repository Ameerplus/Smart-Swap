# Smart-Swap

Use several Claude accounts with Claude Code on one Mac. Smart-Swap switches the account Claude Code is signed in to, shows how much usage each account has left, and can switch on its own before an account runs out.

It lives in the menu bar and in the terminal (`smartswap`).

- See the 5-hour, weekly and per-model usage of every account at a glance.
- Switch with one click, or let auto-switch move to another account at a limit you choose.
- Run one terminal as a different account while everything else stays as it is.
- Your logins stay in the macOS Keychain. Smart-Swap never prints or sends them anywhere but Anthropic.

---

## Contents

- [Requirements](#requirements)
- [Install](#install)
- [First setup](#first-setup)
- [The menu bar](#the-menu-bar)
- [Terminal commands](#terminal-commands)
- [Settings](#settings)
- [How it works](#how-it-works)
- [Where Smart-Swap keeps things](#where-smart-swap-keeps-things)
- [Update](#update)
- [Uninstall](#uninstall)
- [Known limits](#known-limits)
- [Troubleshooting](#troubleshooting)
- [Development](#development)

---

## Requirements

- macOS 13 or newer.
- [Claude Code](https://docs.claude.com/en/docs/claude-code) installed, with the `claude` command working in Terminal, and signed in at least once.
- [uv](https://docs.astral.sh/uv/), which installs Smart-Swap and the Python it needs. The install line below gets it for you.

- Optional: [Claude Desktop](https://claude.ai/download) in `/Applications`, for `smartswap desktop`.

## Install

Paste this into Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/install.sh | sh
```

It installs uv if you don't have it, installs Smart-Swap, and starts the menu bar app (which also starts at every login). Then go to [First setup](#first-setup), step 3.

**Or by hand**, if you already have uv:

```sh
uv tool install git+https://github.com/Ameerplus/Smart-Swap
smartswap menubar start
```

This puts the `smartswap` command in `~/.local/bin`. If your shell cannot find it, run `uv tool update-shell` and open a new Terminal window.

To install from a copy of the code instead:

```sh
git clone https://github.com/Ameerplus/Smart-Swap
uv tool install ./Smart-Swap
```

## First setup

1. **Start the menu bar app** (the install line already did this). It also starts by itself at every login from now on.

   ```sh
   smartswap menubar start
   ```

   A ⇄ icon appears in the menu bar. It also adds **Smart-Swap** to your Applications folder.

2. **Your first account adds itself.** The menu bar app saves the account Claude Code uses now, within a few seconds. (An account you remove on purpose is not added back by itself; `smartswap save` brings it back.)

3. **Add your other accounts.** In the menu: **More › Add account › Sign in to another account…**. A Terminal window opens and Claude Code's sign-in opens in your browser. Sign in with the other account. Or in Terminal:

   ```sh
   smartswap login
   ```

   The account Claude Code is using stays as it is while you add others.

4. **Switch.** Click an account in the menu, or run `smartswap use 2`.

That's it. Turn on **Settings › Auto-switch accounts** if you want Smart-Swap to switch by itself before an account runs out.

> macOS may ask once whether Smart-Swap can use an item in your Keychain. Choose **Always Allow**.

---

## The menu bar

**Title.** The ⇄ icon, then the active account's figures, for example `18% · 22% · Fable 25%`: the 5-hour window, the weekly window, and each per-model window.

**Icon colour.** The highest of those figures sets it: plain under 70%, orange from 70%, red from 90%. A window that has already reset does not count.

**Menu.**

- A grey header line: whether auto-switch is on, and when usage was last read.
- One block per account: number, email (or its short name), and **Active** on the current one. Under it, one line per usage window with a coloured bar (green under 70%, orange from 70%, red from 90%), the percentage and the time until it resets. Accounts marked **Disabled** or **In a terminal** say so. Click a block to switch to that account.
- **Switch to best**: the enabled account with the highest priority, then the most room left.
- **Rotate to next**: the next enabled account by number.
- **Refresh now**: read usage again.
- **More ›**
  - **Next available**: the next enabled account that is under its limit.
  - **Add account ›**: Sign in to another account… · From current login · From setup-token…
  - **Disable / enable account ›**: keep an account but skip it when switching.
  - **Remove account ›**: asks before removing.
  - **Refresh current credentials**: save the active login's newest copy.
  - **Switch history ›**: recent switches, newest first.
- **Settings ›**
  - Show account name in menu bar
  - Title percentage › None · Session (5h) · Weekly (7d) · Both (5h · 7d)
  - Show model limits in title
  - Refresh interval › 30 seconds · 60 seconds · 5 minutes
  - Auto-switch accounts
  - Auto-switch threshold › 80% · 90% · 95% · 98%
  - Start at login
- **Quit**

---

## Terminal commands

Accounts can be given by **number** (as shown in the list) or by **short name**. Run `smartswap <command> --help` for the details of any command.

### See accounts and usage

| Command | Does |
|---|---|
| `smartswap` | Show the active account and its usage. |
| `smartswap accounts` | List every saved account with its usage. |
| `smartswap watch` | A live view of every account in the terminal, refreshed on the refresh interval. Ctrl-C to quit. |
| `smartswap --json` | The active account as JSON, for scripts. |
| `smartswap accounts --json` | Every account as JSON, for scripts. Never includes logins. |

### Add and manage accounts

| Command | Does |
|---|---|
| `smartswap save [name]` | Save the account Claude Code is signed in to (or update its saved copy). |
| `smartswap login [--email ADDRESS] [--sso] [--name NAME]` | Sign in to another account in the browser and save it. The active account stays as it is. Signing in again to a saved account updates it. |
| `smartswap add-token [--email ADDRESS] [--name NAME]` | Add an account from a token made with `claude setup-token`. The token is asked for and stays hidden, or is read from stdin when piped in. It is never a command argument, so it stays out of the shell history. |
| `smartswap name <number> <name>` | Give an account a short name. |
| `smartswap forget <account> [--yes]` | Remove a saved account and everything Smart-Swap kept for it: its saved login, run folder, Claude Desktop profile and folder links. Asks first unless `--yes`. Claude Code's own login is not changed. |
| `smartswap disable <account>` | Keep an account but skip it in next, best, next available and auto-switch. |
| `smartswap enable <account>` | Use a disabled account again. |
| `smartswap swap <account> <account>` | Exchange two accounts' numbers. |
| `smartswap move <account> <number>` | Give an account a number. If another account has it, the two swap. |

### Switch

| Command | Does |
|---|---|
| `smartswap use <account>` | Switch Claude Code to that account. |
| `smartswap next` | Switch to the next enabled account by number. |
| `smartswap best` | Switch to the enabled account with the highest priority, then the most room left. |
| `smartswap available` | Switch to the next enabled account that is under its limit. |

Open Claude Code windows pick up a switch on their own. A restart is not needed.

### Auto-switch, limits and priorities

| Command | Does |
|---|---|
| `smartswap auto [on \| off \| status]` | Turn auto-switch on or off, or show it. While on, the menu bar app switches away from the active account when it reaches its limit. |
| `smartswap limit` | Show the global limit and any per-account limits. |
| `smartswap limit <percent>` | Set the global limit (default 90). |
| `smartswap limit <account> <percent>` | Give one account its own limit. |
| `smartswap limit <account> --unset` | Make the account use the global limit again. |
| `smartswap priority` | Show every account's priority. |
| `smartswap priority <account> <number>` | Set a priority. Higher goes first in best, next available and auto-switch. Default 0; negative numbers are fine. |

### Run as another account in one terminal

| Command | Does |
|---|---|
| `smartswap run <account> [-- claude arguments]` | Run Claude Code as that account in this terminal only. Everything else stays on the active account. Example: `smartswap run 2 -- --resume`. |
| `smartswap run [-- claude arguments]` | The same, with the account linked to this folder (see `map`). |
| `smartswap rc <account> [session name]` | Start a Remote Control session as that account. |
| `smartswap map <account> [folder]` | Link a folder (default: this one) and everything inside it to an account, for `smartswap run`. |
| `smartswap map` | List folder links. |
| `smartswap unmap [folder]` | Remove a folder's link. |

Your Claude Code settings, skills, plugins and history are shared with these terminals. Running the active account just starts plain `claude`.

### Claude Desktop

| Command | Does |
|---|---|
| `smartswap desktop <account>` | Open a Claude Desktop window of its own for that account, or bring it to the front. Sign in to that account in it once; it remembers. |
| `smartswap desktop` | List the Claude Desktop windows and whether each is open. |

### Usage of this Mac

| Command | Does |
|---|---|
| `smartswap tokens [--hours N]` | Tokens sent and received per prompt on this Mac, from Claude Code's own records. Default: the last 24 hours. |

### Move to another Mac

| Command | Does |
|---|---|
| `smartswap export <file> [--account ACCOUNT]` | Save accounts, with their logins, to a file only you can read. Keep it private and delete it when done. |
| `smartswap import <file> [--force]` | Add accounts from an export file. `--force` replaces accounts that are already saved. Claude Code's own login is not changed. |

### Menu bar app

| Command | Does |
|---|---|
| `smartswap menubar start` | Start the menu bar app now, start it at every login, and add Smart-Swap to Applications. Also restarts it after an update. |
| `smartswap menubar stop` | Stop it and stop starting it at login. |
| `smartswap menubar status` | Say whether it runs and whether it starts at login. |
| `smartswap menubar run` | Run it attached to this terminal (for testing). |

### Settings and clean-up

| Command | Does |
|---|---|
| `smartswap config` | Show the settings. |
| `smartswap config set <name> <value>` | Change one. See [Settings](#settings). |
| `smartswap purge [--yes]` | Remove all Smart-Swap data from this Mac. Asks first. Claude Code stays signed in to the account it uses. |

---

## Settings

The same settings as the menu's **Settings ›**, from the terminal with `smartswap config set <name> <value>`:

| Name | Values | Default |
|---|---|---|
| `auto-switch` | `on`, `off` | `off` |
| `limit` | 1 to 100 | `90` |
| `show-name` | `on`, `off` (account name in the menu bar title) | `off` |
| `title` | `none`, `session`, `weekly`, `both` | `both` |
| `show-models` | `on`, `off` (per-model figures in the title) | `on` |
| `refresh` | `30`, `60`, `300` (seconds) | `60` |

Example: `smartswap config set limit 85`.

---

## How it works

Claude Code keeps its login in one macOS Keychain item and names the account in `~/.claude.json`. Smart-Swap saves a copy of each account's login in its own Keychain items, and switches by putting another account's login in place.

It is careful with your logins:

- It changes only the Claude part of Claude Code's login. Your connector (MCP) logins stay as they are.
- In `~/.claude.json` it changes only the account details. Every other setting is kept exactly.
- Before switching away, it saves the newest copy of the current login, because Claude Code may have renewed it.
- It never renews the active account's login; Claude Code does that. It renews the saved logins of the other accounts shortly before they expire, so they keep working.
- One change at a time: every switch takes a lock.
- A login has one holder at a time. While `smartswap run` uses an account, that terminal holds its login, and Smart-Swap does not switch to or renew it until the terminal closes.
- Logins are never printed, logged, or sent anywhere except to Anthropic.

Usage figures come from the Anthropic usage endpoint that Claude Code itself uses.

## Where Smart-Swap keeps things

| What | Where |
|---|---|
| Saved logins | macOS Keychain, service `Smart-Swap`, one item per account |
| Accounts, settings, history, folder links | `~/Library/Application Support/Smart-Swap/` |
| Terminals run as another account | `~/Library/Application Support/Smart-Swap/run/` |
| Claude Desktop windows per account | `~/Library/Application Support/Smart-Swap/desktop/` |
| Menu bar app | `/Applications/Smart-Swap.app` |
| Start at login | `~/Library/LaunchAgents/com.ameerplus.smartswap.menubar.plist` |
| Log | `~/Library/Logs/Smart-Swap.log` |

## Update

Run the install line again:

```sh
curl -fsSL https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/install.sh | sh
```

Or by hand: `uv tool install --force git+https://github.com/Ameerplus/Smart-Swap`, then `smartswap menubar start` to restart the menu bar app on the new version.

## Uninstall

```sh
smartswap purge
uv tool uninstall smartswap
```

`purge` removes saved logins, settings, the menu bar app and its login item. Claude Code stays signed in to the account it uses.

---

## Known limits

- **Setup-token accounts** (from `claude setup-token`) can switch and run, but their usage cannot be read, so the title shows a dash while one is active.
- **Connector logins in `smartswap run`.** A terminal run as another account has its own connector (MCP) logins, so connectors that need a sign-in ask once per account. They are remembered after that.
- **Usage reads can be refused for a minute** when they come too often (Anthropic answers "too many requests"). The menu keeps the last figures it had.
- **Each sign-in has a final end date.** Smart-Swap renews saved logins, but renewing does not move that date (about two weeks after signing in, measured once). When an account says "This login has ended", sign in to it again with `smartswap login`.

## Troubleshooting

| You see | Do this |
|---|---|
| `smartswap: command not found` | Run `uv tool update-shell`, then open a new Terminal window. |
| No ⇄ icon in the menu bar | Run `smartswap menubar status`, then `smartswap menubar start`. On a Mac with a notch, a long title can be hidden behind the notch: turn off **Show account name in menu bar** or choose a shorter **Title percentage**. |
| "Login expired. It is renewed on its own" | Wait a minute and choose **Refresh now**. |
| "This login has ended" | Sign in again: `smartswap login`, using that account. |
| "Claude Code is not signed in" | Run `claude`, sign in once, then `smartswap save`. |
| "in use by `smartswap run`" | Close the terminal that runs that account first. |
| macOS asks about the Keychain | Choose **Always Allow**. |

---

## Development

```sh
git clone https://github.com/Ameerplus/Smart-Swap
cd Smart-Swap
uv sync
uv run pytest
uv run smartswap --help
```

The tests never touch the real Keychain, the real home folder or the network. `SPEC.md` records how Claude Code behaves and how each fact was measured.
