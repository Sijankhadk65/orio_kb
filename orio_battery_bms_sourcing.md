# Orio — Battery pack & BMS sourcing (candidate parts)

Candidate off-the-shelf battery packs and BMS boards for Orio's drive system,
all kept **inside the Flipsky FSESC4.20 50A input window (~8–60 V)**. Pairs with
the rail architecture in `orio_power_architecture.md` and the isolation rules in
`orio_fsesc_wiring.md`.

> Status: **SELECTED** (2026-06-16). Final spec lives in
> `orio_power_architecture.md` → "Selected pack + BMS (locked)":
> **10S4P Li-ion 21700, ~16 Ah (~575 Wh), high-drain cells**, with a
> **10S common-port smart BMS rated 80 A continuous** (full charge + discharge
> protection), an ~80–100 A main fuse, and a 42 V charger. Chosen for the
> design point: balanced duty (~150 W avg) → **~3 h runtime**. The candidate
> parts below remain as sourcing references. Still to do: ingest the actual
> pack/BMS datasheet once purchased.
>
> Status update (2026-06-16): **Phase 0 will reuse the hoverboard's own battery**
> (free, voltage-correct) — see below. The 10S4P spec above is the **runtime
> upgrade path**, deferred until endurance is actually needed.

## Phase 0 — prototype power source: reuse the hoverboard battery

**Use the battery that came with the donor hoverboard (the same one the drive
motors were sourced from) to bring Orio up.** It's free and its voltage is a
*perfect* match — a hoverboard pack is **10S, 36 V nominal / 42 V full**, i.e.
dead-center in the FSESC's 8–60 V window and exactly the motors' rated voltage
(no conversion games). This is the smart budget move for the bring-up phase.

**The tradeoff is capacity/current, not voltage.** A hoverboard pack is almost
always **10S2P, ~4.0–4.4 Ah (~145–160 Wh)** — about **¼** of the locked 16 Ah.
Realistic runtime:

| Duty | Runtime |
|---|---|
| Light (aux + gentle motion, ~100 W) | ~1.3 h |
| Balanced (~150 W) | **~45–50 min** |
| Hard driving | ~10–15 min |

So it's a **prototype / bench / short-demo** battery — enough to validate the
whole stack and get the robot moving, not an all-day pack. Upgrade to a 10S4P for
endurance later; nothing else changes because the voltage is identical.

**Critical rule: cap the FSESC current to protect the 2P pack.** A 2P pack can't
safely source the ~60 A pair-stall peak (~30 A/cell — too high for hoverboard
cells). Set conservative FSESC limits (**~10 A/motor, ~20 A total**) — which the
VESC checklist already suggests starting at anyway. A slow indoor robot doesn't
need the big peak.

**Four checks before trusting it:**

1. **Peak current** — handled by the FSESC current cap above (~10 A/motor).
2. **Built-in BMS rating** — hoverboard BMSs are typically only ~10–15 A
   continuous; that *barely* covers our ~13 A balanced draw and **may trip under
   hard acceleration** (a trip is protection working, not damage). Note its
   rating if the board is readable.
3. **Output behavior** — measure voltage across the discharge leads.
   **~36–42 V present** = always-on, good. **0 V** = some hoverboard BMSs need a
   handshake/enable signal from the original mainboard before they output;
   solvable, but you'd need to find the enable pin.
4. **Cell health** (if used/old) — confirm it charges to ~42 V and the 10
   cell-group voltages are balanced (within ~0.05 V). A tired pack sags under
   load and yields even less runtime.

> Pairs with the FSESC current-limit settings in `orio_fsesc_wiring.md` and the
> rail architecture in `orio_power_architecture.md`. When endurance is needed,
> move to the 10S4P pack + 60–80 A BMS in the budget/concrete-parts sections
> below — same 36 V, just more Ah.

> Context: a **96 V** pack was considered and rejected — it is ~36 V over the
> FSESC4.20's ceiling and ~5× the Jetson Orin Nano's 9–20 V input, so it would
> destroy hardware on power-up. 96 V is EV/e-motorcycle class, wrong for Orio.

## ⚠️ Sizing rule that dominates everything: BMS continuous current

Two distinct current ceilings now that the motor specs are known:

- **What the motors actually draw:** ~10 A continuous, 15–30 A stall *each* →
  **~20 A cont / ~60 A peak for the pair.** This is the realistic discharge load
  and what you'd set the FSESC current limits to (VESC checklist: start ~15–20 A).
- **What the FSESCs *could* pull:** each board is rated **50 A cont / 240 A peak**
  (manual p.1), so two unconfigured boards could in theory pull far more than the
  motors need. The configured current limit is what protects against this.

A BMS rated below the real worst-case will **trip or cut out mid-drive** (sudden
dead-stop). So either:

- **Charge-only / balance BMS + a main fuse**, letting each FSESC's own
  low-voltage cutoff handle discharge protection (standard RC practice), **or**
- A **BMS sized to the real peak (≥60–80 A continuous)** to protect discharge
  through the BMS itself.

The common 20 A / 40 A protection boards below are fine for charge protection and
light cruising, but are a bottleneck against the ~60 A pair-stall peak — do not
rely on them for full-power discharge protection.

## Recommended: 10S (~36 V nominal, ~42 V full) — matches the motors

The hub motors are 36 V (10S) parts, so a **10S pack runs them at rated
voltage** — full rated speed without overdriving FSESC current to compensate for
undervolting. Sits mid-window for the FSESC's 8–60 V. This is the pack voltage
to source.

- **10S Li-ion** (36 V nominal, 42 V full) — best energy density for runtime; the
  natural fit for a 36 V hoverboard-class hub motor (this *is* the hoverboard
  battery voltage). Source a 10S pack + 10S BMS sized to the real discharge peak
  (see sizing rule above), or 10S LiPo if you want maximum discharge headroom.
- Match the BMS to the **~60 A pair-stall peak** if protecting discharge through
  it; otherwise charge-only BMS + main fuse and rely on FSESC cutoff.

### Concrete parts (real listings, verified June 2026)

**Recommended combo: bare 10S4P P42A pack + separate 80 A smart BMS.** Buying a
bare pack (no built-in BMS) and adding a correctly-sized BMS avoids the common
trap of a pack shipping with a 40 A BMS that bottlenecks the ~60 A pair-stall
peak.

**Battery pack — top pick:**
- **DIY Electric Skateboard — 10S4P 36 V 16.8 Ah** — near-literal match to the
  locked spec: **Molicel P42A 21700** cells, 16.8 Ah, spot-welded in-house (USA),
  rated to **~180 A discharge** (huge margin over our ~60 A peak), sold **bare /
  no BMS** (ideal — we add our own).
  https://diyelectricskateboard.com/products/10s4p-battery-pack

  Alternatives:
  - **EM3ev 36 V 10S4P "King Shark" / "Super Shark"** — quality CNC-spot-welded
    e-bike packs, but bundled smart BMS is only **~40 A continuous** (below our
    60 A peak) — only use if you spec a higher BMS or treat its BMS as
    charge/light-load protection. https://em3ev.com/shop/em3ev-36v-10s4p-21700-king-shark/
  - **Nexun self-assembly 10S4P 36 V 16–20 Ah (DP21700-4)** (EU source):
    https://nexun.pl/en/products/self-assembly-e-bike-battery-10s4p-36v-dp21700-4-16-20ah-1405.html

**BMS — top pick:**
- **DALY Smart BMS 10S 36 V 80 A, common port, Bluetooth** — exactly the locked
  spec: 80 A cont (> ~60 A peak), common port, full protection (over/under-V,
  over-current, short, temp), BT SoC telemetry.
  https://srikobatteries.com/product/daly-bms-10s-36v-lithium-ion-80a-common-port-battery-protection-module/
  (Amazon equiv, 80 A + CAN + BT: https://www.amazon.com/DALY-Parallel-Communication-Bluetooth-Parameter/dp/B0BBVGLP56 )

  Upgrade — **DALY 10S 36 V 100 A smart BMS w/ UART + CAN + RS485 + BT + fan**:
  https://www.amazon.com/DALY-Management-Communication-Bluetooth-Monitoring/dp/B0B8ZJ7CGD
  More headroom (100 A), and its **UART/CAN telemetry** can feed pack SoC/voltage
  straight to the STM32 or Jetson over the same kind of serial/CAN link the rest
  of Orio uses (see `orio_jetson_stm32_protocol.md`) — far more useful on a robot
  than a phone-only app. (100 A common-port also at JAG35:
  https://jag35.com/products/daly-bms-10s-36v-100a-common-port-waterproof )
  JBD / Jiabaida make equivalent 10S 80 A smart boards if DALY is out of stock.

> ⚠️ Verify at checkout: cell type (**P42A / 40T / 30T**, *not* low-drain M50LT —
> it's only ~14.6 A/cell, marginal at the 15 A/cell stall peak) and that the BMS
> is genuinely **≥80 A continuous**. Listings and prices change.

> ⚠️ Do **not** use a **6S LiPo (22.2 V)** here — it undervolts the 36 V motors
> (~40% lower top speed, higher current for the same power). 6S was the original
> guess before the motor spec was known; it no longer applies.

## Alternative: 13S (~48 V nominal, 54.6 V full) — more runtime, still < 60 V

Higher than the motor's 36 V nominal but legal for the FSESC (≤60 V) and for a
36 V hub motor (hub motors tolerate some overvolting for more speed), with ~5 V
margin below the FSESC ceiling. Use only if you specifically want more
range/speed and accept running the motor above its nominal voltage.

- 48 V 13S6P Li-ion pack kit + 13S BMS (DIY box):
  https://www.ebay.com/itm/284469530546
- 48 V 13S 20 A BMS board alone (~$25, 1-yr warranty):
  https://www.american-electric.co/products/48v-13s-20a-bms

Caveat: a 20 A BMS is well below the ~60 A pair-stall peak — treat as charge /
light-load protection or size up.

## To finalize (open items)

1. ~~**Drive motor specs**~~ ✅ **Done** — 36 V / 10S hub motors, ~10 A cont,
   15–30 A stall each (`hubmotor_control_reference.pdf`). Drives the 10S choice.
2. ~~**Target runtime / capacity**~~ ✅ **Done** — balanced ~150 W, 2–3+ h →
   **~16 Ah (10S4P)**. See `orio_power_architecture.md`.
3. ~~Re-ingest the FSESC manual~~ ✅ **Done** — confirmed 8–60 V / 3–13S /
   50 A cont / 240 A peak (`673354825-FSESC-4-12-50A-MANUAL-20181106-pdf.pdf`).
4. ~~Lock a specific 10S pack + correctly-rated BMS~~ ✅ **Done** — 10S4P ~16 Ah
   Li-ion + 10S 80 A smart BMS, recorded in `orio_power_architecture.md`.
5. **Buy it, then ingest the pack + BMS datasheet** into `pdf/` and confirm the
   real cell/BMS current ratings match the budget. Still open.
