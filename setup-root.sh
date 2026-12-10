#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# One-time host setup for the Cubietruck ESP32 rig (run as: bash setup-root.sh)
# Prompts for your sudo password once; everything else is automatic.
set -e
DIR="$(dirname "$(readlink -f "$0")")"
# CT_NandBoot (bootfix) is a separate checkout; default: next to this repository
CT_NANDBOOT="${CT_NANDBOOT:-$(dirname "$DIR")/CT_NandBoot}"

echo "== [1/4] udev rules (non-root port access + /dev/esp-rig, /dev/ct-serial, hub power)"
sudo cp "$DIR/host/99-cubietruck-rig.rules" "$DIR/host/52-usb-hubpower.rules" /etc/udev/rules.d/
sudo udevadm control --reload
sudo udevadm trigger
sleep 1

echo "== [2/4] packages (compiler + libusb for bootfix, python3-venv, uhubctl)"
sudo apt-get install -y build-essential libusb-1.0-0-dev pkg-config python3-venv uhubctl

echo "== [3/4] dialout group (applies after next re-login; udev covers today)"
sudo usermod -aG dialout "$USER"

echo "== [4/4] build bootfix (x86_64) from CT_NandBoot"
cd "$CT_NANDBOOT"
[ -f bootfix ] && [ ! -f bootfix.arm.bak ] && cp bootfix bootfix.arm.bak
make
file bootfix

echo
echo "== Self-test"
for p in /dev/esp-rig /dev/ct-serial /dev/ttyUSB0 /dev/ttyUSB1; do
    if [ -e "$p" ]; then
        if [ -r "$p" ] && [ -w "$p" ]; then echo "  OK   $p (read/write)"
        else echo "  FAIL $p exists but not accessible"; fi
    fi
done
echo "Done. You can now flash the ESP32:  cd $DIR && ./flash-esp.sh"
