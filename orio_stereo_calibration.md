# Orio stereo calibration (IMX219-83 on Jetson Orin Nano)

How to produce a real stereo calibration for the IMX219-83 pair, replacing the
approximate fallback optics in `orio/config.py`. Budget ~15 minutes. You need
the Jetson's screen — `tools/calibrate_stereo.py` shows a live window.

Without calibration, depth uses published optics plus a measured row offset:
obstacles rank correctly, but absolute metres carry real error and everything
downstream is flagged `(uncalibrated, approximate)`.

## The target

`orio-jetson/docs/checkerboard_9x6_24mm_a4.pdf` — A4 landscape, 10x7 squares of
24 mm, which is **9x6 inner corners**, matching the tool's defaults. Verified:
`cv2.findChessboardCorners(img, (9,6))` finds all 54 corners in it.

1. **Print A4 landscape at 100% / "actual size".** Any "fit to page" or "scale
   to fit" silently rescales the squares and poisons the entire calibration.
2. **Check the 100 mm reference bar** printed under the board with calipers. If
   it is not 100 mm, the print was rescaled — reprint, don't compensate.
3. **Tape it flat to rigid card or a clipboard.** A bowed sheet is the single
   most common cause of a plausible-looking but wrong calibration.

## Steps

### 1. Measure a square with calipers

Do not assume 24 mm — measure the print you actually made. Span several squares
and divide (e.g. measure 5, divide by 5) for a better number.

This value sets the scale of the whole calibration. If it is 4% off, every
distance Orio ever reports is 4% off.

### 2. Free both cameras

```bash
pkill -f stereo_debug; pkill -f orio      # also ORIO_STEREO=0, ORIO_VISION_DEBUG=0
```

Stereo needs BOTH sensors. Argus lets a second client open a sensor happily and
only starves at read time, so contention shows up as a confusing read failure
rather than an open failure. See [[orio_csi_camera_troubleshooting]].

**Put the light on.** Sub-pixel corner refinement degrades badly in noise, and
these sensors run analog gain to maximum in a dim room.

### 3. Run the tool

```bash
cd ~/Development/orio_dev/orio-jetson
uv run python tools/calibrate_stereo.py --square-mm <your measured value>
```

Keys: **SPACE** captures a pair · **C** calibrates and saves · **Q** quits
without saving.

The header reads `BOARD OK` in green only when *both* eyes see the whole board.
SPACE outside that state is refused, and the tool says so.

### 4. Capture 20+ pairs, deliberately varied

This is where calibrations are won or lost. Aim for coverage, not count —
twenty genuinely different poses beat fifty near-duplicates.

- **Tilt — this matters most.** Rotate the board ±30-40° about both axes. Flat-on
  views cannot constrain the lens distortion model; tilted ones can. A stack of
  face-on captures produces a confident, wrong result.
- **Position in frame — push the board right into the corners and edges.**
  Distortion is only *measured* where corners actually landed; everywhere else
  the solver extrapolates, and it extrapolates badly. Centre-heavy captures fit
  the middle beautifully and invent the periphery. This is not a nicety: on the
  2026-09-06 calibration it was the direct cause of a depth map that was half
  black (see "A depth map that is mostly black", below). The tool now measures
  the coverage it got and warns you before saving.
- **Distance.** ~0.4 m out to ~1.5 m, weighted toward the range that matters for
  obstacles.
- **Roll.** Turn the board in-plane a few times too.

### 5. Press C and read the output critically

```
left  coverage:  closest approach to each edge — left 8%  right 5%  top 9%  bottom 7%
right coverage:  closest approach to each edge — left 6%  right 9%  top 8%  bottom 6%
distortion model: k1,k2 only (k3 and tangential fixed at 0)
intrinsics RMS: left 0.xxx px, right 0.xxx px
stereo RMS:     0.xxx px
baseline:       ~60.0 mm (published: 60.0 mm)
```

Three checks, all of which the tool warns on:

- **Edge coverage under 10% on all four edges, both eyes.** This is the check
  that was missing when the first calibration went wrong. A warning here means
  the distortion model is extrapolated rather than measured, and rectification
  will blank part of the depth map.
- **Stereo RMS well under 1 px** (under ~0.4 is good). High means a bowed board,
  too few angles, or a wrong `--square-mm`.
- **Baseline near 60 mm.** If it is not, `--square-mm` is wrong — that is the
  tell, because the solved baseline scales linearly with it.

If any of these is off, press **Q** and recapture. A bad calibration is worse
than none: it looks authoritative, and saving it stops the `uncalibrated`
warning that would otherwise tell you not to trust the metres.

### Re-solving without recapturing

The corner correspondences are saved into the npz alongside the result, so the
model can be re-fitted in seconds without touching the cameras:

```bash
uv run python tools/calibrate_stereo.py --refit                     # constrained (default)
uv run python tools/calibrate_stereo.py --refit --full-distortion   # k3 + tangential too
```

Recapturing is the slow, fiddly half of calibrating; the solve is instant. Use
`--refit` to answer "would a different distortion model have done better?"
rather than shooting the board again. (Calibrations saved before 2026-09-06 have
no stored corners and the tool says so.)

### 6. Verify

Saves to `models/stereo/calibration.npz`, picked up automatically on next start.

```bash
uv run python tools/stereo_debug.py
```

The `(uncalibrated, approximate)` suffix should be gone from the overlay.
Sanity-check one reading: put something at a tape-measured 1.0 m and see what
the middle sector says.

The left pane shows the **rectified** left eye, not the raw capture — that is
the frame the depth map is computed in, and the raw one is displaced from it far
enough to make a side-by-side comparison meaningless. Black borders in the left
pane are therefore real and expected: they are the part of the output frame that
rectification leaves undefined, and no depth can exist there.

## The distortion model: constrained by default

`calibrateCamera` is called with `CALIB_FIX_K3 | CALIB_ZERO_TANGENT_DIST`, so
only `k1` and `k2` are fitted. The IMX219-83 is spec'd at **<1% distortion**; a
full five-term rational model has far more freedom than that lens needs, and
freedom it cannot support becomes overfitting.

Measured on the first (2026-09-06) calibration, fitted unconstrained, left eye:

```
k1=-0.0950  k2=+0.2680  k3=-0.2943
radial correction at  25% of frame radius:  -0.50%
                      50%:                  -1.16%
                      75%:                  -2.11%
                     100% (corner):        -12.24%   <-- turns over hard
```

Well behaved to 75% of the radius, then it falls off a cliff. That is the
signature of extrapolating past the data: the board never reached the corners,
so `k3` was unconstrained and ran free. The right eye, whose `k3` solved to only
-0.061, reached -2.8% at the corner and behaved far better. Use
`--full-distortion` to fit the full model, but only with genuine corner-to-corner
coverage to support it.

## A depth map that is mostly black

Black in `stereo_debug`'s depth pane means "unknown", and there are four
different reasons for it. They look identical on screen and have nothing to do
with each other, so measure before concluding.

Remapping a solid white image through the rectification maps separates
"no source data" from "SGBM could not match":

```python
ones = np.full((h, w), 255, np.uint8)
valid_left  = cv2.remap(ones, *est._maps[0], cv2.INTER_LINEAR) > 0
valid_right = cv2.remap(ones, *est._maps[1], cv2.INTER_LINEAR) > 0
```

**1. The `numDisparities` blind band on the left — structural, unavoidable.**
SGBM searches leftward from each pixel, so the leftmost `numDisparities` columns
can never match. At 320 wide with 64 disparities that is the left 20% of every
frame, permanently. `numDisparities` is derived from the actual focal length and
baseline against `STEREO_MIN_RANGE_M`, so it is a genuine trade: more near range
costs a wider blind band.

**2. Rectification leaves part of the output frame undefined.** With a
poorly-constrained distortion model the rectified principal point lands far from
the image centre — (245, 178) on a 320x240 frame, 85 px right and 58 px down —
which shoves real imagery into one corner and leaves the rest with no source
pixel at all. On the 2026-09-06 calibration this was **50% of the canvas**, and
it is the cause of the black band across the *top*. The fix is a recapture with
edge coverage, not a code change.

**3. Genuinely unmatched texture.** Blank walls, dim corners, glass. This is the
only one of the four that is about the scene rather than the geometry.

**4. `alpha` in `stereoRectify` trades FOV against undefined area.** `alpha=0`
crops to the rectangle both rectified images fully cover — no undefined pixels,
but on this rig a 1.66x zoom that throws away a third of the horizontal view and
inflates the focal length, which then demands more disparities and widens the
blind band from (1). Measured A/B on live frames:

```
alpha  hfov     numDisp  near     valid px  blind band  sectors reporting
 0.0   48.7 deg    96    0.23 m    34.4%      30%        4 of 7
-1.0   74.1 deg    64    0.21 m    38.7%      20%        6 of 7
```

`alpha=-1` (OpenCV's default scaling) wins on every axis and is what the code
uses. Its cost is visible undefined borders, which is (2) — honest black rather
than a narrowed view.

## Two bugs that produced exactly this (both fixed 2026-09-06)

Recorded because both were silent, and both would recur if the code were
rewritten from the same assumptions.

### Baseline in millimetres read as metres

`calibrate_stereo.py` builds its board model in **millimetres**, deliberately, so
the solved baseline is directly comparable to the published 60 mm. `T` is
therefore in mm, and so is `P2[0,3]`. `DepthEstimator._load_calibration` took
`P2[0,3] / P2[0,0]` straight into `_baseline_m` — a **1000x** error.

The symptom was not "distances look wrong". Every depth came out between 459 m
and 22,058 m, all of it past `STEREO_MAX_RANGE_M = 4.0`, so the range gate NaN'd
the entire map and `stereo_debug` showed **unknown everywhere**. The first
calibration ever saved was what exposed it; until then the fallback path (which
correctly uses metres) had always run.

`stereoRectify` is now given `T / 1000.0`, so `P2` and `Q` come out in metres.

### SGBM matching black against black in the undefined border

`cv2.remap` fills the undefined region (2, above) with **black — in both eyes**.
SGBM compares raw intensities, matched black against black, and returned a
confident disparity for a region containing no information at all. Measured:
**587 px (0.8% of frame) reporting a fabricated ~1.65 m**, 331 of them inside the
obstacle band. One sector flipped from `UNKNOWN` to a phantom `1.65 m` obstacle
on the strength of it.

This is the exact failure `orio/stereo.py` says it must never have: unknown must
never come back as a measurement. `_load_calibration` now remaps a solid image
once to find the true valid region and NaNs everything outside it. The
uncalibrated `np.roll` path has the same guard for the rows it wraps around.

## Resolution: must match the matching aspect ratio

The tool captures at **1280x960** by default — an exact 4x of the 320x240
matching resolution, and that is not a coincidence.

`DepthEstimator._load_calibration` rescales the stored intrinsics by a **single**
factor (`width_now / image_width`). That is only valid when the calibration and
the matching resolution share an aspect ratio. Calibrating at 16:9 against a 4:3
matching size skews `fy` against `fx` and quietly bends every depth. If you
change `ORIO_STEREO_WIDTH/_HEIGHT`, keep the calibration capture at the same
aspect.

(The default was 1280x720 until 2026-09-05, correct for the old 1920x1080 capture
mode; it moved to 1280x960 with the switch to the binned 1640x1232 mode.)

## What changes once a calibration exists

- **`STEREO_FALLBACK_FOCAL_PX_AT_640` and `STEREO_FALLBACK_VSHIFT_FRAC` stop
  being used.** Real rectification maps replace the `np.roll` row shift, and
  focal and baseline come from `P1`/`P2`. Those constants remain only as the
  uncalibrated fallback.
- **The field of view stops being the datasheet's 73°.** Rectification rescales
  the frame, so `STEREO_HFOV_DEG` is only correct while uncalibrated. Sector
  angles are derived from the rectified focal instead — the two agree only by
  accident, and reading 73° off a 48.7° frame puts every obstacle further out to
  the side than it really is.
- **`numDisparities` follows the rectified optics**, not the frame width, so the
  near limit tracks `STEREO_MIN_RANGE_M` instead of drifting with whatever
  rectification did to the focal length.
- **The calibration is tied to the capture sensor mode.** If
  `ORIO_STEREO_CAPTURE_WIDTH/_HEIGHT` ever changes, the intrinsics no longer
  describe the optics and you must recalibrate — the same trap that applies to
  the fallback focal and vshift constants.
