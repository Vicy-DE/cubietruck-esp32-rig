#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cubietruck rig control via the ESP32 button controller (CT-RIG firmware).

Usage:
  ct.py ping | status | alloff
  ct.py press <pin> | release <pin> | pulse <pin> [ms]
  ct.py reset            # pulse the reset button (RST_PIN from rig.conf)
  ct.py fel              # FEL entry: hold FEL btn, pulse reset, keep holding
  ct.py raw '<CMD ...>'  # send a raw firmware command

Pin mapping lives in rig.conf next to this script (RST_PIN=/FEL_PIN=).
Opens the port without resetting the ESP32 (RTS then DTR deasserted in that
order — the LOLIN32 auto-download circuit only resets on differential lines).
If the board sits at a REPL prompt (main.py stopped), sends Ctrl-D to restart.
"""
import sys, os, time

import serial  # pyserial — run via the esp32-rig venv (use the ./ct wrapper)

HERE = os.path.dirname(os.path.abspath(__file__))
PORT_CANDIDATES = [
    "/dev/esp-rig",
    "/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0",  # CH340, stable across replug
]
CONF = os.path.join(HERE, "rig.conf")


def load_conf():
    conf = {}
    if os.path.exists(CONF):
        for ln in open(CONF):
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                conf[k.strip()] = v.strip()
    return conf


def open_port():
    port = next((p for p in PORT_CANDIDATES if os.path.exists(p)), None)
    if not port:
        sys.exit("ERROR: no ESP32 port found (%s)" % ", ".join(PORT_CANDIDATES))
    s = serial.Serial(port, 115200, timeout=0.3)
    # Deassert RTS first, then DTR: avoids the (RTS=1, DTR=0) combination that
    # pulls EN low on the auto-download circuit and would reset the ESP32.
    s.rts = False
    s.dtr = False
    time.sleep(0.05)
    s.reset_input_buffer()
    return s


def txrx(s, cmd, wait=0.4, tries=1):
    s.write((cmd + "\r\n").encode())
    s.flush()
    deadline = time.time() + wait
    buf = b""
    while time.time() < deadline:
        chunk = s.read(256)
        if chunk:
            buf += chunk
            if b"\n" in buf and (b"OK" in buf or b"PONG" in buf or b"ERR" in buf or b"STATUS" in buf):
                break
    return buf.decode(errors="replace").strip()


def ensure_ready(s):
    """PING; if we get a REPL prompt instead, restart main.py with Ctrl-D."""
    for attempt in range(3):
        resp = txrx(s, "PING", wait=0.6)
        if "PONG" in resp:
            return True
        if ">>>" in resp or "MicroPython" in resp or resp == "":
            s.write(b"\x04")  # Ctrl-D: soft reset -> main.py restarts
            s.flush()
            time.sleep(1.5)
            s.reset_input_buffer()
    return False


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd = sys.argv[1].lower()
    conf = load_conf()
    s = open_port()

    if not ensure_ready(s):
        sys.exit("ERROR: CT-RIG firmware not responding on %s "
                 "(is main.py flashed? try: flash-esp.sh)" % s.port)

    def run(c, wait=0.4):
        resp = txrx(s, c, wait=wait)
        print(resp)
        return resp

    if cmd == "ping":
        run("PING")
    elif cmd == "status":
        run("STATUS")
    elif cmd == "alloff":
        run("ALLOFF")
    elif cmd in ("press", "release"):
        pin = int(sys.argv[2])
        run(("H %d" if cmd == "press" else "L %d") % pin)
    elif cmd == "pulse":
        pin = int(sys.argv[2])
        ms = int(sys.argv[3]) if len(sys.argv) > 3 else 200
        run("PULSE %d %d" % (pin, ms), wait=ms / 1000 + 0.6)
    elif cmd == "reset":
        rst = int(conf.get("RST_PIN", 0)) or sys.exit("ERROR: RST_PIN not set in rig.conf")
        ms = int(sys.argv[2]) if len(sys.argv) > 2 else 300
        run("PULSE %d %d" % (rst, ms), wait=ms / 1000 + 0.6)
    elif cmd == "fel":
        rst = int(conf.get("RST_PIN", 0)) or sys.exit("ERROR: RST_PIN not set in rig.conf")
        fel = int(conf.get("FEL_PIN", 0)) or sys.exit("ERROR: FEL_PIN not set in rig.conf")
        rst_ms = int(conf.get("FEL_RST_MS", 300))
        hold_ms = int(conf.get("FEL_HOLD_MS", 1200))
        run("FEL %d %d %d %d" % (fel, rst, rst_ms, hold_ms),
            wait=(300 + rst_ms + hold_ms) / 1000 + 1.0)
    elif cmd == "raw":
        run(sys.argv[2], wait=1.0)
    else:
        sys.exit(__doc__)

    s.close()


if __name__ == "__main__":
    main()
