#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SDK_DIR="$SCRIPT_DIR/sdk"
VENV_DIR="$SCRIPT_DIR/venv"

export LD_LIBRARY_PATH="${SDK_DIR}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

if [ -d "$VENV_DIR" ]; then
    source "$VENV_DIR/bin/activate"
fi

python3 -u "$SCRIPT_DIR/main.py" "$@"
