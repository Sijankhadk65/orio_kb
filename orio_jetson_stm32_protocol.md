# Orio — Jetson ↔ STM32 command protocol & comms architecture

How the Jetson Orin Nano (high-level brain) sends commands to the STM32 (the
real-time "PLC") and reads telemetry back. The STM32 turns high-level intent
into deterministic actuation and enforces safety.

> Source: STM32-side UART pins/jumpers from the Nucleo manual UM1724 (in
> `pdf/`). No Jetson Orin Nano datasheet is ingested yet — confirm the Jetson
> 40-pin header UART pins/voltage against its docs once added to `pdf/`.

## Two-tier split

- **Jetson** = perception, planning, navigation; emits *intent* ("drive at
  0.3 m/s, turn left", "move arm joint 2 to 40°"). Linux — **not** real-time.
- **STM32** = deterministic control loops, actuator drive, safety. Bare-metal or
  RTOS. Never let Linux directly time motor signals.

The LLM command layer sits above the Jetson side — see
[[orio_llm_command_layer]].

## No ROS — production-deployable Jetson stack

> Decision (2026-06-23): **Orio does not run ROS** (no ROS / ROS 2 / micro-ROS).
> The goal is a production-ready, deployable device, so the Jetson runs a plain
> long-running application, not a ROS graph.

Rationale and what runs instead:

- The Jetson-side software (perception, planning, the deterministic mediator,
  the LLM command layer) is a **standalone application** — a compiled binary or
  Python service — managed as a **systemd service** (and optionally packaged in
  a container) so it starts on boot, restarts on crash, and ships as one
  deployable unit. No roscore, no DDS, no ROS package layout.
- The Jetson ↔ STM32 link is the **hand-rolled framed binary protocol** below,
  spoken directly over the serial port. This is exactly why we own the COBS/CRC
  framing instead of leaning on micro-ROS — no ROS dependency on either side.
- The STM32 stays bare-metal / RTOS as before; it never needed ROS regardless.

## Physical link

Both run **3.3 V logic** → wire directly, common ground, no level shifter.

| Link | Wires | Notes |
|---|---|---|
| **UART** (chosen to start) | Jetson TX→STM32 RX, Jetson RX→STM32 TX, GND | Jetson exposes UART on the 40-pin header (`/dev/ttyTHS*`). On STM32 use a **spare USART** (e.g. USART3 = PC10 TX / PC11 RX on NUCLEO-F103RB, UM1724 §7.10) so USART2 stays free for ST-LINK debug. |
| **USB / ST-LINK VCP** (wired today) | one USB cable per board | Board enumerates as `/dev/ttyACM*`; more bandwidth, no extra firmware. **Numbering is unstable — never open it by number**, see [[orio_stm32_port_identification]]. |
| CAN | CANH/CANL | Best if Jetson joins the FSESC CAN bus (see [[orio_fsesc_wiring]]); more robust, more setup. |

### Two STM32 boards, not one (2026-09-08)

Orio now runs **two** STM32 Nucleos on the Jetson's USB bus, split by role:

- **drive train** — wheels / FSESCs, at `/dev/orio_drive`
- **motion** — neck and arm servos, at `/dev/orio_motion`

Those names come from a udev rule keyed on each board's ST-LINK serial number;
the raw `/dev/ttyACM0`/`ttyACM1` assignment swaps between boots. The Jetson app
opens one framed-protocol connection per board and must confirm each board's
role with a `WHOAMI` handshake before arming it — full details and the failure
mode this prevents are in [[orio_stm32_port_identification]].

## Message protocol — framed binary (never raw text)

```
[ START ][ LEN ][ MSG_TYPE ][ PAYLOAD... ][ CRC16 ]
```
Use COBS framing or start-byte + length + CRC so the STM32 can resync after a
glitch. We frame this ourselves (no micro-ROS / ROS transport — see "No ROS"
above); the Jetson app opens the serial port and reads/writes frames directly.

Minimal Orio message set:

| Type | Payload | Meaning |
|---|---|---|
| `CMD_DRIVE` | `float linear_v, float angular_v` | Wheel velocity (Jetson does nav math) |
| `CMD_ARM` | `uint8 joint_id, float target` | Move an arm joint to a position |
| `CMD_STOP` | — | Immediate halt |
| `HEARTBEAT` | `uint32 seq` | Liveness ping (see safety) |
| `TELEMETRY` | encoder ticks, arm pos, battery, status | STM32 → Jetson feedback |
| `CMD_WHOAMI` | — | Jetson asks "which board are you?" on connect |
| `IDENTITY` | `uint8 role` (`ROLE_DRIVE`/`ROLE_MOTION`), `fw_version` | Reply to `CMD_WHOAMI`; **must** match the expected role before the Jetson arms that board ([[orio_stm32_port_identification]]) |

## STM32 firmware = PLC scan loop + real-time control

- **Comms ISR/task** — receive bytes, parse frames, validate CRC, update
  *setpoints* (target velocity, target arm angle). "Read inputs" phase.
- **Control loops on hardware timers** (deterministic, ~1 kHz):
  - **Wheels** → push RPM/current setpoints to the FSESCs over UART/CAN
    ([[orio_fsesc_wiring]]); close a PID loop using wheel encoders for odometry.
  - **Arms / PTZ** → PWM position commands to servos (see below); no PID loop
    needed for hobby servos — they close their own position loop internally.

## PTZ / servo actuators — no motor driver needed

The Yahboom 2DOF PTZ (`yahboom_2dof_ptz.pdf`) is **not** bare DC motors — it's
two **metal digital servos**, so **no motor driver / H-bridge is required**.
Each servo has its own driver electronics and position feedback loop built in;
the STM32 just feeds it a PWM control signal.

- **Pan (horizontal)**: 20 kg·cm, 270° digital servo.
- **Tilt (vertical)**: 25 kg·cm, 180° digital servo.
- Each servo = 3 wires: **V+ / GND / PWM signal**.

Drive each from a **timer PWM channel** (two total): standard hobby-servo
**~50 Hz frame, 1.0–2.0 ms pulse** → angle. On NUCLEO-F103RB any timer-capable
Arduino pin works (UM1724 Table 12) — e.g. D11=PA7 (TIM3_CH2), D10=PB6
(TIM4_CH1), D5=PB4 (TIM3_CH1), D6=PB10 (TIM2_CH3). A `CMD_ARM joint_id, target`
maps to the servo's pulse width in the control loop.

Two gotchas:
1. **Power the servos from a separate ~7.4 V supply, not the Nucleo rails** — a
   20/25 kg digital servo draws >1 A under load. Yahboom pairs this PTZ with a
   7.4 V lithium battery. **Tie that supply's ground to the STM32 ground** so
   the PWM signal shares a reference.
2. **Signal level**: STM32 PWM is 3.3 V; most digital servos accept it, but add
   a level shifter on the signal line if a servo expects ~5 V signaling.

Yahboom's own demos route the servos through a **24-channel servo driver
board** (`yahboom_2dof_ptz.pdf` p.13–17) — that's a PWM fan-out / power board,
**not** an H-bridge motor driver, and is overkill for just 2 servos. Direct
STM32 timer PWM + a separate 7.4 V rail is enough.
- **Telemetry task** — periodically send odometry/status up so the Jetson can
  localize and plan.
- Use FreeRTOS/ThreadX or a bare-metal superloop + timer ISRs.

## Safety — non-negotiable

- **Heartbeat watchdog**: Jetson sends `HEARTBEAT` every ~50–100 ms. If the
  STM32 hears none within a timeout (~200 ms), it **stops the wheels and holds
  the arms** — covers Jetson crash, cable unplug, or software hang (incl. a
  stalled cloud-LLM call).
- **Hardware IWDG** on the STM32 so firmware lockup also fails safe.
- **E-stop** input that cuts motor drive independent of firmware.
- **Bounds-check every command** (joint limits, max velocity) before it reaches
  an actuator.

## KB gaps to close
- Jetson Orin Nano datasheet (exact 40-pin UART pins / voltage).
- Exact rated voltage / signal level of the specific 2DOF PTZ servos (confirm
  7.4 V and 3.3 V-vs-5 V signaling against the actual servo spec).
