# Orio — Flipsky Mini FSESC4.20 50A ↔ STM32 Nucleo wiring

How Orio's two drive motors are controlled: each motor is driven by a Flipsky
Mini **FSESC4.20 50A** (a **VESC-based** ESC running VESC firmware, configured
over USB with the **VESC Tool** app). The STM32 Nucleo issues drive commands.

> Source note: the STM32-side pins/jumpers below come from the Nucleo manual
> UM1724 (in `pdf/`). The FSESC electrical/connector details are now confirmed
> from the Flipsky manual (`673354825-FSESC-4-12-50A-MANUAL-20181106-pdf.pdf`,
> p.1 specs + p.2 connection diagram).
>
> Board: Orio uses the **Flipsky FSESC 4.20 50A** (ordered). The ingested manual
> is the **4.12** 50A, used as the electrical/connector proxy — same VESC family
> (8–60 V, 3–13S, 50 A) with the same connector set. Swap in the 4.20-specific
> manual if/when obtained.

## Confirmed specs (FSESC 4.12 50A manual p.1)

- **Input: 8–60 V (3–13S LiPo).** **50 A continuous / 240 A peak.** BEC 5V@1.5A.
- Sensor & sensorless brushless; VESC-based, configured over USB with VESC Tool.
- Control interfaces: PPM (RC servo), analog, UART, I2C, USB, CAN-bus.

## Connector pinout (FSESC 4.12 50A connection diagram, p.2)

Four labelled connectors plus USB, battery terminals, and 3-phase motor output:

| Connector | Pins | Use |
|---|---|---|
| **(1) SENSE** | H1, H2, H3, TMP, 5V | Motor Hall-sensor signals + temp ("if the motor has hall sensors") |
| **(2) CAN** | CAH (CANH), CAL (CANL), 5V | Daisy-chain the second FSESC over CAN |
| **(3) COMM** | 5V, 3.3V, ADC, TX, RX, ADC2 | **UART (TX/RX) lives here** — STM32 connects here; also analog/ADC |
| **(4) SWD** | NC, RST, DIO, CLK, 3.3V | SWD programming/debug |
| **RECEIVER (PPM)** | SIN, 5V, GND | Servo/PPM pulse input for one-way throttle |

The hub motors have Hall sensors (3× Hall, see `hubmotor_control_reference.pdf`),
so wire the motor's Hall cable into the **SENSE** port and run sensored FOC.

## Logic levels and power — read first

- VESC UART and PPM are **3.3 V logic**, matching the STM32 → **wire directly,
  no level shifter** needed.
- **Always tie FSESC GND to Nucleo GND** (common ground).
- **Never power the Nucleo from the FSESC's motor battery.** Motor power goes
  through the FSESC battery terminals; the Nucleo is powered separately (USB or
  its own VIN). Leave the FSESC comms-connector +5 V disconnected from the
  Nucleo.

## Control options

| Method | Wires | Use for |
|---|---|---|
| **UART** (chosen) | STM32 TX→FSESC RX, STM32 RX→FSESC TX, GND | Bidirectional: send duty/current/RPM commands **and** read telemetry (RPM, current, motor temp, battery). |
| **PPM / servo** | STM32 timer PWM → FSESC PPM signal pad, GND | Simple one-way throttle (1–2 ms pulse, ~50 Hz, 1.5 ms = neutral). |

## Chosen approach for Orio (two-motor differential drive)

1. **Daisy-chain the two FSESCs over CAN** (CANH↔CANH, CANL↔CANL). Give each a
   unique CAN ID in VESC Tool.
2. **STM32 talks to the master FSESC over a single UART**; the master forwards
   commands to the slave over CAN. This keeps STM32 wiring to one UART.

### UART wiring (crossover!)
```
STM32 UART_TX  ──→  FSESC(master) RX
STM32 UART_RX  ──→  FSESC(master) TX
STM32 GND      ──→  FSESC(master) GND
```

### Which Nucleo UART pins
USART2 sits on **PA2 (TX, D1) / PA3 (RX, D0)** but is wired to the ST-LINK
virtual COM port by default. Two choices (UM1724 §7.10–7.11):

- **Use a different UART** (preferred — keeps USB debug printf). On
  NUCLEO-F103RB, USART3 = **PC10 (TX) / PC11 (RX)** on the morpho header.
- **Free USART2 to the header:** SB62 + SB63 **ON**, SB13 + SB14 **OFF**
  (loses the USB virtual COM port).

### VESC Tool config
App Settings → App = **UART** (or PPM+UART), baud commonly **115200**. On the
STM32, port a VESC UART packet library (`bldc_interface` / `vesc_uart`) and send
`COMM_SET_DUTY` / `COMM_SET_CURRENT` / `COMM_SET_RPM`.

## PPM fallback (if not using UART)
Feed a servo pulse into the FSESC PPM signal pad from a timer pin. Header
timer-capable pins on NUCLEO-F103RB (UM1724 p.40–41): **D10 PB6 = TIM4_CH1**,
**D9 PC7 = TIM3_CH2**, **D5 PB4 = TIM3_CH1**, **D6 PB10 = TIM2_CH3**,
**D3 PB3 = TIM2_CH2**. Set App = PPM in VESC Tool and calibrate the pulse range.
Exact pins/timers vary by Nucleo variant.
