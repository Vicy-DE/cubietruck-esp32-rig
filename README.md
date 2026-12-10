# cubietruck-esp32-rig (legacy)

Bench rig for unattended flashing and boot testing of a Cubietruck (Allwinner A20).
Part of the [cubietruck-nand](https://github.com/Vicy-DE/cubietruck-nand) project;
it served the BSP-port phase ([sunxi-nand-bsp-port](https://github.com/Vicy-DE/sunxi-nand-bsp-port))
and is kept as reference bench tooling.

A Wemos LOLIN32 Lite (ESP32, MicroPython) presses the board's RESET and FEL buttons
electrically, the board's serial console and USB-OTG port go straight to the PC, and
switchable USB hub ports cut VBUS for a full power cycle. Together this recovers the
board from any state, including a wedged kernel, without anyone touching it.
It replaced an earlier Raspberry Pi Zero W control rig and was verified end to end on
2026-07-05.

## Components

| Part | Role |
|---|---|
| [firmware/main.py](firmware/main.py) | MicroPython button controller (line protocol over USB serial, dead-man release) |
| [host/ct.py](host/ct.py), [ct](ct) | send button commands: `reset`, `fel`, `pulse`, raw protocol |
| [host/console.py](host/console.py), [ct-console](ct-console) | serial console reader/logger; `--watch REGEX` exits 0 on a match (for scripted boot tests) |
| [host/felkeeper.py](host/felkeeper.py) | keeps an fd open on the FEL/FES USB device so USB autosuspend cannot drop it |
| [usb-power.sh](usb-power.sh) | USB VBUS control through `uhubctl` (list, on, off, cycle, `board`) |
| [board-to-fel.sh](board-to-fel.sh) | fully unattended FEL entry: hold FEL, power-cycle, wait for `1f3a:efe8`, start the keeper, release |
| [flash-esp.sh](flash-esp.sh) | flash MicroPython and `main.py` onto the ESP32 |
| [setup-root.sh](setup-root.sh) | one-time host setup: udev rules, packages, `dialout` group, build `bootfix` |
| [host/rig.conf](host/rig.conf) | pin mapping and FEL timings |

## Hardware and wiring

| Piece | Connection |
|---|---|
| LOLIN32 Lite (CH340 USB serial) | `/dev/esp-rig`, 115200 baud |
| Cubietruck UART0 via CP2102 (3.3 V) | `/dev/ct-serial`, 115200 8N1 |
| Cubietruck USB-OTG | to the PC; enumerates as `1f3a:efe8` only in FEL mode |
| ESP32 **GPIO18** | **RESET** through an optocoupler, sink mode, active low: output LOW = LED on = reset held; High-Z = released |
| ESP32 **GPIO23** | **FEL** button through a 2N7000 MOSFET, FET mode, active high |
| ESP32 GPIO19 | spare pin from the bring-up, unused |
| ESP32 GPIO22 | onboard LED, active low: lit while any button is asserted |

The two drive modes (the protocol is always logical, 1 = pressed):

- **sink**: optocoupler LED cathode on the pin, anode through a resistor to 3V3.
  Assert = drive LOW, release = High-Z input. An unconfigured pin means released.
- **fet**: 2N7000 gate on the pin. Assert = drive HIGH, release = drive LOW (actively
  discharges the gate).

USB topology used on the bench (check with `./usb-power.sh list`; port numbers can
move): hub `5-1` port 1 = ESP32, port 2 = power-only feed of the board, port 3 =
sub-hub with the UART adapter, port 4 = board USB-OTG. `board` cuts ports 2 and 4.

## Safety notes

- **Never idle-drive the button pins low.** In sink topology that holds the board in
  reset. Firmware v2 idles every pin High-Z (or LOW for the FET gate) and asserts only
  on command.
- **Dead-man release:** any pin asserted for more than 8 s is released by the firmware
  (`AUTORELEASE <pin>`); `PULSE` is capped at 10 s. While the ESP32 itself reboots or is
  reflashed, its pins float High-Z, which means "released" in this wiring.
- **Use 3.3 V logic only.** The Cubietruck UART and the ESP32 are 3.3 V parts; do not
  use a 5 V USB-TTL adapter.
- **VBUS switching:** only cut the board's ports. Cutting the ESP32 port or the
  sub-hub takes the rig itself off the bus.
- **Flashing is destructive.** `bootfix -i` writes the MBR and partitions and erases
  the whole NAND. Enter FEL fresh for each attempt; running stage 1 against a stale
  FEL session crashes FES silently.
- The udev rules give non-root users access to the rig's serial ports, the FEL device
  and the hub power switches (`MODE="0666"`). Install them on a single-user bench
  machine only.

## Setup

```sh
bash setup-root.sh                         # udev rules, packages (incl. uhubctl), dialout, bootfix
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt  # pyserial, esptool, mpremote
```

Download the MicroPython firmware for the ESP32 (`ESP32_GENERIC`, v1.28.0 was used)
from <https://micropython.org/download/ESP32_GENERIC/> into `firmware/`, then:

```sh
./flash-esp.sh            # erase, write MicroPython @0x1000, upload main.py, verify PING
```

External tools: `bootfix` (from a separate CT_NandBoot checkout; `setup-root.sh` looks
for it next to this repository, override with `CT_NANDBOOT=...`), `sunxi-fel` from
sunxi-tools (`PATH` or `SUNXI_FEL=...`), `uhubctl` (`PATH` or `UHUBCTL=...`).

## Day-to-day use

```sh
./ct ping                 # PONG ct-rig-v2
./ct status               # STATUS 18=0(sink) 19=0(sink) 23=0(fet)
./ct reset                # 300 ms pulse on RST_PIN (rig.conf) -> "HELLO! BOOT0" within 6 s
./ct fel                  # FEL entry: hold FEL, 300 ms, reset pulse, keep holding
./ct pulse 18 300         # raw logical pulse (1 = pressed)
./ct raw 'MODE 23 FET'    # switch a pin's drive mode at runtime (SINK|FET)
./ct-console --log boot.log --watch 'HELLO! BOOT0' --timeout 15   # exit 0 on match
./usb-power.sh board      # power-cycle the board through the hub
./board-to-fel.sh         # unattended FEL entry from any state
```

With the BSP boot chain, boot to the Debian login took about 115 s (including a 90 s
wlan0 wait), and boot1's FTL repair stalled about half of the boots; a retry loop
handles that:

```sh
until ./ct-console --quiet --watch 'root@cubietruck' --timeout 200; do ./ct reset; done
```

## Flashing the Cubietruck NAND (bootfix over FEL)

USB autosuspend (2 s) drops FEL/FES devices that nobody holds open, so always run the
keeper during flash work. Rate-limit the confirmation feed; a plain `yes |` writes
gigabytes of retry output while the device is absent.

```sh
python3 host/felkeeper.py &                       # holds an fd on 1f3a:efe8
cd "$CT_NANDBOOT"
(while :; do echo y; sleep 0.3; done) | ./bootfix -i \
    "$IMAGES/bootloader 2048 0" \
    "$IMAGES/rootfs 0 0" &
cd - && ./ct fel                                  # fresh FEL entry while bootfix polls
```

Stage 1 markers: `Speed = 12 Mbps`, `2048MB RAM detected`, `End of stage 1`; the FES
banner then appears on `/dev/ct-serial`.

## Firmware protocol

115200 baud on `/dev/esp-rig`, one command per line:

`PING` -> `PONG ct-rig-v2` · `STATUS` · `H <pin>` / `L <pin>` (logical, 1 = pressed) ·
`PULSE <pin> [ms=300]` · `FEL <felpin> <rstpin> [rst_ms=300] [hold_ms=1200]` ·
`MODE <pin> SINK|FET` · `ALLOFF`. Pins 18, 19 and 23 only.

`host/ct.py` opens the port without resetting the ESP32 (RTS, then DTR deasserted; the
LOLIN32 auto-download circuit resets only on a differential combination) and restarts
`main.py` with Ctrl-D if it finds a REPL prompt. `host/console.py` can share the
console with a write-only `os.open` used to inject shell commands.

## License

GPL-2.0-or-later, see [LICENSE](LICENSE). MicroPython, uhubctl, sunxi-tools and
bootfix are separate projects under their own licenses and are not included.
