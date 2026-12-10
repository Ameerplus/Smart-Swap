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
| `smartswap best` | Switch to the best account: highest priority, then room that would soon go unused, then the most room left |
| `smartswap name <number> <name>` | Give an account a short name |
| `smartswap forget <number or name>` | Remove a saved account (asks first) |
| `smartswap auto on / off / status` | Turn auto-switch on or off, or show it |
| `smartswap limit <percent>` | Set the auto-switch limit |
| `smartswap menubar start / stop / status` | Run the menu bar app, now and at login |
| `smartswap statusline [--plain]` | One line for Claude Code's status line, from saved figures only |

Messages are short and plain. Errors say what happened and what to do next.

## Menu bar design (the author's own)

The approved mock-up is `design/menu-design.html`, and the app icon is `design/AppIcon.icns`.

- **Title:** a thin-line ⇄ symbol drawn as an image, then the active account's figures, for example `18% · 22% · Fable 25%`. All three figures stay.
- **Usage ring (default on, Menu bar shows › Usage ring):** a thin ring around smaller ⇄ arrows fills with the highest live figure, green under 70%, orange 70–89%, red 90% or more; the arrows turn while Smart-Swap switches. With the ring off, the icon follows the colour rule below.
- **Icon colour:** the highest of the active account's live figures (5-hour, weekly, every per-model one) decides it. Under 70%: plain template image, so macOS colours it like other menu bar icons. 70–89%: orange. 90% or more: red. A figure whose reset time has passed does not count.
- **Menu style:** Cards (default), Compact or Rings, chosen in Settings. All show the same information.
- **Cards:** a header ("Claude accounts", when usage was read, any status message); the active account as a large card: initial, name, email and plan, **Active**; a 72 pt ring with the highest live window's figure and label; one sentence with a coloured dot (Plenty of room under 70%, Getting low 70–89%, Almost out 90%+, or the run-out forecast), a second line (when that window resets, or the pace), a thin line of that window over the last 5 hours (only with 3+ readings over 10+ minutes), then a bar per window (label, bar, percentage, reset). From 85% its outline glows, orange, then red from 90%. Then "Other accounts": one row each with initial, name, one coloured sentence (In use in a terminal, Skipped when switching, At its limit · frees up in …, Use it first · resets in …, Lots of room · N% left, or N% left · resets in …), a small ring and the figure; a pill only for Disabled, In a terminal or Switching. Clicking a row keeps the menu open with a spinner until the switch is done.
- **Motion (every style):** bars, rings, numbers and the trend line fill in over 0.8 s each time the menu opens; the active card's outline glows from 85%, orange, then red from 90% (Cards and Rings); clicking another account keeps the menu open with a spinner on its row until the switch is done; the icon's arrows turn while a switch runs and make a half turn after an auto-switch. Nothing moves when the Mac's Reduce motion setting is on. Pictures and a menu built while closed always show the full values.
- Below the accounts: **Switch to best**, **Switch to next** and **Refresh** as buttons, with a grey line under them that says what will happen ("Best now: Personal, most room left."); pointing at a button says what it does; the auto-switch switch ("Auto-switch at 90%"); **Accounts ›**, **Settings ›**, **Quit Smart-Swap**.
- **Accounts ›:** Next account with room; Sign in with another account…; Use Claude Code's current account; Paste a setup token…; Skip when switching › (one item per account); Forget an account › (asks first); Save the current login again; Recent switches › (a line with how many times Smart-Swap kept you working this week, then lines such as `14:26  Work → Personal  ·  5-hour reached 91%`, newest first).
- **Settings ›:** Menu style › (Cards, Compact, Rings); Menu bar shows › (Account name; No figures, 5-hour only, Weekly only, 5-hour and weekly; Model figures); Read usage every › (30 seconds, 1 minute, 5 minutes); Auto-switch › (On; At 80%, 90%, 95%, 98%; Also when Claude Code hits a limit); Sound alerts ›; Open at login.
- **Smart lines (Compact, Rings):** *5-hour runs out in ~32 min at this pace* (orange; red within 30 minutes) when the pace over the last 45 minutes says it runs out before it resets, and *Use it first* (green) on another account whose 5-hour room would otherwise go unused. Compact shows them short after the name; Rings shows the forecast under the rings. In Cards, the same facts are in the sentences above.
- **Tooltips:** every option has a short plain tooltip saying what it does (menu_model.TIPS); the button row's tooltip follows the button under the pointer.
- **This week, all accounts (runway):** at the top, when two or more accounts have a weekly figure: room added up, pace = each account's weekly figure over the time since its week began (only after a day), compared with the first weekly reset. Times that are guesses are rounded to the hour.
- **Sessions:** running `claude` processes with a terminal (`ps`, `lsof`); the account from CLAUDE_CONFIG_DIR (smartswap run), else the active login; working if the session file changed in the last 60 s. Shown as pills (working green, waiting orange, idle grey) in the account's card. Waiting comes from Smart-Swap's Claude Code hook (Stop, PermissionRequest, Notification; async), turned on in Settings › Your turn alerts after asking; a finished turn counts as waiting for 10 minutes or until the session writes again. Waiting sessions get orange rows (max 3, then +N more) and a dot on the icon; a click brings the app forward, and the tab in Terminal and iTerm.
- **Frees up timeline:** between the accounts and the buttons, only when an account is at its limit: "Client frees up in 41m · Work in 2h 16m", then a track of the next 5 hours with each account's initial where it frees up.

## Observed facts about Claude Code (version 2.1.332, this Mac, 2026-12-09)

Observed by reading names and labels only, never secret values.

- The login is one Keychain item of class `genp` in the login keychain, with service `Claude Code-credentials`.
- Its value is JSON with two top-level keys:
  - `claudeAiOauth`: `accessToken`, `refreshToken`, `expiresAt`, `refreshTokenExpiresAt`, `scopes`, `subscriptionType`, `subscriptionTypeSource`, `rateLimitTier`.
  - `mcpOAuth`: the person's MCP connector logins.
- `~/.claude.json` holds `oauthAccount` with, among others: `accountUuid`, `emailAddress`, `displayName`, `organizationUuid`, `organizationName`, `organizationType`, `billingType`, `seatTier`. The file has many other keys that belong to Claude Code.

- The login item's account attribute (`acct`) is the macOS user name. Smart-Swap reads it from the item instead of assuming it.

### Usage endpoint (measured 2026-12-09, Claude Code 2.1.332)

How it was found: the installed Claude Code 2.1.332 binary contains the path `/api/oauth/usage`, the base URL `https://api.anthropic.com`, the beta value `oauth-2025-04-20` and the field names `five_hour`, `seven_day`, `utilization` and `resets_at`. The source is the installed binary only; public documentation was not searched.

How it was confirmed: one GET, made from a Python script that read the live access token from the Keychain in-process. Headers: `Authorization: Bearer <token>`, `anthropic-beta: oauth-2025-04-20`, `Accept: application/json`. The token was valid for another 162 minutes. Only the response's shape, numbers and timestamps were printed.

What came back: status 200 and a JSON object.
- `five_hour` and `seven_day` are objects with `utilization` (a percent from 0 to 100, for example 14.0), `utilization_precise` (13.4) and `resets_at` (ISO 8601 with offset, for example `2026-12-09T15:00:00.436780+00:00`).
- `limits` is a list. Each entry has `kind`, `group`, `percent`, `percent_precise`, `resets_at`, `is_active` and `scope`. On a per-model limit, `scope.model.display_name` holds the model name, which is a 5-letter name on this account. Session and weekly entries have `scope: null`. Smart-Swap reads per-model windows from these entries.
- `seven_day_opus`, `seven_day_sonnet` and about 25 other keys were `null`. `extra_usage`, `spend`, `seven_day_breakdown` and `weekly_scoped_shares` hold spend and breakdown details that Smart-Swap does not use.

### Writing the Keychain item (Claude Code 2.1.332 binary and a scratch keychain)

- Claude Code writes its item with `security -i`, passing the command on stdin. When the command is too long, it falls back to `security add-generic-password -U -a <acct> -s <service> -X <hex>` on the command line. The binary also has code for an overflow item ("slot", "pointer"). On this Mac the live item held only `claudeAiOauth` and `mcpOAuth`, about 39 KB.
- Tested on a throwaway keychain file, never the login keychain: one `security -i` line may be at most 4096 characters. Longer lines fail with "unknown command". `-X <hex>` on the command line worked for a 40 KB value. `find-generic-password -w` prints a value that contains a newline as hex.

### Renewing a saved login (measured 2026-12-09, Claude Code 2.1.332)

How it was found: the installed binary sends `POST https://platform.claude.com/v1/oauth/token` with a JSON body `grant_type: "refresh_token"`, `refresh_token`, `client_id` (`9d1c250a-e61b-44d9-88ed-5944d1962f5e`) and `scope` (the scopes joined by spaces), header `Content-Type: application/json`, no redirects.

How it was confirmed: one request for a saved account that was not the active one, from a Python script that printed only status codes, yes/no answers and durations. No retry.

What came back: status 200 in 0.5 s. Keys `access_token`, `refresh_token`, `expires_in`, `refresh_token_expires_in`, `scope`, `token_type`, `token_uuid`, `account`, `organization`.
- The refresh token was replaced. Treat every renewal that way: the old copy must be thrown away and the new one saved at once. Any other copy of the old refresh token (for example in another tool) stops being useful.
- The old access token stops working straight away: the usage endpoint answered 401 for it after the renewal, and 200 before.
- The new access token lasts 8 hours (`expires_in` 28800).
- `refresh_token_expires_in` was 13.52 days, the same as the time left before the renewal. A renewal does not move the refresh token's end date, so an account needs a fresh sign-in by then (seen once; check again after a later sign-in).
- `scope` came back unchanged.

### Switching while Claude Code is open (measured 2026-12-09, Claude Code 2.1.332)

How it was found: the installed binary saves a renewed login with a compare-and-swap. Under a lock it re-reads the Keychain item and writes the new tokens only if the stored `claudeAiOauth.refreshToken` is still the one it sent (or empty). Otherwise it keeps the stored login ("adopted sibling") and reloads it. After a renewal it merges profile fields into the `oauthAccount` it reads from `~/.claude.json` at that moment.

How it was confirmed, with many Claude Code windows open: Smart-Swap switched from account 3 to account 2. The author sent a message in a window that was open before the switch, and it answered without an error. Account 3's 5-hour figure did not move (1.3 before and after), so that window no longer used account 3. Eight minutes later, Anthropic's profile endpoint still said the Keychain login belonged to the account `~/.claude.json` named. Every saved copy belonged to its own account, and the connector logins were kept. Smart-Swap then switched back to account 3 with the same result.

What this means:
- An open window picks up a switch. It does not write the old account's login back over the new one, so one account's login is not filed under another's UUID.
- Usage reads can be refused with status 429 when they come too often (seen during this test, which made extra reads). The menu keeps the last figures it had when a read fails.

### Signing in to another account (measured 2026-12-09, Claude Code 2.1.332)

How it was found: the installed binary names its Keychain item `Claude Code` + `-credentials` + a suffix. With `CLAUDE_CONFIG_DIR` set, the suffix is `-` and the first 8 hex digits of the SHA-256 of the folder path (NFC). It then writes `oauthAccount` to `<folder>/.claude.json`. `claude auth login` takes `--email` and `--sso`.

How it was confirmed: the author chose the menu's sign-in item and signed in as an account that was already saved. Before and after, a one-way fingerprint of the live Keychain value was identical, and `~/.claude.json` still named the active account. The saved copy of the signed-in account was replaced. Anthropic's profile endpoint (`account.email`) said the new login belonged to that account, and usage read with it. The temporary folder and Keychain item were gone afterwards.

### Setup-token accounts (measured 2026-12-09, Claude Code 2.1.332)

How it was found: `claude setup-token` signs in through the browser, then prints the token in the terminal ("Your OAuth token (valid for 1 year)", starting `sk-ant-oat`) and says to use it as `CLAUDE_CODE_OAUTH_TOKEN`. It has no refresh token, and its scope is `user:inference` only.

How it was confirmed: the author added such a token as a Smart-Swap account. Running `claude setup-token` did not change the live login (one-way fingerprint equal before and after). Smart-Swap switched to the token account, the author sent a message from another open window and it answered normally, and a switch back to the previous account held (Keychain, `~/.claude.json` and the connector logins all matched).

Limits: usage cannot be read for such an account, and the menu bar title shows a dash while one is active.

### Running one terminal as another account (measured 2026-12-09, Claude Code 2.1.332)

How it was confirmed: the author ran `smartswap run 1` in a new Terminal window. In that window `/status` showed account 1, while this session still showed the active account. A message there got a normal answer. While it ran, a one-way fingerprint of the live Keychain value was unchanged, and account 1 was checked out to its run folder. After `/exit`, account 1 was checked back in: its saved login worked (Anthropic's profile endpoint named the right account), the run folder's Keychain item held no Claude login, and its connector logins were kept for next time.

Known limit: a run folder has its own connector (MCP) logins, so connectors that need a sign-in ask once per account. They are not copied from the main login, because two holders of one renewable login break each other.

### Claude Desktop windows per account (measured 2026-12-09, Claude Desktop 18.35363.2)

How it was found: the app's code warns that signed builds ignore `CLAUDE_USER_DATA_DIR`. How it was confirmed: `open -n -a Claude --args --user-data-dir=<folder>` started a separate copy that filled the new folder and showed the sign-in screen ("Get started"). The default Claude Desktop was not used.

Known limit (seen 2026-12-10): signing in there through the browser did not finish. The browser hands the result back with a `claude://` link, and macOS gives that link to one copy of the app, not to the window that asked. The app's log showed the sign-in start in the browser and a login callback being ignored as a repeat. Not yet tried: signing in while the extra window is the only Claude Desktop running.

### Who else reads usage (found 2026-12-09, Claude Code 2.1.332)

The installed binary reads the same usage endpoint itself ("fetchUtilization", including `?at_wall=1&skip_spend=1`) with the live login, and remembers each answer in memory for a while. With many Claude Code windows open on the active account, Anthropic's "too often" limit for that one login fills up, so Smart-Swap's reads of the active account are refused now and then, while the other accounts are not. Claude Code does not store the figures on disk, so Smart-Swap cannot reuse them. Smart-Swap waits as described in `usage_cache.py` and shows the last figures; it notes their age only once they are 5 minutes old.

### Limit messages in Claude Code's session files (found 2026-12-10, Claude Code 2.1.332)

When an account hits a limit, Claude Code adds an assistant line to the session's file in `~/.claude/projects/<folder>/<session>.jsonl` with `"isApiErrorMessage": true`, `"error": "rate_limit"`, `"apiErrorStatus": 429`, a `timestamp`, and the message as text, for example "You've hit your session limit · resets 4pm", "You've hit your weekly limit", "You've reached your Fable limit" or "You've hit your monthly spend limit". In 341 error lines on this Mac, every `rate_limit` line was a limit of this kind. Smart-Swap's limit catcher reads only lines added after it started, ignores lines older than 5 minutes, and ignores a line written within a minute after a switch, when a session may not have picked up the new login yet.

### Not yet confirmed

Nothing open at the moment. Record each new answer here with how it was measured.

## Safety rules (logins are at stake)

1. **Switch only `claudeAiOauth`.** Never change or drop `mcpOAuth`. Merge into the live JSON; never replace the whole value.
2. **Save before switching away.** Re-read the live login and store it for the outgoing account first, because Claude Code may have refreshed it.
3. **In `~/.claude.json`, write only `oauthAccount`.** Read, change that one key, then write atomically to a temp file in the same folder and rename. Keep every other key exactly as it was.
4. **Never print or log a token.** Describe its state instead, for example "expires in 3h".
5. **Never refresh the active account's token.** Claude Code owns it. Smart-Swap renews only the saved logins of accounts that are not active, as described in "Renewing a saved login".
6. **One writer at a time.** Take a lock around every switch.
7. **Tests never touch the real Keychain or the real home folder.** Use a fake Keychain and a temporary home from the first test onward.

## Build rules

- Python 3.12 or newer, installed with `uv tool install`.
- Few dependencies. The menu bar uses PyObjC (`pyobjc-framework-Cocoa`) directly. AppKit loads only for `smartswap menubar run`. Package the app as a proper .app bundle.
- Tests: `uv run pytest`. Each module gets a test file.
