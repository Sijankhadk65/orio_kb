# Orio — identifying the two STM32 boards at runtime (`/dev/ttyACM*`)

How the Jetson figures out **which serial port is the drive-train STM32 and
which is the motion STM32** without a human plugging them in one at a time.

> Established 2026-09-08, on the Orin Nano dev kit (JetPack R39.2.0, kernel
> 6.8.12-tegra), with both Nucleo boards connected over USB at the same time.
> Companion to [[orio_jetson_stm32_protocol]], which covers the framed binary
> protocol spoken over whichever port you end up opening.

## The problem: `ttyACM0`/`ttyACM1` is enumeration order, not physical order

The kernel hands out `ttyACM` numbers in the order devices are *discovered*,
so the mapping is not stable across reboots, hot-plugs, or an ESD/brown-out
reset of one board. It is not even physical-port order. Observed on the live
robot:

```
/dev/ttyACM0  ->  hub port 1-2.3   (timestamp Jan 1 1970 = present at boot)
/dev/ttyACM1  ->  hub port 1-2.1   (timestamp Sep  8 17:18 = plugged in later)
```

The *lower* USB port number got the *higher* ACM index, purely because the
other board was already enumerated at boot.

**Consequence if you hardcode the numbers:** drive-train velocity frames get
delivered to the motion board (and vice versa). Because both boards speak the
same COBS/CRC framing, the CRC *passes* — the receiver happily decodes a valid
frame of the wrong kind. This is a silent failure, not a crash: neck/arm
servos slewing to whatever a velocity float decodes to, or wheels taking a
joint angle as a throttle. **Never open `/dev/ttyACM<N>` by number.**

## Both boards look identical over USB

Both Nucleos present their ST-LINK virtual COM port, so VID/PID cannot tell
them apart:

```
ID_VENDOR_ID=0483  ID_MODEL_ID=374b   (STMicroelectronics ST-LINK/V2.1)
ID_USB_DRIVER=cdc_acm
```

The **only** stable per-board discriminator on the wire is the ST-LINK serial
number (`ID_SERIAL_SHORT`). That serial lives in the ST-LINK MCU's flash, not
the application MCU's, so it **survives reflashing your firmware** — but it is
tied to the physical board, so a board swap gets a new serial.

| Board | ST-LINK serial | USB port (as wired 2026-09-08) |
|---|---|---|
| **Motion** (neck / arms) | `066AFF35314B4E3043212549` | `1-2.3` |
| **Drive train** (wheels) | `066FFF574885524867162108` | `1-2.1` |

Read a board's serial with:

```bash
udevadm info -q property -n /dev/ttyACM0 | grep ID_SERIAL_SHORT
# or just:
ls -l /dev/serial/by-id/
```

### Interface suffix matters

Each Nucleo exposes three USB interfaces. In `/dev/serial/by-id/` they appear
with an `-ifNN` suffix:

- `-if00` — ST-LINK debug probe (SWD). Not a tty.
- `-if01` — mass-storage drag-and-drop programming.
- **`-if02` — the virtual COM port.** This is the one to open.

## Solution 1 (installed): udev rule → stable symlinks

`/etc/udev/rules.d/99-orio-stm32.rules` on the Jetson:

```
SUBSYSTEM=="tty", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374b", ATTRS{serial}=="066AFF35314B4E3043212549", SYMLINK+="orio_motion", MODE="0660", GROUP="dialout"
SUBSYSTEM=="tty", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="374b", ATTRS{serial}=="066FFF574885524867162108", SYMLINK+="orio_drive",  MODE="0660", GROUP="dialout"
```

Apply without rebooting:

```bash
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=tty
```

Verified result:

```
/dev/orio_drive  -> ttyACM1
/dev/orio_motion -> ttyACM0
```

The application opens `/dev/orio_drive` and `/dev/orio_motion`. The `orio` user
is already in `dialout`, so no extra permission setup is needed; the rule
re-asserts `0660 root:dialout` anyway so the symlinks stay usable if the
distro default ever changes.

> Note `ATTRS{serial}` (a sysfs attribute walked up the device tree), **not**
> `ENV{ID_SERIAL_SHORT}` — the latter is only set once `usb_id` has run and is
> the more fragile match in a `SUBSYSTEM=="tty"` rule.

## Solution 2 (no setup): open `/dev/serial/by-id/` directly

These symlinks are created by the stock udev rules and are already stable:

```
/dev/serial/by-id/usb-STMicroelectronics_STM32_STLink_066FFF574885524867162108-if02
```

Fine as a config-file entry on a machine where you cannot install a udev rule
(a dev laptop), but it bakes the board serial into application config instead
of the OS. Prefer solution 1 on the robot.

## Solution 3 (also do this): firmware `WHOAMI` handshake

The symlink is a *convenience*, not a *guarantee*. It silently matches nothing
if a board is replaced (new ST-LINK serial), and it cannot detect drive-train
firmware accidentally flashed onto the motion board. So the application must
also verify identity **before arming**:

- Add a `CMD_WHOAMI` / `TELEMETRY_IDENTITY` pair to the message set in
  [[orio_jetson_stm32_protocol]].
- On open, send `CMD_WHOAMI`, expect a reply carrying a **role enum**
  (`ROLE_DRIVE` / `ROLE_MOTION`) and a **firmware version**.
- Require the reply within a short timeout (~200 ms, a few retries).
- If the role is wrong, missing, or the version is incompatible: **refuse to
  arm that subsystem** and fail loud. Do not send a single actuation frame.

This is the layer that turns the silent mis-wiring failure into a startup
error, and it costs one message type. Treat it as mandatory, not optional —
the failure it prevents is full-speed wheel commands arriving at a servo.

A self-identifying handshake also means the port→role mapping could in
principle be discovered by probing every `ttyACM*`, with udev only as an
optimisation. Keep the udev rule anyway: probing an unknown board with an
unknown protocol is exactly the operation you do not want to perform blind.

## Caveat: this is the ST-LINK debug path

Everything above keys off the **ST-LINK VCP**, which is USART2 on the Nucleo
(UM1724 §7.10) tunnelled through the on-board debug MCU. That is fine for
bring-up, and it is what is wired today. But [[orio_jetson_stm32_protocol]]
records the intent to move to a spare USART (USART3 = PC10/PC11) so USART2
stays free for debugging, or to a native USB CDC on the STM32 itself.

If that move happens:

- **Native USB CDC on the STM32** → new VID/PID and a serial *you* choose in
  the USB descriptor. Set a distinct serial per role in firmware and the udev
  rule gets simpler (match on the descriptor serial you control).
- **UART on the 40-pin header** → the port becomes `/dev/ttyTHS*`, which is a
  fixed platform device, so the whole ACM-numbering problem disappears — but
  so does the ST-LINK serial, and with it solutions 1 and 2. Only the `WHOAMI`
  handshake carries over.

Either way the handshake keeps working, which is another reason to build it now.

## Quick reference

```bash
ls -l /dev/orio_*                       # the stable names (after udev rule)
ls -l /dev/serial/by-id/                # serial -> ttyACM mapping
ls -l /dev/serial/by-path/              # physical USB port -> ttyACM mapping
udevadm info -q property -n /dev/ttyACM0   # everything udev knows
udevadm test /sys/class/tty/ttyACM0 2>&1 | grep -i symlink   # debug a rule
```
