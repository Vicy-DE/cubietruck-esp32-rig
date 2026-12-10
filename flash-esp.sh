#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Flash MicroPython + CT-RIG firmware onto the LOLIN32 Lite and verify.
# Usage: ./flash-esp.sh [port]   (default /dev/esp-rig, fallback /dev/ttyUSB0)
set -e
DIR="$(dirname "$(readlink -f "$0")")"
PORT="${1:-}"
if [ -z "$PORT" ]; then
    for p in /dev/esp-rig /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0; do
        [ -e "$p" ] && PORT="$p" && break
    done
fi
[ -n "$PORT" ] || { echo "no port found"; exit 1; }
FW="$(ls "$DIR"/firmware/ESP32_GENERIC-*.bin | sort | tail -1)"
echo "== Port: $PORT  Firmware: $FW"

echo "== Erasing flash"
"$DIR/.venv/bin/esptool" --chip esp32 --port "$PORT" --baud 460800 erase-flash

echo "== Writing MicroPython"
"$DIR/.venv/bin/esptool" --chip esp32 --port "$PORT" --baud 460800 \
    write-flash 0x1000 "$FW"

echo "== Waiting for MicroPython to boot"
sleep 3

echo "== Uploading main.py"
"$DIR/.venv/bin/mpremote" connect "$PORT" fs cp "$DIR/firmware/main.py" :main.py
"$DIR/.venv/bin/mpremote" connect "$PORT" reset
sleep 2

echo "== Verifying CT-RIG responds"
"$DIR/ct" ping
echo "== Done"
