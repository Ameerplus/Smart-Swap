# Smart-Swap terminal commands

Everything in the menu bar app, and more, is also in the `smartswap` command. Accounts can be given by **number** or by **short name**. Run `smartswap <command> --help` for details.

### See accounts and usage

| Command | Does |
|---|---|
| `smartswap` | Show the active account and its usage. |
| `smartswap accounts` | List every saved account with its usage. |
| `smartswap watch` | A live view of every account in the terminal, refreshed on the refresh interval. Ctrl-C to quit. |
| `smartswap hooks [install \| remove \| status]` | Count sessions that wait for you, or stop: adds or removes Smart-Swap's hook in Claude Code's settings. Nothing else there changes. |
| `smartswap hook` | Run by Claude Code's hook, in the background. Not for typing. |
| `smartswap statusline [--plain]` | One short line for Claude Code's status line, for example `⇄ Work  5h 72% · Week 38% · out in ~25 min`. Reads only saved figures: fast, no usage reads. `--plain` for no colours. |
| `smartswap --json` / `smartswap accounts --json` | The active account / every account as JSON, for scripts. Never includes logins. |

### Add and manage accounts

| Command | Does |
|---|---|
| `smartswap login [--email ADDRESS] [--sso] [--name NAME]` | Sign in with another account in the browser and save it. The active account stays as it is. Signing in again to a saved account updates it. |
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
| `smartswap best` | Switch to the enabled account with the highest priority; within it, one whose 5-hour room resets within 45 minutes with at least 20% left, then the one with the most room left. Says why. |
| `smartswap available` | Switch to the next enabled account that is under its limit. |

### Auto-switch, limits and priorities

| Command | Does |
|---|---|
| `smartswap auto [on \| off \| status]` | Turn auto-switch on or off, or show it. Auto-switch moves at the limit, or about 10 minutes ahead of it at your current pace. |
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
| `smartswap desktop [<account>]` | Open a Claude Desktop window of its own for that account (sign in to it there once), or list them. Known limit: a sign-in that goes through the browser returns to the main Claude Desktop, so it may not finish in the new window. |
| `smartswap tokens [--hours N]` | Tokens sent and received per prompt on this Mac, from Claude Code's own records. Default: the last 24 hours. |
| `smartswap export <file> [--account ACCOUNT]` | Save accounts, with their logins, to a file only you can read. Keep it private and delete it when done. |
| `smartswap import <file> [--force]` | Add accounts from an export file. `--force` replaces accounts that are already saved. |

### The app, settings and clean-up

| Command | Does |
|---|---|
| `smartswap menubar start` | Start the menu bar app now and at every login, and add Smart-Swap to Applications. Also restarts it after an update. |
| `smartswap menubar stop` / `smartswap menubar status` | Stop it (and stop starting it at login), or say whether it runs. |
| `smartswap config [set <name> <value>]` | Show the settings, or change one. |
| `smartswap purge [--yes]` | Remove all Smart-Swap data from this Mac, and Smart-Swap's hook from Claude Code's settings if it was turned on. Asks first. Claude Code stays signed in to the account it uses. |

[← Back to the README](../README.md)
