#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Hold an open fd on any Allwinner FEL/FES USB device (1f3a:efe8) so the
kernel never autosuspends it — suspend kills the A20 BROM/FES USB gadget
(observed: unopened FEL devices drop off the bus after ~1-2 s, which is
usbcore.autosuspend=2). An open usbfs fd marks the device busy; it does NOT
claim an interface, so bootfix/sunxi-fel can claim and talk normally.
Run alongside bootfix during flashing; Ctrl-C / kill to stop.

Holds ALL matching nodes simultaneously: after a board reset the FEL device
re-enumerates under a new devnum, and the old (possibly zombie) entry must
not shadow the new one — v1 latched the first glob hit and lost re-entered
FEL to autosuspend (2026-07-06)."""
import os, glob, time

def find_all():
    nodes = []
    for p in glob.glob("/sys/bus/usb/devices/*/idVendor"):
        try:
            if open(p).read().strip() != "1f3a":
                continue
            d = os.path.dirname(p)
            if open(d + "/idProduct").read().strip() != "efe8":
                continue
            bus = int(open(d + "/busnum").read())
            dev = int(open(d + "/devnum").read())
            nodes.append("/dev/bus/usb/%03d/%03d" % (bus, dev))
        except OSError:
            pass
    return nodes

held = {}  # node path -> fd
while True:
    nodes = set(find_all())
    for node in list(held):
        if node not in nodes:
            try:
                os.close(held.pop(node))
            except OSError:
                held.pop(node, None)
            print("released", node, flush=True)
    for node in nodes - set(held):
        try:
            held[node] = os.open(node, os.O_RDWR)
            print("holding", node, flush=True)
        except OSError as e:
            # likely udev hasn't chmodded yet; retry next cycle
            print("open failed (will retry):", node, e, flush=True)
    time.sleep(0.1)
