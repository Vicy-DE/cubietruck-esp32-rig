#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Fully-unattended: drive the Cubietruck into FEL with NO physical touch.
# Holds the FEL button (GPIO23) electronically, software-VBUS-power-cycles the
# board (uhubctl hub 5-1 ports 2+4), waits for the 1f3a:efe8 FEL device, grabs
# it with felkeeper (vs autosuspend), releases the button. Recovers from ANY
# board state incl. a wedged kernel. Exit 0 = FEL ready.
set -u
R="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
# sunxi-fel from PATH, or set SUNXI_FEL to a locally built sunxi-tools binary
FEL="${SUNXI_FEL:-$(command -v sunxi-fel || echo "$R/../sunxi-tools/sunxi-fel")}"
S="${RIG_STATE_DIR:-${XDG_RUNTIME_DIR:-/tmp}/ct-rig}"; mkdir -p "$S"
# uhubctl from PATH (Debian package "uhubctl"), or set UHUBCTL
U="${UHUBCTL:-$(command -v uhubctl || echo "$R/uhubctl")}"

# start/refresh the FEL-button hold (dead-man refresh beats the 8s auto-release)
"$R/ct" raw "MODE 23 FET" >/dev/null 2>&1
rm -f "$S/fel-held.stop"
nohup bash -c 'while [ ! -f '"$S"'/fel-held.stop ]; do '"$R"'/ct raw "H 23">/dev/null 2>&1; sleep 5; '"$R"'/ct raw "L 23">/dev/null 2>&1; sleep 0.05; '"$R"'/ct raw "H 23">/dev/null 2>&1; sleep 1; done; '"$R"'/ct alloff>/dev/null 2>&1' >/dev/null 2>&1 &
sleep 2

echo "== VBUS off (board ports 2+4)"
"$U" -l 5-1 -p 2 -a off >/dev/null 2>&1; "$U" -l 5-1 -p 4 -a off >/dev/null 2>&1
sleep 3
echo "== VBUS on"
"$U" -l 5-1 -p 2 -a on >/dev/null 2>&1; "$U" -l 5-1 -p 4 -a on >/dev/null 2>&1

# wait for FEL device
for i in $(seq 1 30); do
    for d in /sys/bus/usb/devices/*/; do
        [ -f "$d/idVendor" ] && [ "$(cat $d/idVendor 2>/dev/null)" = "1f3a" ] && { found=1; break; }
    done
    [ "${found:-}" = 1 ] && break
    sleep 0.5
done
[ "${found:-}" = 1 ] || { echo "NO FEL after power cycle"; touch "$S/fel-held.stop"; exit 1; }

nohup python3 "$R/host/felkeeper.py" > "$S/keeper-recover.log" 2>&1 &
sleep 1
touch "$S/fel-held.stop"          # release FEL button; keeper holds the device
sleep 5
"$FEL" version 2>&1 && echo "== FEL READY (unattended)" || { echo "FEL not responding"; exit 1; }
