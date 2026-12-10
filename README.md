# Smart-Swap

**Use several Claude accounts with Claude Code on one Mac.** Smart-Swap lives in your menu bar, shows how much of each account's usage is left, switches accounts in one click, and can switch on its own before an account runs out.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/menu-cards-dark.png">
    <img src="docs/images/menu-cards-light.png" width="330" alt="The Smart-Swap menu: three accounts as cards with usage bars, an Active badge, buttons to switch, and an auto-switch switch">
  </picture>
</p>

- **See every account at a glance:** the 5-hour, weekly and per-model usage of each account, coloured green, orange and red, with the time until each resets.
- **Switch in one click.** Open Claude Code windows pick up the new account by themselves.
- **Auto-switch** moves to another account before the one you're using hits its limit.
- **Sound alerts** when usage reaches your levels, when an account is free again, and more.
- **Run one terminal as a different account** while everything else stays as it is.
- **Your logins stay in the macOS Keychain.** Smart-Swap never prints them, and sends them only to Anthropic.

---

## Contents

- [Install](#install)
- [First setup](#first-setup)
- [The menu bar app](#the-menu-bar-app)
  - [Menu styles](#menu-styles)
  - [Settings](#settings)
  - [Sound alerts](#sound-alerts)
- [Terminal commands](#terminal-commands)
- [How it works](#how-it-works)
- [Where Smart-Swap keeps things](#where-smart-swap-keeps-things)
- [Update and uninstall](#update-and-uninstall)
- [Known limits](#known-limits)
- [Troubleshooting](#troubleshooting)
- [Development](#development)

---

## Install

You need **macOS 13 or newer** and **[Claude Code](https://docs.claude.com/en/docs/claude-code)** installed and signed in once.

Paste this into Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/install.sh | sh
```

That's all. It installs [uv](https://docs.astral.sh/uv/) if you don't have it, installs Smart-Swap, and starts the menu bar app. The app also starts by itself every time you log in, and **Smart-Swap** appears in your Applications folder.

<details>
<summary>Install by hand instead</summary>

If you already have uv:

```sh
uv tool install git+https://github.com/Ameerplus/Smart-Swap
smartswap menubar start
```

From a copy of the code:

```sh
git clone https://github.com/Ameerplus/Smart-Swap
uv tool install ./Smart-Swap
smartswap menubar start
```

If your shell can't find `smartswap`, run `uv tool update-shell` and open a new Terminal window.
</details>

## First setup

1. **Look for the ⇄ icon** in your menu bar. The account Claude Code is using now is added by itself within a few seconds.
2. **Add your other accounts:** click the icon › **More › Add account › Sign in to another account…**. Your browser opens; sign in with the other account. The account you're using stays as it is.
3. **Switch** by clicking an account's card.

Optional: turn on **Auto-switch** in the menu, and **Sound alerts** in **Settings**.

> macOS may ask once whether Smart-Swap can use an item in your Keychain. Choose **Always Allow**.

---

## The menu bar app

**The title** shows the ⇄ icon and the active account's figures, for example `20% · 18% · Fable 6%`: the 5-hour window, the weekly window, and each per-model window. **The icon's colour** follows the highest of them: plain under 70%, orange from 70%, red from 90%.

**The menu**, from top to bottom:

| Part | What it does |
|---|---|
| **Claude accounts** · Updated … | When usage was last read. Status messages appear here, for example "Switched to account 2". |
| **Account cards** | One per account: name, email and plan, the **Active** badge or **Switch**, and a bar per usage window with its percentage and reset time. Click a card to switch to that account. Cards also show **Disabled** or **In a terminal** when that applies. |
| **Switch to best** | Switch to the enabled account with the highest priority, then the most room left. |
| **Rotate** | Switch to the next enabled account. |
| **Refresh** | Read every account's usage now. |
| **Auto-switch at 90%** | On or off. While on, Smart-Swap switches away from the active account when it reaches its limit. |
| **More ›** | **Next available** (the next account under its limit) · **Add account ›** (Sign in to another account…, From current login, From setup-token…) · **Disable / enable account ›** · **Remove account ›** (asks first) · **Refresh current credentials** · **Switch history ›** |
| **Settings ›** | See [Settings](#settings). |
| **Quit Smart-Swap** | ⌘Q. |

### Menu styles

Choose in **Settings › Menu style**. All three show the same information.

| Cards (default) | Compact | Rings |
|---|---|---|
| <img src="docs/images/menu-cards-dark.png" width="260" alt="Cards style"> | <img src="docs/images/menu-compact-dark.png" width="260" alt="Compact style"> | <img src="docs/images/menu-rings-dark.png" width="260" alt="Rings style"> |
| A card per account with a bar per window. | One slim row per account, like the Wi-Fi menu. | Rings for the active account, small rings for the others. |

### Settings

| Setting | Choices | Default |
|---|---|---|
| Menu style | Cards, Compact, Rings | Cards |
| Show account name in menu bar | on, off | off |
| Title percentage | None, Session (5h), Weekly (7d), Both | Both |
| Show model limits in title | on, off | on |
| Refresh interval | 30 seconds, 60 seconds, 5 minutes | 60 seconds |
| Auto-switch accounts | on, off | off |
| Auto-switch threshold | 80%, 90%, 95%, 98% | 90% |
| Sound alerts › | See [Sound alerts](#sound-alerts) | off |
| Start at login | on, off | on |

The same settings from the terminal: `smartswap config`, and `smartswap config set <name> <value>` with `menu-style`, `show-name`, `title`, `show-models`, `refresh`, `auto-switch` or `limit`.

### Sound alerts

Turn them on in **Settings › Sound alerts › Sound alerts on**. They are off until you do.

| Option | Choices |
|---|---|
| **When** | Usage reaches a level · Auto-switch moves to another account · An account can be used again · A login has ended · Every account is at its limit |
| **Levels** | Any of 50%, 70%, 80%, 90%, 95% (default 70% and 90%). Each level sounds once per usage window. |
| **Sound** | Smart-Swap's own chimes (Chime, Soft, Alert) · your Mac's sounds (Glass, Ping, Purr and others) · **Speak the message** (says the alert out loud) · **Choose a file…** (any .aiff, .wav, .mp3 or .m4a) |
| **Volume** | 25%, 50%, 75%, 100% |
| **Which accounts** | Active account only (default) · All accounts |
| **Quiet hours** | Off · 22:00–08:00 · 23:00–07:00 · 00:00–07:00 |
| **Play a test alert** | Plays the chosen sound now. |

Smart-Swap's chimes are made by the app itself from plain tones, so they're original. From the terminal: `smartswap alerts` (see below).

---

## Terminal commands

Everything in the menu, and more, is also in the `smartswap` command. Accounts can be given by **number** or by **short name**. Run `smartswap <command> --help` for details.

### See accounts and usage

| Command | Does |
|---|---|
| `smartswap` | Show the active account and its usage. |
| `smartswap accounts` | List every saved account with its usage. |
| `smartswap watch` | A live view of every account in the terminal, refreshed on the refresh interval. Ctrl-C to quit. |
| `smartswap --json` / `smartswap accounts --json` | The active account / every account as JSON, for scripts. Never includes logins. |

### Add and manage accounts

| Command | Does |
|---|---|
| `smartswap login [--email ADDRESS] [--sso] [--name NAME]` | Sign in to another account in the browser and save it. The active account stays as it is. Signing in again to a saved account updates it. |
| `smartswap save [name]` | Save the account Claude Code is signed in to (or update its saved copy). |
| `smartswap add-token [--email ADDRESS] [--name NAME]` | Add an account from a token made with `claude setup-token`. The token is asked for and stays hidden, or read from stdin when piped in. It is never a command argument, so it stays out of your shell history. |
| `smartswap name <number> <name>` | Give an account a short name. |
| `smartswap forget <account> [--yes]` | Remove a saved account and everything Smart-Swap kept for it: its saved login, terminal folder, Claude Desktop profile and folder links. Asks first unless `--yes`. Claude Code's own login is not changed. |
| `smartswap disable <account>` / `smartswap enable <account>` | Skip an account when switching, or use it again. |
| `smartswap swap <account> <account>` | Exchange two accounts' numbers. |
| `smartswap move <account> <number>` | Give an account a number. If another account has it, the two swap. |

### Switch

| Command | Does |
|---|---|
| `smartswap use <account>` | Switch Claude Code to that account. |
| `smartswap next` | Switch to the next enabled account. |
| `smartswap best` | Switch to the enabled account with the highest priority, then the most room left. |
| `smartswap available` | Switch to the next enabled account that is under its limit. |

### Auto-switch, limits and priorities

| Command | Does |
|---|---|
| `smartswap auto [on \| off \| status]` | Turn auto-switch on or off, or show it. |
| `smartswap limit` | Show the global limit and any per-account limits. |
| `smartswap limit <percent>` | Set the global limit (default 90). |
| `smartswap limit <account> <percent>` / `--unset` | Give one account its own limit, or remove it. |
| `smartswap priority [<account> <number>]` | Show priorities, or set one. Higher goes first. Default 0; negative numbers are fine. |

### Sound alerts

| Command | Does |
|---|---|
| `smartswap alerts` | Show the alert settings. |
| `smartswap alerts on` / `smartswap alerts off` | Turn alerts on or off. |
| `smartswap alerts test` | Play the chosen sound now. |
| `smartswap alerts sounds` | List the sounds you can choose. |
| `smartswap alerts sound <name or file>` | Choose a sound, `Speak`, or a path to your own file. |
| `smartswap alerts levels <n> [<n> …]` | The usage levels that sound, for example `70 90`. |
| `smartswap alerts volume <0–100>` | The volume. |
| `smartswap alerts scope active \| all` | The active account only, or all accounts. |
| `smartswap alerts quiet <22:00-08:00 \| off>` | Quiet hours. |
| `smartswap alerts when <events>` | Which events sound, comma-separated: `level`, `switched`, `available`, `login`, `all_full`. |

### Run as another account in one terminal

| Command | Does |
|---|---|
| `smartswap run <account> [-- claude arguments]` | Run Claude Code as that account in this terminal only. Everything else stays on the active account. Example: `smartswap run 2 -- --resume`. |
| `smartswap run [-- claude arguments]` | The same, with the account linked to this folder (see `map`). |
| `smartswap rc <account> [session name]` | Start a Remote Control session as that account. |
| `smartswap map [<account> [folder]]` | Link a folder (default: this one) and everything inside it to an account, or list links. |
| `smartswap unmap [folder]` | Remove a folder's link. |

Your Claude Code settings, skills, plugins and history are shared with these terminals. Running the active account just starts plain `claude`.

### Claude Desktop, usage of this Mac, moving to another Mac

| Command | Does |
|---|---|
| `smartswap desktop [<account>]` | Open a Claude Desktop window of its own for that account (sign in to it there once), or list them. |
| `smartswap tokens [--hours N]` | Tokens sent and received per prompt on this Mac, from Claude Code's own records. Default: the last 24 hours. |
| `smartswap export <file> [--account ACCOUNT]` | Save accounts, with their logins, to a file only you can read. Keep it private and delete it when done. |
| `smartswap import <file> [--force]` | Add accounts from an export file. `--force` replaces accounts that are already saved. |

### The app, settings and clean-up

| Command | Does |
|---|---|
| `smartswap menubar start` | Start the menu bar app now and at every login, and add Smart-Swap to Applications. Also restarts it after an update. |
| `smartswap menubar stop` / `smartswap menubar status` | Stop it (and stop starting it at login), or say whether it runs. |
| `smartswap config [set <name> <value>]` | Show the settings, or change one. |
| `smartswap purge [--yes]` | Remove all Smart-Swap data from this Mac. Asks first. Claude Code stays signed in to the account it uses. |

---

## How it works

Claude Code keeps its login in one macOS Keychain item and names the account in `~/.claude.json`. Smart-Swap keeps a copy of each account's login in its own Keychain items, and switches by putting another account's login in place.

It is careful with your logins:

- It changes only the Claude part of Claude Code's login. Your connector (MCP) logins stay as they are.
- In `~/.claude.json` it changes only the account details. Every other setting stays exactly as it was.
- Before switching away, it saves the newest copy of the current login, because Claude Code may have renewed it.
- It never renews the active account's login; Claude Code does that. It renews the saved logins of the other accounts shortly before they expire, so they keep working.
- One change at a time: every switch takes a lock.
- A login has one holder at a time. While `smartswap run` uses an account, that terminal holds its login, and Smart-Swap doesn't switch to it or renew it until the terminal closes.
- Usage is read from the same Anthropic endpoint Claude Code uses, and shared between the menu, `watch` and `accounts`, so more views don't mean more reads.
- Logins are never printed, logged, or sent anywhere except to Anthropic.

## Where Smart-Swap keeps things

| What | Where |
|---|---|
| Saved logins | macOS Keychain, service `Smart-Swap`, one item per account |
| Accounts, settings, history, folder links, latest usage figures | `~/Library/Application Support/Smart-Swap/` |
| Terminals run as another account | `~/Library/Application Support/Smart-Swap/run/` |
| Claude Desktop windows per account | `~/Library/Application Support/Smart-Swap/desktop/` |
| Smart-Swap's chimes | `~/Library/Application Support/Smart-Swap/sounds/` |
| Menu bar app | `/Applications/Smart-Swap.app` |
| Start at login | `~/Library/LaunchAgents/com.ameerplus.smartswap.menubar.plist` |
| Log | `~/Library/Logs/Smart-Swap.log` |

## Update and uninstall

**Update:** run the install line again.

```sh
curl -fsSL https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/install.sh | sh
```

**Uninstall:**

```sh
smartswap purge
uv tool uninstall smartswap
```

`purge` removes saved logins, settings, the menu bar app and its login item. Claude Code stays signed in to the account it uses.

---

## Known limits

- **The active account's figures can be a few minutes old.** Claude Code reads the same usage figures itself from every open window, and Anthropic sometimes asks Smart-Swap to read less often. Smart-Swap then waits and keeps the last figures, and says "Last read 6m ago" once they're more than 5 minutes old.
- **Setup-token accounts** (from `claude setup-token`) can switch and run, but their usage can't be read, so the title shows a dash while one is active.
- **Connector logins in `smartswap run`.** A terminal run as another account has its own connector (MCP) logins, so connectors that need a sign-in ask once per account. They're remembered after that.
- **Each sign-in has a final end date** (about two weeks after signing in). Smart-Swap renews saved logins, but renewing doesn't move that date. When an account says "This login has ended", sign in to it again with **Add account › Sign in to another account…**.

## Troubleshooting

| You see | Do this |
|---|---|
| No ⇄ icon in the menu bar | Run `smartswap menubar status`, then `smartswap menubar start`. On a Mac with a notch, a long title can hide behind the notch: turn off **Show account name in menu bar** or choose a shorter **Title percentage**. |
| `smartswap: command not found` | Run `uv tool update-shell`, then open a new Terminal window. |
| "Login expired. It is renewed on its own" | Wait a minute and click **Refresh**. |
| "This login has ended" | Sign in again: **More › Add account › Sign in to another account…**, with that account. |
| "Claude Code is not signed in" | Run `claude`, sign in once; Smart-Swap adds the account by itself. |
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

The tests never touch the real Keychain, the real home folder or the network. `SPEC.md` records how Claude Code behaves and how each fact was measured. The pictures in `docs/images` are drawn with example accounts by `uv run python tools/render_menu.py docs/images`.

## License

[MIT](LICENSE). Smart-Swap is not made by or affiliated with Anthropic.
