#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SDK_DIR="$SCRIPT_DIR/sdk"
VENV_DIR="$SCRIPT_DIR/venv"

export LD_LIBRARY_PATH="${SDK_DIR}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

if [ -d "$VENV_DIR" ]; then
    source "$VENV_DIR/bin/activate"
fi

if [ -x "$VENV_DIR/bin/python" ]; then
    # Fail fast with a clear hint if the Qt xcb plugin can't load due to missing system libs.
    # (Most commonly: libxcb-xinerama0 on Ubuntu/Debian.)
    QXCB_SO="$($VENV_DIR/bin/python - <<'PY'
import os
from PyQt5.QtCore import QLibraryInfo
plugins = QLibraryInfo.location(QLibraryInfo.PluginsPath)
print(os.path.join(plugins, 'platforms', 'libqxcb.so'))
PY
)"
    if command -v ldd >/dev/null 2>&1 && [ -f "$QXCB_SO" ]; then
        if ldd "$QXCB_SO" 2>/dev/null | grep -q 'libxcb-xinerama\.so\.0 => not found'; then
            echo "ERROR: Missing system library libxcb-xinerama.so.0 (Qt xcb platform plugin dependency)." >&2
            echo "Fix (Ubuntu/Debian): sudo apt-get install libxcb-xinerama0" >&2
            exit 1
        fi
    fi
    "$VENV_DIR/bin/python" -u "$SCRIPT_DIR/main.py" "$@"
else
    python3 -u "$SCRIPT_DIR/main.py" "$@"
fi
