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
- **Position in frame.** Centre, all four corners, all four edges. Distortion is
  largest at the periphery, so corner views are what pin it down.
- **Distance.** ~0.4 m out to ~1.5 m, weighted toward the range that matters for
  obstacles.
- **Roll.** Turn the board in-plane a few times too.

### 5. Press C and read the output critically

```
intrinsics RMS: left 0.xxx px, right 0.xxx px
stereo RMS:     0.xxx px
baseline:       ~60.0 mm (published: 60.0 mm)
```

Two checks, both of which the tool warns on:

- **Stereo RMS well under 1 px** (under ~0.4 is good). High means a bowed board,
  too few angles, or a wrong `--square-mm`.
- **Baseline near 60 mm.** If it is not, `--square-mm` is wrong — that is the
  tell, because the solved baseline scales linearly with it.

If either is off, press **Q** and recapture. A bad calibration is worse than
none: it looks authoritative, and saving it stops the `uncalibrated` warning
that would otherwise tell you not to trust the metres.

### 6. Verify

Saves to `models/stereo/calibration.npz`, picked up automatically on next start.

```bash
uv run python tools/stereo_debug.py
```

The `(uncalibrated, approximate)` suffix should be gone from the overlay.
Sanity-check one reading: put something at a tape-measured 1.0 m and see what
the middle sector says.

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
- **The calibration is tied to the capture sensor mode.** If
  `ORIO_STEREO_CAPTURE_WIDTH/_HEIGHT` ever changes, the intrinsics no longer
  describe the optics and you must recalibrate — the same trap that applies to
  the fallback focal and vshift constants.
