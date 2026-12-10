#!/bin/sh
# Install or update Smart-Swap and start its menu bar app.
#
#   curl -fsSL https://raw.githubusercontent.com/Ameerplus/Smart-Swap/main/install.sh | sh
#
# It installs uv (https://docs.astral.sh/uv/) first when it is missing.
# SMARTSWAP_SOURCE can point at another source, for example a local folder.
set -eu

SOURCE="${SMARTSWAP_SOURCE:-git+https://github.com/Ameerplus/Smart-Swap}"

say() { printf '%s\n' "$*"; }

if [ "$(uname -s)" != "Darwin" ]; then
    say "Smart-Swap runs on macOS only."
    exit 1
fi

if ! command -v claude >/dev/null 2>&1; then
    say "Note: Claude Code's 'claude' command was not found. Smart-Swap needs Claude Code,"
    say "installed and signed in once: https://docs.claude.com/en/docs/claude-code"
fi

PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
    say "Installing uv, which installs Smart-Swap and the Python it needs..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi

say "Installing Smart-Swap..."
uv tool install --force "$SOURCE"
uv tool update-shell >/dev/null 2>&1 || true

"$(uv tool dir --bin)/smartswap" menubar start

say ""
say "Done. Look for the ⇄ icon in the menu bar."
say "The account Claude Code uses is added by itself. Add more with Accounts › Sign in with another account…"
say "Open a new Terminal window to use the smartswap command."
