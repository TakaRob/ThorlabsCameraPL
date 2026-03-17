#!/usr/bin/env bash
set -euo pipefail

RULES_FILE="/etc/udev/rules.d/99-thorlabs.rules"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SDK_DIR="$SCRIPT_DIR/sdk"
PYTHON_SDK_DIR="$SCRIPT_DIR/thorlabs_tsi_sdk"
VENV_DIR="$SCRIPT_DIR/venv"

echo "=== Thorlabs CS165CU One-Time Setup ==="
echo ""

# --- Step 0: Install system dependencies (best-effort) ---
# The PyQt5 wheels bundle Qt, but the X11 platform plugin (xcb) still relies on
# a few distro-provided libxcb* runtime libraries.
echo "[0/6] Checking system dependencies for the Qt GUI..."
if command -v apt-get >/dev/null 2>&1; then
    echo "  Detected apt-get. Installing Qt xcb runtime deps (best-effort)..."
    set +e
    sudo apt-get update
    sudo apt-get install -y libxcb-xinerama0 >/dev/null 2>&1
    status=$?
    set -e
    if [ $status -eq 0 ]; then
        echo "  OK: libxcb-xinerama0 installed (or already present)."
    else
        echo "  WARNING: Could not install libxcb-xinerama0 via apt-get."
        echo "  If you see: 'Could not load the Qt platform plugin \"xcb\"', install it manually:"
        echo "    sudo apt-get install libxcb-xinerama0"
    fi
else
    echo "  apt-get not found; skipping system dependency install."
    echo "  If you see: 'Could not load the Qt platform plugin \"xcb\"', install libxcb-xinerama (distro package)."
fi
echo ""

# --- Step 1: Extract SDK zip if present ---
echo "[1/6] Checking for SDK zip archive..."

ZIP_FILE=$(find "$SCRIPT_DIR" -maxdepth 1 -name '*.zip' -print -quit 2>/dev/null)

if [ -n "$ZIP_FILE" ]; then
    echo "  Found: $(basename "$ZIP_FILE")"
    EXTRACT_DIR=$(mktemp -d)
    unzip -q "$ZIP_FILE" -d "$EXTRACT_DIR"

    # Find the 64-bit .so files wherever they are in the extracted tree
    SO_SOURCE=$(find "$EXTRACT_DIR" -type d -name 'Native_64_lib' -print -quit 2>/dev/null)
    if [ -z "$SO_SOURCE" ]; then
        SO_SOURCE=$(find "$EXTRACT_DIR" -type f -name 'libthorlabs_tsi_camera_sdk.so' -printf '%h\n' -quit 2>/dev/null)
    fi

    if [ -n "$SO_SOURCE" ]; then
        mkdir -p "$SDK_DIR"
        cp "$SO_SOURCE"/*.so "$SDK_DIR"/
        echo "  Extracted $(ls "$SDK_DIR"/*.so 2>/dev/null | wc -l) .so files into sdk/"
    else
        echo "  WARNING: Could not find Native_64_lib in the zip. Please extract manually."
    fi

    # Find and copy Python SDK source files
    PY_SOURCE=$(find "$EXTRACT_DIR" -type d -name 'source' -path '*/Python_Toolkit/*' -print -quit 2>/dev/null)
    if [ -n "$PY_SOURCE" ]; then
        mkdir -p "$PYTHON_SDK_DIR"
        cp "$PY_SOURCE"/*.py "$PYTHON_SDK_DIR"/
        touch "$PYTHON_SDK_DIR/__init__.py"
        echo "  Extracted Python SDK bindings into thorlabs_tsi_sdk/"
    fi

    rm -rf "$EXTRACT_DIR"
    echo "  Cleanup done."
else
    echo "  No zip found in $SCRIPT_DIR — skipping extraction."
    echo "  (If sdk/ already has .so files, that's fine.)"
fi
echo ""

# --- Step 2: Verify SDK .so files exist ---
echo "[2/6] Checking SDK shared libraries..."

SO_COUNT=$(find "$SDK_DIR" -maxdepth 1 -name '*.so' 2>/dev/null | wc -l)
if [ "$SO_COUNT" -eq 0 ]; then
    echo "  ERROR: No .so files found in $SDK_DIR"
    echo ""
    echo "  Download the Linux SDK from:"
    echo "    https://www.thorlabs.com/software-pages/thorcam"
    echo ""
    echo "  Then place the zip file in this directory and re-run setup.sh,"
    echo "  or manually copy the .so files from:"
    echo "    SDK/Native_Toolkit/bin/Native_64_lib/"
    echo "  into: $SDK_DIR"
    echo ""
    exit 1
else
    echo "  Found $SO_COUNT .so file(s) in $SDK_DIR"
fi
echo ""

# --- Step 3: Install udev rules for Thorlabs USB devices ---
echo "[3/6] Installing udev rules for Thorlabs cameras..."

if [ -f "$RULES_FILE" ]; then
    echo "  udev rules already exist at $RULES_FILE, overwriting..."
fi

sudo tee "$RULES_FILE" > /dev/null <<'UDEV'
# Thorlabs Compact Scientific Cameras
SUBSYSTEM=="usb", ATTRS{idVendor}=="1313", MODE="0666"
SUBSYSTEM=="tty", ATTRS{idVendor}=="1313", MODE="0666"
UDEV

echo "  Reloading udev daemon..."
sudo udevadm control --reload-rules
sudo udevadm trigger

echo "  Done. USB permissions are now set for Thorlabs devices."
echo ""

# --- Step 4: Install .so files into /usr/local/lib ---
echo "[4/6] Installing SDK shared libraries to /usr/local/lib..."

sudo cp "$SDK_DIR"/*.so /usr/local/lib/
sudo ldconfig
echo "  Libraries installed and ldconfig refreshed."
echo ""

# --- Step 5: Verify GLIBCXX version ---
echo "[5/6] Checking GLIBCXX compatibility..."
if /usr/bin/strings /usr/lib/x86_64-linux-gnu/libstdc++.so.6 2>/dev/null | grep -q 'GLIBCXX_3.4.25'; then
    echo "  GLIBCXX_3.4.25 found. Compatible."
else
    echo "  WARNING: GLIBCXX_3.4.25 not found."
    echo "  Run: sudo apt-get update && sudo apt-get upgrade libstdc++6"
fi

# --- Step 6: Create venv if it doesn't exist ---
if [ ! -d "$VENV_DIR" ]; then
    echo ""
    echo "  Creating Python virtual environment..."
    python3 -m venv "$VENV_DIR"
    source "$VENV_DIR/bin/activate"
    pip install -q -r "$SCRIPT_DIR/requirements.txt"
    echo "  Virtual environment created and dependencies installed."
fi

echo ""
echo "=== Setup complete ==="
echo "Unplug and re-plug the camera, then run: ./run.sh"
