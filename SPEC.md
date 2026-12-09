# Smart-Swap — specification

Smart-Swap lets one person use several Claude accounts with Claude Code on a Mac. It switches the account Claude Code is signed in to, shows how much usage each account has left, and can switch on its own before an account runs out.

This is a new tool written from scratch. Do not copy code, names, messages, file formats or structure from any other account-switcher project. Facts about how Claude Code itself behaves are fine to use. They are listed under "Observed facts", and each one says how it was observed.

## Names

| Thing | Value |
|---|---|
| Product | Smart-Swap |
| Python package | `smartswap` |
| Command | `smartswap` |
| Data folder | `~/Library/Application Support/Smart-Swap/` |
| Saved logins | macOS Keychain, service `Smart-Swap`, one item per account (account = Claude account UUID) |
| Menu bar app | `/Applications/Smart-Swap.app`, bundle ID `com.ameerplus.smartswap` |
| Login item | LaunchAgent label `com.ameerplus.smartswap.menubar` |

## Version 1 scope (macOS only)

1. **Accounts:** save the account Claude Code is signed in to, list saved accounts, give one a short name, remove one.
2. **Switching:** switch Claude Code to a chosen account, to the next one, or to the one with the most room left.
3. **Usage:** read 5-hour, weekly and per-model (for example "Fable") usage for every saved account.
4. **Auto-switch:** when on, move to another account before the current one reaches a set limit (default 90%).
5. **Menu bar app:** the design below. It starts at login.
6. **Terminal commands:** the table below.

Later versions (not now): per-terminal sessions as a chosen account, folder-to-account mapping, a live terminal dashboard, Claude Desktop windows, export and import, JSON output, Windows and Linux.

## Terminal commands

| Command | Does |
|---|---|
| `smartswap` | Show the active account and its usage |
| `smartswap accounts` | List saved accounts with usage |
| `smartswap save [name]` | Save the account Claude Code is signed in to |
| `smartswap use <number or name>` | Switch to that account |
| `smartswap next` | Switch to the next saved account |
| `smartswap best` | Switch to the account with the most room left |
| `smartswap name <number> <name>` | Give an account a short name |
| `smartswap forget <number or name>` | Remove a saved account (asks first) |
| `smartswap auto on / off / status` | Turn auto-switch on or off, or show it |
| `smartswap limit <percent>` | Set the auto-switch limit |
| `smartswap menubar start / stop / status` | Run the menu bar app, now and at login |

Messages are short and plain. Errors say what happened and what to do next.

## Menu bar design (the author's own)

The approved mock-up is `design/menu-design.html`, and the app icon is `design/AppIcon.icns`.

- **Title:** a thin-line ⇄ symbol drawn as an image, then the active account's figures, for example `18% · 22% · Fable 25%`. All three figures stay.
- **Icon colour:** the highest of the active account's live figures (5-hour, weekly, every per-model one) decides it. Under 70%: plain template image, so macOS colours it like other menu bar icons. 70–89%: orange. 90% or more: red. A figure whose reset time has passed does not count.
- **Menu:** one block per account: bold heading (number, name, email, "Active" on the current one), then one line per usage window. Each line has a label (5-hour, Weekly, model name), a rounded bar coloured green under 70%, orange at 70–89% and red at 90% or more, the percentage, and "resets in 2h 43m". Click a block to switch to that account.
- Below the accounts: Switch to best, Next account, Refresh. Then Auto-switch (with a tick when on), Settings, Quit.

## Observed facts about Claude Code (version 2.1.332, this Mac, 2026-12-09)

Observed by reading names and labels only, never secret values.

- The login is one Keychain item of class `genp` in the login keychain, with service `Claude Code-credentials`.
- Its value is JSON with two top-level keys:
  - `claudeAiOauth`: `accessToken`, `refreshToken`, `expiresAt`, `refreshTokenExpiresAt`, `scopes`, `subscriptionType`, `subscriptionTypeSource`, `rateLimitTier`.
  - `mcpOAuth`: the person's MCP connector logins.
- `~/.claude.json` holds `oauthAccount` with, among others: `accountUuid`, `emailAddress`, `displayName`, `organizationUuid`, `organizationName`, `organizationType`, `billingType`, `seatTier`. The file has many other keys that belong to Claude Code.

Not yet confirmed. Measure before relying on these:
- the usage endpoint, its headers and its response shape;
- how access tokens are refreshed, and whether a refresh replaces the refresh token;
- whether a running Claude Code picks up a switched login, and how quickly.

Record each answer here with how it was measured.

## Safety rules (logins are at stake)

1. **Switch only `claudeAiOauth`.** Never change or drop `mcpOAuth`. Merge into the live JSON; never replace the whole value.
2. **Save before switching away.** Re-read the live login and store it for the outgoing account first, because Claude Code may have refreshed it.
3. **In `~/.claude.json`, write only `oauthAccount`.** Read, change that one key, then write atomically to a temp file in the same folder and rename. Keep every other key exactly as it was.
4. **Never print or log a token.** Describe its state instead, for example "expires in 3h".
5. **Never refresh the active account's token.** Claude Code owns it.
6. **One writer at a time.** Take a lock around every switch.
7. **Tests never touch the real Keychain or the real home folder.** Use a fake Keychain and a temporary home from the first test onward.

## Build rules

- Python 3.12 or newer, installed with `uv tool install`.
- Few dependencies. The menu bar uses PyObjC through `rumps`. Package the app as a proper .app bundle.
- Tests: `uv run pytest`. Each module gets a test file.
