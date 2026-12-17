<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/banner-dark.png">
    <img src="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/banner-light.png" width="600" alt="Smart-Swap. Every Claude account. One menu bar.">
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
  <a href="https://github.com/Ameerplus/Smart-Swap/blob/main/docs/commands.md"><b>Commands</b></a> ·
  <a href="#how-it-works"><b>How it works</b></a>
</p>

<h3 align="center">Hit your Claude limit mid-task? Smart-Swap keeps you working.</h3>

<p align="center">
  <img src="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/demo-auto.gif" width="720" alt="Work's usage climbs to 90%. A chime sounds, and Smart-Swap moves Claude Code to the Personal account by itself, with no click.">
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
<td width="33%" valign="top"><b>Every account at a glance</b><br>5-hour, weekly and per-model usage for each account, in green, orange and red, with one plain sentence and the time until each resets.</td>
<td width="33%" valign="top"><b>Switch in one click</b><br>Click an account and Claude Code moves to it. Open windows pick it up by themselves, with no restart.</td>
<td width="33%" valign="top"><b>Never hit a limit mid-task</b><br>Smart-Swap sees the limit coming at your current pace and moves you before it arrives.</td>
</tr>
<tr>
<td valign="top"><b>Sound alerts</b><br>A chime, a Mac sound or a spoken alert when usage reaches your levels or an account is free again.</td>
<td valign="top"><b>One terminal, another account</b><br>Run Claude Code as a different account in one terminal while everything else stays as it is.</td>
<td valign="top"><b>Logins stay private</b><br>Kept in the macOS Keychain, never printed, and sent only to Anthropic.</td>
</tr>
</table>

## Coming soon

The same at-a-glance usage and one-click switching for **OpenAI Codex** and **Cursor** accounts. Want it sooner, or another tool? [Open an issue](https://github.com/Ameerplus/Smart-Swap/issues) and say which.

## It thinks ahead

<img src="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/menu-cards-light.png" width="330" align="right" alt="The Cards menu: all three accounts will last until the weekly reset; Work, the active account, is out in about 32 minutes at this pace with 2 sessions working, 1 waiting and 1 idle; Personal should be used first; Client frees up in 41 minutes.">

- **Knows when you'll run out.** It measures how fast you're using an account and says *At this pace, out in ~32 min*: orange, or red under half an hour.
- **Adds up all your accounts.** One line says whether they'll last until the weekly reset at this week's pace: *You will make it to the reset, Sat 5pm*, or *Runs out Fri 9pm, before the reset*.
- **Moves before the limit.** Auto-switch moves you when your pace says the limit is about 10 minutes away, not only once it's reached.
- **Catches a limit the moment it happens.** When Claude Code says *You've hit your session limit*, Smart-Swap switches within seconds and tells you to type `continue`. With auto-switch off, it tells you which account has room instead.
- **Uses room before it's lost.** When another account's 5-hour window resets soon with room left, **Switch to best** picks it first, and its card says *Use it first*.
- **Shows when accounts free up.** When an account is at its limit, a timeline shows when each one can be used again.
- **Counts your Claude Code sessions.** Small pills in each account's card: *3 working · 1 waiting · 10 idle*, so you know what a switch affects.
- **Explains itself.** Every switch says why, for example *Switched to Personal: Work's 5-hour reached 91%*. **Recent switches** lists the reasons, and the auto-switch row counts how many times Smart-Swap kept you working this week.
- **Lives in Claude Code's status line too.** See [below](#in-claude-codes-status-line).

<br clear="right">

## Or switch yourself, in one click

Click any account in the menu, and Claude Code moves to it. Open Claude Code windows pick up the switch by themselves.

<p align="center">
  <img src="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/demo.gif" width="720" alt="An account is almost out at 92%. One click on another account in the Smart-Swap menu, and Claude Code switches to it.">
</p>

## Three looks

Pick one in **Settings › Menu style**. Each follows light and dark mode and your accent colour.

| Cards (default) | Compact | Rings |
|---|---|---|
| <img src="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/menu-cards-dark.png" width="260" alt="Cards style"> | <img src="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/menu-compact-dark.png" width="260" alt="Compact style"> | <img src="https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/docs/images/menu-rings-dark.png" width="260" alt="Rings style"> |
| A large card for the active account, a slim row for each other one. | One slim row per account, like the Wi-Fi menu. | Rings for the active account, small rings for the others. |

All three fill in as the menu opens, and a clicked account shows a spinner until Claude Code has moved.

## First setup

1. **Look for the ⇄ icon** in your menu bar. The account Claude Code is using now is added by itself within a few seconds.
2. **Add your other accounts:** click the icon › **Accounts › Sign in with another account…**. Your browser opens; sign in with the other account. The account you're using stays as it is.
3. **Switch** by clicking an account.

Optional: turn on **Auto-switch** in the menu, and **Sound alerts** in **Settings**.

> macOS may ask once whether Smart-Swap can use an item in your Keychain. Choose **Always Allow**.

---

## The menu bar app

**The title** shows the ⇄ icon inside a ring, then the active account's figures, for example `20% · 18% · Fable 6%`: the 5-hour window, the weekly window, and each per-model window. **The ring** fills with the highest of them: green under 70%, orange from 70%, red from 90%. A small orange dot means a Claude Code session is waiting for you. The arrows turn while Smart-Swap switches.

**The menu**, from top to bottom. Rest the pointer on any option to see what it does.

| Part | What it does |
|---|---|
| **Claude accounts** · Updated … | When usage was last read. Status messages appear here, for example *Switched to Personal: most room left.* |
| **This week, all accounts** | Every account's weekly room added up against this week's pace: *You will make it to the reset, Sat 5pm*, or *Runs out Fri 9pm, before the reset*. A bar shows each account's room in its colour, with a mark at what the rest of the week needs. |
| **The active account** | A large ring with its highest figure, one plain sentence (*Plenty of room*, *Getting low*, *Almost out*, or *At this pace, out in ~32 min*), when it resets, a thin line of the last 5 hours, and a bar per usage window. From 85% its outline glows, orange, then red from 90%. Bars, rings and numbers fill in as the menu opens. |
| **Sessions** | Small pills in an account's card: how many Claude Code sessions are *working*, *waiting* for you, or *idle* on it. *Waiting* needs **Settings › Count waiting sessions**, which asks before adding a small hook to Claude Code's settings. |
| **Other accounts** | One row each: name, one plain sentence (*Lots of room · 92% left*, *Use it first · resets in 24m*, *At its limit · frees up in 41m*) and a small ring. Click a row to switch: it shows a spinner, the arrows in the menu bar icon turn, and the menu closes when Claude Code has moved. |
| **Frees up timeline** | Shown when an account is at its limit: when each one can be used again, on a track of the next 5 hours. |
| **Switch to best** | Switch to the enabled account with the highest priority; within it, an account whose room would soon go unused, then the one with the most room left. |
| **Switch to next** | Switch to the next enabled account. |
| **Refresh** | Read every account's usage now. |
| *Line under the buttons* | Says what will happen, for example *Best now: Personal, most room left.* Point at a button to see what it does. |
| **Auto-switch at 90%** | On or off. While on, Smart-Swap switches away from the active account when it reaches its limit, or when your pace says it will within about 10 minutes, or as soon as Claude Code reports a limit. The line under it says what it does, and counts the times it kept you working this week. |
| **Accounts ›** | **Next account with room** · **Sign in with another account…** · **Use Claude Code's current account** · **Paste a setup token…** · **Skip when switching ›** · **Forget an account ›** (asks first) · **Save the current login again** · **Recent switches ›** (each with its reason, for example `14:26  Work → Personal · 5-hour reached 91%`) |
| **Settings ›** | See [Settings](#settings). |
| **Quit Smart-Swap** | ⌘Q. |

### Settings

| Setting | Choices | Default |
|---|---|---|
| Menu style › | Cards, Compact, Rings | Cards |
| Menu bar shows › | Usage ring (on/off) · Account name (on/off) · No figures, 5-hour only, Weekly only, 5-hour and weekly · Model figures (on/off) | Usage ring, 5-hour and weekly, with model figures |
| Read usage every › | 30 seconds, 1 minute, 5 minutes | 1 minute |
| Auto-switch › | On (on/off) · At 80%, 90%, 95%, 98% · Also when Claude Code hits a limit (on/off) | off, at 90%, limits caught |
| Sound alerts › | See [Sound alerts](#sound-alerts) | off |
| Count waiting sessions | on, off (asks first; adds or removes Smart-Swap's hook in `~/.claude/settings.json`) | off |
| Open at login | on, off | on |

The same settings from the terminal: `smartswap config`, and `smartswap config set <name> <value>` with `menu-style`, `show-ring`, `show-name`, `title`, `show-models`, `refresh`, `auto-switch`, `catch-limits` or `limit`.

### Sound alerts

Turn them on in **Settings › Sound alerts › Sound alerts on**. They are off until you do.

| Option | Choices |
|---|---|
| **When** | Usage reaches a level · Auto-switch moves to another account · An account can be used again · A login has ended · Every account is at its limit · A session is waiting for you |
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
smartswap statusline      # one line for Claude Code's status line
```

**[See every command →](https://github.com/Ameerplus/Smart-Swap/blob/main/docs/commands.md)**

### In Claude Code's status line

`smartswap statusline` prints one short line, in colour:

```text
⇄ Work  5h 72% · Week 38% · out in ~25 min
```

It reads only the figures the menu bar app already saved, so it is fast and adds no usage reads. To show it at the bottom of Claude Code, add this to `~/.claude/settings.json`:

```json
{
  "statusLine": { "type": "command", "command": "~/.local/bin/smartswap statusline" }
}
```

If you already have a status line, call `smartswap statusline` from your own script instead. Add `--plain` for no colours.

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
- To catch limits, it reads only the new lines Claude Code adds to its session files in `~/.claude/projects`, looking for the limit message. It never writes there.
- To count sessions, it lists running `claude` processes, their folders and when their session files last changed. With Count waiting sessions on, Claude Code runs `smartswap hook` in the background when a session finishes or asks for approval; the hook keeps only the time, the session's file name and Claude Code's short message.
- Logins are never printed, logged, or sent anywhere except to Anthropic.

## Where Smart-Swap keeps things

| What | Where |
|---|---|
| Saved logins | macOS Keychain, service `Smart-Swap`, one item per account |
| Accounts, settings, switch history, folder links, latest usage figures, the last 8 hours of usage readings (for the forecast) | `~/Library/Application Support/Smart-Swap/` |
| Terminals run as another account | `~/Library/Application Support/Smart-Swap/run/` |
| Claude Desktop windows per account | `~/Library/Application Support/Smart-Swap/desktop/` |
| Smart-Swap's chimes | `~/Library/Application Support/Smart-Swap/sounds/` |
| Menu bar app | `/Applications/Smart-Swap.app` |
| Opening at login | `~/Library/LaunchAgents/com.ameerplus.smartswap.menubar.plist` |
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

`purge` removes saved logins, settings, the menu bar app, its login item, and Smart-Swap's hook in Claude Code's settings if you turned it on. Claude Code stays signed in to the account it uses.

---

## Known limits

- **The active account's figures can be a few minutes old.** Claude Code reads the same usage figures itself from every open window, and Anthropic sometimes asks Smart-Swap to read less often. Smart-Swap then waits and keeps the last figures, and says "Last read 6m ago" once they're more than 5 minutes old.
- **Setup-token accounts** (from `claude setup-token`) can switch and run, but their usage can't be read, so the title shows a dash while one is active.
- **Connector logins in `smartswap run`.** A terminal run as another account has its own connector (MCP) logins, so connectors that need a sign-in ask once per account. They're remembered after that.
- **Each sign-in has a final end date** (about two weeks after signing in). Smart-Swap renews saved logins, but renewing doesn't move that date. When an account says "This login has ended", sign in to it again with **Accounts › Sign in with another account…**.

## Troubleshooting

| You see | Do this |
|---|---|
| No ⇄ icon in the menu bar | Run `smartswap menubar status`, then `smartswap menubar start`. On a Mac with a notch, a long title can hide behind the notch: turn off **Menu bar shows › Account name** or pick fewer figures there. |
| `smartswap: command not found` | Run `uv tool update-shell`, then open a new Terminal window. |
| "Login expired. It is renewed on its own" | Wait a minute and click **Refresh**. |
| "This login has ended" | Sign in again: **Accounts › Sign in with another account…**, with that account. |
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

[MIT](https://github.com/Ameerplus/Smart-Swap/blob/main/LICENSE). Smart-Swap is not made by or affiliated with Anthropic.
