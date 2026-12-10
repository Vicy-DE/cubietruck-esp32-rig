#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Programmatic USB VBUS power control for the rig, via uhubctl.
# Lets us power-cycle the Cubietruck (+ its UART/FEL adapters) with no physical
# unplug -> fully unattended FEL recovery. Requires the one-time root setup
# (host/52-usb-hubpower.rules) so uhubctl can reach the hubs without sudo.
#
# Usage:
#   usb-power.sh list                       # show hubs + which support power switching
#   usb-power.sh off  <hub> <ports>         # cut power   e.g. off 5-1 "4"
#   usb-power.sh on   <hub> <ports>
#   usb-power.sh cycle <hub> <ports> [sec]  # off, wait, on   (default 2s)
#   usb-power.sh board                      # power-cycle the Cubietruck (see PORTS below)
#
# Known topology (verify with `list` — port numbers can move):
#   ESP32 rig ctrl : hub 5-1     port 1
#   Cubietruck OTG : hub 5-1     port 4   (FEL/data+VBUS)
#   Cubietruck PWR : hub 5-1     port ?   (power-only cable — SET BELOW)
#   UART CP2102    : hub 5-1.3.4 port 2
set -u
# uhubctl from PATH (Debian package "uhubctl"), or set UHUBCTL to a local build
UHUBCTL="${UHUBCTL:-$(command -v uhubctl || echo "$(dirname "$(readlink -f "$0")")/uhubctl")}"

# Verified 2026-07-06 (uhubctl list): hub 5-1 port 2 = power-only board feed,
# port 4 = Cubietruck OTG (FEL/VBUS). Cut BOTH to fully de-power the board.
# (port 1 = ESP32 rig ctrl, port 3 = sub-hub — NEVER cut those.)
BOARD_HUB="5-1"
BOARD_PORTS="2 4"

case "${1:-}" in
  list)  "$UHUBCTL" ;;
  off)   "$UHUBCTL" -l "$2" -p "$3" -a off ;;
  on)    "$UHUBCTL" -l "$2" -p "$3" -a on ;;
  cycle) "$UHUBCTL" -l "$2" -p "$3" -a cycle -d "${4:-2}" ;;
  board)
    echo "power-cycling Cubietruck: hub $BOARD_HUB ports '$BOARD_PORTS'"
    "$UHUBCTL" -l "$BOARD_HUB" -p "$BOARD_PORTS" -a off
    sleep 3
    "$UHUBCTL" -l "$BOARD_HUB" -p "$BOARD_PORTS" -a on
    ;;
  *) sed -n '3,21p' "$0" ;;
esac
