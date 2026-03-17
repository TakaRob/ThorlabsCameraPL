# Thorlabs CS165CU Camera — Linux Application

Live view and image capture application for the Thorlabs CS165CU (Zelux) compact scientific camera on Linux. Provides a dark-themed PyQt5 GUI with real-time color-debayered preview, adjustable exposure, one-click capture, and a built-in image browser.

## Requirements

- **OS:** x86_64 Linux (tested on Ubuntu)
- **Hardware:** Thorlabs CS165CU connected via USB 3.0
- **Python:** 3.10+
- **System library:** GLIBCXX 3.4.25 or later (`libstdc++6`)

## Project Structure

```
ThorlabsLinuxApp/
├── main.py                  # Application (GUI + camera logic)
├── setup.sh                 # One-time system setup (run with sudo)
├── run.sh                   # Launcher script
├── requirements.txt         # Python dependencies
├── sdk/                     # Thorlabs native shared libraries (.so)
├── thorlabs_tsi_sdk/        # Thorlabs Python SDK bindings
├── captures/                # Saved images (created automatically)
└── venv/                    # Python virtual environment
```

## Setup

### 1. Download the Thorlabs SDK

Download the **"Linux SDK for Scientific Cameras"** zip from:

> **https://www.thorlabs.com/software-pages/thorcam**

Look for "Scientific Camera Interfaces" under the Software section. Download the Linux zip file and place it directly inside the `ThorlabsLinuxApp/` folder. Do not unzip it — `setup.sh` handles that automatically.

### 2. Run the one-time setup

```bash
cd ThorlabsLinuxApp
sudo ./setup.sh
```

`setup.sh` does everything automatically:

1. **Extracts the SDK zip** — finds and copies the 64-bit `.so` libraries into `sdk/` and the Python bindings into `thorlabs_tsi_sdk/`.
2. **Installs udev rules** at `/etc/udev/rules.d/99-thorlabs.rules` granting read/write access to Thorlabs USB devices (vendor ID `1313`).
3. **Reloads the udev daemon.**
4. **Copies `.so` files** to `/usr/local/lib/` and runs `ldconfig`.
5. **Checks** that GLIBCXX 3.4.25 is present on the system.
6. **Creates a Python virtual environment** and installs dependencies (if `venv/` doesn't already exist).

### 3. Unplug and re-plug the camera

The new udev rules only take effect for newly connected devices. Disconnect the camera from USB and reconnect it.

### 4. Verify the camera is detected

```bash
lsusb | grep 1313
```

You should see something like:

```
Bus 002 Device 002: ID 1313:4002 ThorLabs TSI
```

## Usage

```bash
./run.sh
```

This activates the virtual environment, sets `LD_LIBRARY_PATH` to the bundled SDK, and launches the application.

### GUI Controls

| Control | Action |
|---|---|
| **Filename** textbox | Type a name (e.g. `sample1`) — extension is added automatically. Leave blank for a timestamp-based name. |
| **Exposure (ms)** spinbox | Type a value or use arrows (range: 0.1–5000 ms) |
| **Capture** button | Saves the current frame as a `.png` |
| **Record** / **Stop** button | Starts/stops video recording as `.avi` (MJPG, 20 fps) |
| **Zoom** slider | Zoom the live view from 0.1x to 10x |
| Mouse wheel on live view | Zoom in/out |
| Click-drag on live view | Pan when zoomed in |
| Double-click live view | Reset zoom to fit |
| **Fit** button | Reset zoom to fit-to-window |
| **Saved Files** list | Shows thumbnails of all captures and videos, newest first |
| Double-click a thumbnail | Previews images; opens videos in your system player |
| **Open Folder** button | Opens the `captures/` directory in your file manager |
| Close the window | Stops any recording, releases camera, and exits cleanly |

### Where are files saved?

All captured images and videos are saved to:

```
ThorlabsLinuxApp/captures/
```

- Images: `<name>.png` or `capture_YYYYMMDD_HHMMSS_mmm.png` if no name is entered.
- Videos: `<name>.avi` or `capture_YYYYMMDD_HHMMSS_mmm.avi` if no name is entered.

## Troubleshooting

### "No Thorlabs cameras detected"

- Confirm the camera is plugged into a **USB 3.0** port (blue port).
- Run `lsusb | grep 1313` to check if the OS sees the camera.
- Make sure you ran `sudo ./setup.sh` and re-plugged the camera afterward.
- Check permissions: `ls -la /dev/bus/usb/002/*` — the Thorlabs device should show `crw-rw-rw-`.

### Segmentation fault on startup

This usually means a previous process didn't shut down cleanly and is still holding the USB interface. Fix it by killing any leftover processes and resetting the USB device:

```bash
# Kill any leftover camera processes
pkill -9 -f "python.*main.py"

# Wait a moment, then reset the USB device
sleep 2
python3 -c "
import fcntl, os, subprocess
r = subprocess.run(['lsusb'], capture_output=True, text=True)
for line in r.stdout.splitlines():
    if '1313' in line:
        parts = line.split()
        bus, dev = parts[1], parts[3].rstrip(':')
        path = f'/dev/bus/usb/{bus}/{dev}'
        fd = os.open(path, os.O_WRONLY)
        fcntl.ioctl(fd, 0x5514, 0)
        os.close(fd)
        print(f'Reset {path}')
"
```

Then try `./run.sh` again.

### GLIBCXX_3.4.25 not found

```bash
sudo apt-get update && sudo apt-get upgrade libstdc++6
```

Verify with:

```bash
strings /usr/lib/x86_64-linux-gnu/libstdc++.so.6 | grep GLIBCXX_3.4.25

### Qt platform plugin "xcb" could not be initialized

If you see:

```
qt.qpa.plugin: Could not load the Qt platform plugin "xcb" ...
This application failed to start because no Qt platform plugin could be initialized.
```

It usually means a required X11 runtime library is missing. On Ubuntu/Debian, the most common one is:

```bash
sudo apt-get install libxcb-xinerama0
```

After installing it, rerun `./run.sh`.
```

### Qt font warnings in the terminal

Messages like `QFontDatabase: Cannot find font directory` are harmless and don't affect the application. They come from the Qt backend and can be ignored.

## SDK Libraries

The `sdk/` folder contains the Thorlabs native shared libraries for Linux (x86_64). These are automatically extracted by `setup.sh` from the official [Scientific Camera Interfaces](https://www.thorlabs.com/software-pages/thorcam) download (`SDK/Native_Toolkit/bin/Native_64_lib/`). The required files are:

| Library | Purpose |
|---|---|
| `libthorlabs_tsi_camera_sdk.so` | Core camera SDK |
| `libthorlabs_tsi_zelux_camera_device.so` | Zelux (CS165) device driver |
| `libthorlabs_tsi_mono_to_color_processing.so` | Bayer-to-color pipeline |
| `libthorlabs_tsi_demosaic.so` | Demosaicing engine |
| `libthorlabs_tsi_demosaic_vector_avx2.so` | AVX2-optimized demosaicing |
| `libthorlabs_tsi_demosaic_vector_sse.so` | SSE-optimized demosaicing |
| `libthorlabs_tsi_color_processing.so` | Color correction |
| `libthorlabs_tsi_color_processing_vector_avx2.so` | AVX2-optimized color correction |
| `libthorlabs_tsi_LUT.so` | Lookup table processing |
| `libthorlabs_tsi_loggerx.so` | SDK logging |
| `libthorlabs_tsi_polarization_processor.so` | Polarization (optional) |
| `libthorlabs_tsi_polarization_processor_vector_avx2.so` | Polarization AVX2 (optional) |
| `libthorlabs_tsi_polarization_processor_vector_avx512.so` | Polarization AVX512 (optional) |
