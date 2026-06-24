# Orio — Battery, BMS & power distribution architecture

How Orio is powered: **one battery pack, one main BMS**, branched into separate
regulated rails — with the motor rail kept electrically isolated from the
compute/logic rail. This is the standard mobile-robot approach and matches the
isolation rule already in `orio_fsesc_wiring.md`.

> Source note: this captures a design decision, not a datasheet. The **FSESC
> input window is now confirmed** from its manual — **8–60 V, 3–13S LiPo,
> 50 A continuous / 240 A peak** (`673354825-FSESC-4-12-50A-MANUAL-20181106-pdf.pdf`
> p.1; connection diagram p.2). The **drive-motor specs are now ingested** too
> (`hubmotor_control_reference.pdf` — 36 V / 10S hub motor, ~10 A cont, 15–30 A
> stall per motor). No battery/BMS datasheet is ingested yet; confirm the Jetson
> rail numbers against its datasheet when finalizing.
>
> **Jetson barrel-jack voltage confirmed: 19 V.** The bundled NVIDIA dev-kit
> DC supply is labelled **input 100–240 V~ 1.2 A 50–60 Hz, output 19 V ⎓ 2.37 A
> (~45 W)** — so the DC power jack runs at **19 V**. (The ingested Orin Nano doc
> `jetson-orin-datasheet-nano-developer-kit-3575392-r2.pdf` is only the marketing
> one-pager: it gives the **7–25 W** envelope and lists a "USB Type-C (UFP)" port
> + a "DC power jack" but **no input voltages** — the 19 V comes from the supply
> label, not the PDF.)
>
> Board: Orio uses the **Flipsky FSESC 4.20 50A** (ordered). The ingested manual
> is the **4.12** 50A, used as the electrical proxy — same VESC family, identical
> 8–60 V / 3–13S / 50 A window. Swap in the 4.20-specific manual if/when obtained.

## Decision: single pack + single BMS, not a battery per device

- **One pack, one charger, one state-of-charge to track.** Per-device batteries
  mean multiple chargers, more weight, and packs that drain unevenly (motors die
  while the Jetson is still full).
- **One protection circuit** (over/under-voltage, over-current, short, cell
  balancing) guarding one pack is easier to get right than several.
- **One clean ground reference** for the whole robot. The wiring note already
  requires *"Always tie FSESC GND to Nucleo GND"* — a single pack makes that
  trivial; separate batteries complicate it.

## Critical rule: isolate motor power from logic power

The two **Flipsky FSESC4.20 50A** drives are a high-current, electrically noisy
load. On motor surge/brake they cause large voltage sag and switching noise on
the pack. If the Jetson and STM32 share that unregulated rail, you get
**brownout reboots and corrupted sensor readings** during hard acceleration or
stall.

This is already stated in `orio_fsesc_wiring.md`:

> *"Never power the Nucleo from the FSESC's motor battery. Motor power goes
> through the FSESC battery terminals; the Nucleo is powered separately."*

So: **one source, branched into protected rails.**

> Rendered wiring diagram: `orio_power_architecture.svg` (editable) /
> `orio_power_architecture.png`. The ASCII block below is the text version.

```
 10S Li-ion pack        ┌─ Motor rail ───── FSESC #1 (master) ─┐ drive motors
 (36 V nom / 42 V full) │  (raw pack, direct) FSESC #2 (slave) ┘ (high current, noisy)
   │                    │
 [ 10S BMS ]──[fuse]────┤
   80 A, discharge      │   ┌─ Buck 1: 36→19 V/2.5 A → Jetson Orin Nano (DC barrel jack, clean)
   protection           └───┤
                            ├─ Buck 2: 36→5 V/4 A → touchscreen + STM32 + camera + mic
                            └─ Buck 3: 36→7.4 V/10 A → 3× PTZ servos (2 arm + 1 neck)
```

- **FSESCs** connect to the battery terminals directly — they expect raw pack
  voltage. Confirmed window: **8–60 V (3–13S LiPo), 50 A continuous / 240 A
  peak per board** (FSESC 4.12 50A manual p.1).
- **Jetson Orin Nano** (7–25 W) gets its **own** buck (Buck 1) with generous bulk
  capacitance, kept off the noisy logic buck. **Power it via the 19 V DC barrel
  jack, not 5 V USB-C:** USB-C at 5 V/3 A is only 15 W and **cannot sustain the
  25 W "MAXN Super" mode** — NVIDIA directs you to the barrel jack for full-power
  operation. The bundled dev-kit supply is **19 V ⎓ 2.37 A (~45 W)**, so Buck 1
  outputs **19 V** to match. 5 V USB-C remains a *low-power-only* fallback.
- **Touchscreen (RC070N, 5 V/3 A), STM32 Nucleo, stereo camera (IMX219), I2S
  mic** share Buck 2 on the 5 V logic rail. STM32 never powered off motor
  battery — see `orio_fsesc_wiring.md`.
- **3× PTZ servos** (2 arm + 1 neck, **7.4 V** — confirmed from the Yahboom 2DOF
  PTZ datasheet equipment list + p17) get their own Buck 3 — arm servos draw
  holding current under load, plus stall spikes, so isolate them from logic.
- No standalone speaker or external encoders in this build (touchscreen has
  built-in speakers; hub motors use their integrated Hall sensors).

## Connection topology: all loads are in PARALLEL on the 36 V bus

Every branch off the pack — both FSESCs and all three bucks — is wired **in
parallel** across the 36 V bus: each connects **+ to the 36 V rail** and **– to
the common ground**. Nothing in the distribution is in series.

```
 36 V bus (+) ●──────┬────────┬────────┬────────┬────────┐
                     │        │        │        │        │
                  FSESC#1  FSESC#2   Buck1    Buck2    Buck3
                     │        │        │        │        │
 GND (–)      ●──────┴────────┴────────┴────────┴────────┘
```

- **Voltage is shared, current is divided.** Every branch sees the full ~36 V;
  each draws only the current it needs, independently. A motor pulling 30 A on
  stall does **not** force that current through the Jetson's buck — each branch
  is its own loop back to the pack.
- **Why not series:** a series string would *split* the 36 V across the loads
  (none would get the voltage it needs) and *force the same current* through all
  of them, so one open-circuit fault would kill the whole chain. Power
  distribution is therefore always parallel.
- **The only series is *inside* the pack.** "10S4P" describes the cells:
  **10 in series** (3.6 V × 10 = 36 V — that's how the pack voltage is built) and
  **4 in parallel** (for capacity/current, ~16 Ah / 60 A peak). So series makes
  the voltage *inside* the battery; everything downstream hangs off that pack in
  parallel. Two distinct layers — don't conflate them.
- **Wiring implication:** the 36 V bus is a shared positive node and a shared
  ground node (a small bus bar / distribution block), with each FSESC and buck
  tapped off it. This is also why the single common ground rule matters — all
  these parallel returns share one ground reference (see `orio_fsesc_wiring.md`).

## Pick pack voltage to suit the motors

The motors/FSESCs are the dominant load and the least flexible on voltage.
**Choose the pack's cell count to land inside the FSESC's 8–60 V window, then
regulate *down* for everything else.** Bucking down is cheap and clean; boosting
a too-low pack up to motor voltage is not.

The hub motors are now known to be **36 V nominal (10S)** hub motors
(`hubmotor_control_reference.pdf`). So:

- **Target ~10S (36 V nominal, ~42 V full).** This sits comfortably mid-window
  for the FSESC's 8–60 V and runs the motor at its rated voltage — full rated
  speed without overdriving FSESC current to make up for undervolting.
- A **6S LiPo (22.2 V)** pack would *undervolt* these 36 V motors (~40% lower
  top speed, higher current for the same power) — avoid it for these motors,
  despite being the common hobby default. See `orio_battery_bms_sourcing.md`.

## Finalized load budget

Design point chosen: **balanced duty (~150 W average), 2–3+ h runtime, full
discharge-protection BMS.**

| Load | Rail | Typical | Peak |
|---|---|---|---|
| 2× drive motors (via FSESC) | 36 V pack, direct | ~100 W cruise (variable) | ~700 W rated / ~2.2 kW stall (brief) |
| Jetson Orin Nano | Buck 1, 19 V (barrel jack) | ~15 W | 25 W |
| Touchscreen RC070N | Buck 2, 5 V/3 A | 15 W | 15 W |
| 3× PTZ servos (2 arm + 1 neck) | Buck 3, 7.4 V | ~10–15 W (arm holding) | ~45 W (3× stall) |
| Stereo camera (IMX219) | Buck 2 / Jetson | ~2 W | 3 W |
| STM32 Nucleo | Buck 2, 5 V | ~0.5 W | 1 W |
| I2S mic (SPH0645) | 3.3 V | <0.1 W | — |
| **Non-motor subtotal** | | **~40 W (~1.1 A @ 36 V)** | **~60 W + spikes** |

**Current the BMS/fuse must survive:** continuous active ~5–13 A; **peak ~60 A**
(both motors stalling simultaneously, brief). Aux side is ~1 A — negligible vs.
the motors.

## Selected pack + BMS (locked)

- **Pack: 10S4P Li-ion 21700, ~16 Ah (~575 Wh), 36 V nominal / 42.0 V full /
  ~30 V (3.0 V/cell) empty.** Use **high-drain cells** (e.g. Molicel P42A,
  Samsung 40T/30T, LG M50LT) so 4P comfortably sources the ~60 A peak (~15 A per
  cell). Lands at **~2.9–3.1 h at the balanced ~150 W** design point.
  - Li-ion (not LiPo): far better energy density for a multi-hour pack and longer
    cycle life; the ~60 A peak is brief, so high-drain 21700s in 4P cover it.
- **BMS: 10S common-port smart BMS, 80 A continuous** (e.g. Daly / JBD / JiaBaiDa
  10S 80 A). Handles charge **and** discharge protection (over-current, short,
  cell over/under-voltage, balancing). 80 A sits above the ~60 A peak and well
  above the ~13 A continuous, with margin toward the FSESCs' theoretical pull.
  Smart/Bluetooth variant gives state-of-charge telemetry — useful on a robot.
- **Main fuse: ~80–100 A** fast-blow (or resettable breaker) on pack positive,
  as a backstop even with the discharge BMS.
- **Charger: 42.0 V (10S) Li-ion charger, ~3–5 A** (≈3–5 h full charge at 16 Ah).
- **Main leads / connector: 10 AWG**, XT90 or AS150 — sized for the 60 A peak.

## DC-DC rails (sized)

- **Buck 1 — 36 → 19 V @ 2.5 A** → Jetson Orin Nano via the **DC barrel jack**
  (own buck, isolated from logic noise). 19 V matches the bundled dev-kit supply
  (**19 V ⎓ 2.37 A, ~45 W**); 19 V × 2.5 A = ~47 W gives headroom over the 25 W
  peak. **Do not** rely on 5 V USB-C: at 5 V/3 A = 15 W it can't hold the 25 W
  MAXN Super mode; usable only as a low-power fallback. (The dev-kit barrel jack
  tolerates a wider input range, but 19 V matches the stock supply and is the
  safe target.)
- **Buck 2 — 36 → 5 V @ 4 A** → touchscreen (3 A) + STM32 + camera + mic.
- **Buck 3 — 36 → 7.4 V @ 10 A** → the 3 PTZ servos (holding current + stall).
  7.4 V confirmed from the Yahboom 2DOF PTZ datasheet (equipment list + p17).

## Remaining open items

- **Ingest the chosen pack + BMS datasheet** into `pdf/` once purchased, then
  confirm cell current ratings and BMS peak/continuous match the numbers above.
- ~~Confirm the PTZ servo operating voltage~~ ✅ **Done** — **7.4 V** per the
  Yahboom 2DOF PTZ datasheet (equipment list "7.4v battery"; p17 "7.4V battery
  pack"). Buck 3 set to 7.4 V accordingly.
