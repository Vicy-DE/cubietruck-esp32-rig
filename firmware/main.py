# SPDX-License-Identifier: GPL-2.0-or-later
# CT-RIG v2: Cubietruck button controller on a Wemos LOLIN32 Lite.
#
# Two electrical drive modes per pin (protocol is always LOGICAL:
# 1 = button pressed / asserted, 0 = released):
#   sink: optocoupler LED cathode wired to the pin (anode via resistor to 3V3).
#         assert = drive LOW (sink LED current), release = High-Z input.
#         Floating/unconfigured pin = LED off = released (safe by default).
#   fet:  2N7000 gate wired to the pin. assert = drive HIGH (push-pull),
#         release = drive LOW (actively discharge the gate).
# Current hardware (2026-07-05): reset opto on GPIO18 -> sink. Default all sink.
import sys, select, time
from machine import Pin

# 18 = reset opto (sink). 23 = FEL 2N7000 gate (fet!) — mixed topology, verified
# 2026-07-05: sink-mode FEL assert does nothing on the FET, board boots instead
# of entering FEL. 19 = unused legacy pin.
MODES = {18: "sink", 19: "sink", 23: "fet"}
pins = {}
state = {}   # logical: 1 = asserted


def apply(n, assert_):
    if MODES[n] == "sink":
        pins[n] = Pin(n, Pin.OUT, value=0) if assert_ else Pin(n, Pin.IN)
    else:
        pins[n] = Pin(n, Pin.OUT, value=1 if assert_ else 0)
    state[n] = 1 if assert_ else 0


for _n in MODES:
    apply(_n, 0)

LED = Pin(22, Pin.OUT, value=1)  # onboard LED, active-low: lit = something asserted


def upd_led():
    LED.value(0 if any(state.values()) else 1)


def out(line):
    sys.stdout.write(line + "\r\n")


def status():
    return "STATUS " + " ".join(
        "%d=%d(%s)" % (n, state[n], MODES[n]) for n in sorted(MODES))


# Proven timings (old rig scripts): reset pulse 300 ms; FEL entry: FEL on,
# 300 ms, reset 300 ms pulse, keep FEL 1200 ms after release (A20 BROM samples
# the FEL pin right after reset deassert).
def pulse(n, ms):
    apply(n, 1)
    upd_led()
    time.sleep_ms(ms)
    apply(n, 0)
    upd_led()


def fel_seq(fel, rst, rst_ms, hold_ms):
    apply(fel, 1)
    upd_led()
    time.sleep_ms(300)
    apply(rst, 1)
    time.sleep_ms(rst_ms)
    apply(rst, 0)
    time.sleep_ms(hold_ms)
    apply(fel, 0)
    upd_led()


out("CT-RIG v2 READY " + status())

poller = select.poll()
poller.register(sys.stdin, select.POLLIN)
buf = ""
raised = {}  # dead-man timer: pin -> ticks_ms since asserted
while True:
    # No pin may stay asserted longer than 8 s (PULSE/FEL are blocking, so
    # only H-holds / stray states land here).
    for _n in MODES:
        if state[_n]:
            if _n not in raised:
                raised[_n] = time.ticks_ms()
            elif time.ticks_diff(time.ticks_ms(), raised[_n]) > 8000:
                apply(_n, 0)
                del raised[_n]
                upd_led()
                out("AUTORELEASE %d" % _n)
        elif _n in raised:
            del raised[_n]
    if not poller.poll(50):
        continue
    ch = sys.stdin.read(1)
    if not ch:
        continue
    if ch not in ("\n", "\r"):
        buf += ch
        if len(buf) > 200:
            buf = ""
        continue
    line, buf = buf.strip().upper(), ""
    if not line:
        continue
    try:
        parts = line.split()
        cmd = parts[0]
        if cmd == "PING":
            out("PONG ct-rig-v2")
        elif cmd == "STATUS":
            out(status())
        elif cmd in ("H", "L") and len(parts) == 2:
            n = int(parts[1])
            apply(n, 1 if cmd == "H" else 0)
            upd_led()
            out("OK %s %d" % (cmd, n))
        elif cmd == "PULSE" and len(parts) >= 2:
            n = int(parts[1])
            ms = int(parts[2]) if len(parts) > 2 else 300
            pulse(n, min(ms, 10000))
            out("OK PULSE %d %d" % (n, ms))
        elif cmd == "FEL" and len(parts) >= 3:
            fel = int(parts[1]); rst = int(parts[2])
            rst_ms = int(parts[3]) if len(parts) > 3 else 300
            hold_ms = int(parts[4]) if len(parts) > 4 else 1200
            if fel == rst:
                out("ERR fel and rst must differ")
            else:
                fel_seq(fel, rst, rst_ms, hold_ms)
                out("OK FEL fel=%d rst=%d rst_ms=%d hold_ms=%d" % (fel, rst, rst_ms, hold_ms))
        elif cmd == "MODE" and len(parts) == 3 and parts[2] in ("SINK", "FET"):
            n = int(parts[1])
            if n not in MODES:
                raise KeyError(n)
            MODES[n] = parts[2].lower()
            apply(n, 0)
            upd_led()
            out("OK MODE %d %s" % (n, MODES[n]))
        elif cmd == "ALLOFF":
            for n in MODES:
                apply(n, 0)
            upd_led()
            out("OK ALLOFF")
        else:
            out("ERR unknown: " + line)
    except KeyError:
        out("ERR pin not allowed (18, 19, 23 only)")
    except Exception as e:
        out("ERR " + repr(e))
