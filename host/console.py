#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cubietruck serial console watcher (CP2102 on /dev/ct-serial, 115200 8N1).

Usage:
  console.py [--port /dev/ct-serial] [--log FILE] [--watch REGEX]
             [--timeout SEC] [--duration SEC] [--quiet]

Streams console output to stdout (and --log). With --watch, exits 0 as soon
as the regex matches the stream, exit code 2 on timeout. Building block for
the unattended flash/boot-test loop, e.g.:
  console.py --watch 'HELLO! BOOT0' --timeout 15 &   # arm watcher
  ct.py reset                                        # pulse reset
"""
import sys, os, time, re, argparse

import serial  # pyserial — run via the esp32-rig venv (use the ./ct-console wrapper)

P = argparse.ArgumentParser()
P.add_argument("--port", default=None)
P.add_argument("--log", default=None)
P.add_argument("--watch", default=None)
P.add_argument("--timeout", type=float, default=None)
P.add_argument("--duration", type=float, default=None)
P.add_argument("--quiet", action="store_true")
args = P.parse_args()

CANDIDATES = (
    "/dev/ct-serial",
    "/dev/serial/by-id/usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0",
)
port = args.port or next((p for p in CANDIDATES if os.path.exists(p)), None)
if not port:
    sys.exit("ERROR: no console port found (%s)" % ", ".join(CANDIDATES))

s = serial.Serial(port, 115200, timeout=0.2)
logf = open(args.log, "ab", buffering=0) if args.log else None
pattern = re.compile(args.watch.encode()) if args.watch else None
start = time.time()
tail = b""
rc = 0 if not pattern else 2

try:
    while True:
        now = time.time()
        if args.timeout and pattern and now - start > args.timeout:
            break
        if args.duration and now - start > args.duration:
            break
        chunk = s.read(4096)
        if not chunk:
            continue
        if not args.quiet:
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
        if logf:
            logf.write(chunk)
        if pattern:
            tail = (tail + chunk)[-4096:]
            if pattern.search(tail):
                rc = 0
                break
except KeyboardInterrupt:
    pass
finally:
    s.close()
    if logf:
        logf.close()
sys.exit(rc)
