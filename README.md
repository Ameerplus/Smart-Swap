<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
    <img src="docs/images/banner-light.png" width="600" alt="Smart-Swap. Every Claude account. One menu bar.">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-13%2B-111?logo=apple&logoColor=white" alt="macOS 13 or newer">
  <img src="https://img.shields.io/badge/for-Claude%20Code-d97757" alt="For Claude Code">
  <img src="https://img.shields.io/badge/license-MIT-2f81f7" alt="MIT licence">
  <img src="https://img.shields.io/badge/price-free-2fb35a" alt="Free">
</p>

<p align="center">
  <a href="#install-in-one-line"><b>Install</b></a> ·
  <a href="#what-you-get"><b>Features</b></a> ·
  <a href="#three-looks"><b>Looks</b></a> ·
  <a href="docs/commands.md"><b>Commands</b></a> ·
  <a href="#how-it-works"><b>How it works</b></a>
</p>

<h3 align="center">Hit your Claude limit mid-task? Smart-Swap keeps you working.</h3>

<p align="center">
  <img src="docs/images/demo-auto.gif" width="720" alt="Work's usage climbs to 90%. A chime sounds, and Smart-Swap moves Claude Code to the Personal account by itself, with no click.">
</p>

## Install in one line

```sh
curl -fsSL https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/install.sh | sh
```

That's all. It installs [uv](https://docs.astral.sh/uv/) if needed, installs Smart-Swap, and puts the ⇄ icon in your menu bar. It starts by itself at every login. You need **macOS 13 or newer** and **[Claude Code](https://docs.claude.com/en/docs/claude-code)**, signed in once.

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

## What you get

<table>
<tr>
<td width="33%" valign="top"><b>Every account at a glance</b><br>5-hour, weekly and per-model usage for each account, in green, orange and red, with the time until each resets.</td>
<td width="33%" valign="top"><b>Switch in one click</b><br>Click an account and Claude Code moves to it. Open windows pick it up by themselves, with no restart.</td>
<td width="33%" valign="top"><b>Never hit a limit mid-task</b><br>Auto-switch moves to another account before the one you're using runs out.</td>
</tr>
<tr>
<td valign="top"><b>Sound alerts</b><br>A chime, a Mac sound or a spoken alert when usage reaches your levels or an account is free again.</td>
<td valign="top"><b>One terminal, another account</b><br>Run Claude Code as a different account in one terminal while everything else stays as it is.</td>
<td valign="top"><b>Logins stay private</b><br>Kept in the macOS Keychain, never printed, and sent only to Anthropic.</td>
</tr>
</table>

## Or switch yourself, in one click

Click any account in the menu, and Claude Code moves to it. Open Claude Code windows pick up the switch by themselves.

<p align="center">
  <img src="docs/images/demo.gif" width="720" alt="An account is almost out at 92%. One click on another account in the Smart-Swap menu, and Claude Code switches to it.">
</p>

## Three looks

Pick one in **Settings › Menu style**. Each follows light and dark mode and your accent colour.

| Cards (default) | Compact | Rings |
|---|---|---|
| <img src="docs/images/menu-cards-dark.png" width="260" alt="Cards style"> | <img src="docs/images/menu-compact-dark.png" width="260" alt="Compact style"> | <img src="docs/images/menu-rings-dark.png" width="260" alt="Rings style"> |
| A card per account with a bar per window. | One slim row per account, like the Wi-Fi menu. | Rings for the active account, small rings for the others. |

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

Smart-Swap's chimes are made by the app itself from plain tones, so they're original. From the terminal: `smartswap alerts`.

## In the terminal

Everything in the menu, and more, is also in the `smartswap` command:

```sh
smartswap accounts        # every account with its usage
smartswap use 2           # switch to account 2
smartswap best            # switch to the account with the most room left
smartswap watch           # a live view of every account
smartswap run 3           # run Claude Code as account 3 in this terminal only
smartswap alerts on       # turn sound alerts on
```

**[See every command →](docs/commands.md)**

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

The tests never touch the real Keychain, the real home folder or the network. `SPEC.md` records how Claude Code behaves and how each fact was measured. The pictures and animations in `docs/images` are drawn with example accounts, using the app's own drawing code: `uv run python tools/render_menu.py docs/images` and `uv run python tools/render_readme.py docs/images` (needs ffmpeg).

## License

[MIT](LICENSE). Smart-Swap is not made by or affiliated with Anthropic.
