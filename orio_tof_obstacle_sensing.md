# Orio — ToF sensors for the obstacle blind spot below the camera band

**Status: planned, nothing built.** Written up while the reasoning was fresh so
the geometry and the traps do not have to be rediscovered when the parts arrive.
The stereo obstacle policy is `orio-jetson/tools/teleop_guarded.py` in the
`orio_dev` repo; the sector map it consumes is `orio/stereo.py`. See
[[orio_stereo_calibration]] for where the optics numbers come from.

## Why: the blind spot is a narrow slice, not a floor

The limit is not the lens. Depth is reduced over only a horizontal band of the
frame — `STEREO_BAND_TOP=0.35` / `STEREO_BAND_BOTTOM=0.71` in `orio/config.py`,
which is **-7.7 deg to +10.7 deg about the optical axis** (positive = down).
That band was tuned deliberately: the binned capture mode sees ~50 deg
vertically, and a wider band swept in floor, which reads as a permanent near
obstacle and would have the robot believe it is always blocked.

With the camera at height `H`, the band covers heights `[H - 0.19d, H + 0.14d]`
at distance `d`. The window **narrows as the robot approaches**, which is the
opposite of the intuition:

| distance             | vertical window | shortest obstacle seen (H = 0.8 m) |
|----------------------|-----------------|------------------------------------|
| 0.50 m (`--stop-m`)  | 16 cm           | 0.71 m                             |
| 1.20 m (`--clear-m`) | 39 cm           | 0.57 m                             |
| 4.0 m (max range)    | 130 cm          | 0.04 m                             |

**`H` is not yet measured** — 0.8 m is a placeholder. Measure the camera height
above the floor and redo the column before trusting any of it.

The failure this predicts: a chair seat, a low table, a doorway threshold or a
step is visible at 3 m, invisible from ~1.5 m in, and the policy reads that
disappearance as the road clearing. Not observed yet — the test runs so far have
used obstacles at camera height.

## Where it plugs in: fuse into `ObstacleMap`, never into `Avoider`

`orio/stereo.py` calls `ObstacleMap` "the handoff point ... a description of the
world, not a decision about it", and `Sector` is
`(index, angle_deg, distance_m, valid_frac)` with nothing about how the distance
was obtained. A ToF at a known mount angle *is* a sector reading. So fusion is a
`min()` per sector, applied before the map reaches the policy, and **`Avoider`
needs no changes at all** — the geometric corridor, the Schmitt trigger on the
stop floor, and the back-off logic all keep working on a map that simply has
better numbers in it.

Two wins that fall out of that for free:

- **Sector 0 stops being permanently unknown.** It reads UNKNOWN at 0% valid
  pixels forever (the undefined border rectification leaves at the frame edge,
  still 0% after calibration). Unknown is never steered toward, so the far left
  of every frame is currently a no-go zone. A ToF covering it makes it real.
- **The sub-`STEREO_MIN_RANGE_M` hole closes.** Stereo cannot triangulate closer
  than 0.25 m, so something at 0.15 m reads unknown. A VL53L1X reads from ~4 cm.

## Three traps

1. **A down-angled ToF sees the floor** at a fixed range set by its mount
   geometry. Fed in raw, that recreates exactly the problem `STEREO_BAND` was
   tuned to avoid: a phantom obstacle that makes the robot believe it is
   permanently blocked. Each sensor needs its expected floor range from the
   mount geometry, and only *shorter* returns count as obstacles.
2. **Longer than expected is a cliff**, not clear road — a step down, a stair
   edge, a table edge. The policy has no concept of this today, and it is the
   one thing a downward ToF gives that no other sensor on the robot can.
3. **"No return" must map to `None`, never to max range.** The VL53L1X reports a
   range status per measurement; a low-confidence reading passed through as
   4.0 m means "clear" to the policy. Same rule as `valid_frac` — unknown is not
   clear — and the one that bites hardest, because the failure is silent and
   reads as safe.

## Wiring: prefer the STM32

Put them on the STM32 rather than the Jetson. It already runs a deterministic
scan loop, and multiple VL53L1X boot at the same address (0x29) and need
sequential XSHUT toggling at startup to reassign — firmware-shaped work, not
Python-shaped. The link has room: `orio/drivetrain.py` already defines
`CMD_STATUS = 0x82` carrying `WheelTelemetry` Jetson-ward, so ranges can ride an
existing frame instead of needing a second bus. See
[[orio_jetson_stm32_protocol]].

The Jetson alternative works if wanted: I2C bus 7 carries only the camera's
ICM20948 IMU at 0x68/0x69 (see [[orio_stereo_camera_imu]]), so a VL53L1X at 0x29
does not collide, and bus 7 is separate from the `cam_i2cmux` buses 9/10 the
sensors sit behind.

**Timestamps:** `ObstacleMap` carries a single timestamp and the avoider halts
on `--stale-s`. Fusing a ~50 Hz ToF with a ~30 Hz stereo map must stamp with the
**older** of the two, or a fresh ToF reading will mask a frozen camera — the
exact failure the staleness check exists to catch.

## Placement: the rear one may matter most

The forward-facing case is the obvious one, but the corridor was widened to a
0.40 m half-width for Orio's real 0.70 m track, and that moved the distance
inside which turning cannot clear the corridor from 0.48 m to 0.76 m — outside
`--stop-m 0.50`. Back-off therefore went from a last resort to the routine
escape, and back-off **reverses blind**: there is no rear sensor, which the code
says outright. A single rear ToF is doing more safety work than a front one
until `--stop-m` is raised past 0.76 m.

## Before building

- Measure camera height `H` above the floor; redo the table above.
- Decide mount angles, and compute each sensor's expected floor range from them
  (trap 1) before writing any fusion code.
- Re-check the band by eye in `tools/stereo_debug.py` — the original tuning was
  visual, and the note in `config.py` says so.
