#!/usr/bin/env bash
set -euo pipefail

RULES_FILE="/etc/udev/rules.d/99-thorlabs.rules"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SDK_DIR="$SCRIPT_DIR/sdk"

echo "=== Thorlabs CS165CU One-Time Setup ==="
echo ""

# --- Step 1: Install udev rules for Thorlabs USB devices (Vendor ID 1313) ---
echo "[1/3] Installing udev rules for Thorlabs cameras..."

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

# --- Step 2: Install SDK .so files into /usr/local/lib ---
echo "[2/3] Installing SDK shared libraries..."

SO_COUNT=$(find "$SDK_DIR" -maxdepth 1 -name '*.so' 2>/dev/null | wc -l)
if [ "$SO_COUNT" -eq 0 ]; then
    echo "  WARNING: No .so files found in $SDK_DIR"
    echo "  Please download the Thorlabs Native SDK for Linux and copy the"
    echo "  .so files from lib/x86_64/ into: $SDK_DIR"
    echo "  Required files:"
    echo "    - libthorlabs_tsi_camera_sdk.so"
    echo "    - libthorlabs_tsi_zelux_camera_device.so"
    echo "    - libthorlabs_tsi_mono_to_color_processing.so"
    echo "    - libthorlabs_tsi_demosaic.so"
    echo "    - libthorlabs_tsi_demosaic_vector_avx2.so"
    echo "    - libthorlabs_tsi_color_processing.so"
    echo "    - libthorlabs_tsi_color_processing_vector_avx2.so"
    echo "    - libthorlabs_tsi_color_processing_vector_sse.so"
    echo "    - libthorlabs_tsi_LUT.so"
    echo ""
else
    echo "  Found $SO_COUNT .so file(s) in $SDK_DIR"
    sudo cp "$SDK_DIR"/*.so /usr/local/lib/
    sudo ldconfig
    echo "  Libraries installed and ldconfig refreshed."
fi
echo ""

# --- Step 3: Verify GLIBCXX version ---
echo "[3/3] Checking GLIBCXX compatibility..."
if /usr/bin/strings /usr/lib/x86_64-linux-gnu/libstdc++.so.6 2>/dev/null | grep -q 'GLIBCXX_3.4.25'; then
    echo "  GLIBCXX_3.4.25 found. Compatible."
else
    echo "  WARNING: GLIBCXX_3.4.25 not found."
    echo "  Run: sudo apt-get update && sudo apt-get upgrade libstdc++6"
fi

echo ""
echo "=== Setup complete ==="
echo "Unplug and re-plug the camera, then run: ./run.sh"
