#!/usr/bin/env bash
# igris-wrapper.sh — symlinked to ~/.local/bin/igris.
# Activates the managed venv and execs the real igris CLI.

IGRIS_HOME="${IGRIS_HOME:-$HOME/.igris}"
VENV="$IGRIS_HOME/.venv"

if [[ ! -d "$VENV" ]]; then
    echo "igris: venv not found at $VENV" >&2
    echo "Re-run the installer: curl -fsSL https://raw.githubusercontent.com/tonyb760/Igris/main/scripts/install/install.sh | bash" >&2
    exit 1
fi

exec "$VENV/bin/igris" "$@"
