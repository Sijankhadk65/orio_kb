# Orio CSI camera troubleshooting (IMX219-83 stereo on Jetson Orin Nano)

Debugging notes for the dual IMX219 stereo camera on the Jetson Orin Nano dev
kit. Originally written while chasing a CAM0 port that would not enumerate
(2026-08-18). **That fault is resolved — both ports work as of 2026-09-05.**
The diagnostic material below is kept as reference for the next time a port
misbehaves.

## Current state: both ports healthy (verified 2026-09-05)

Both IMX219 sensors probe, bind, and deliver frames:

```
$ dmesg | grep imx219
imx219 9-0010: tegracam sensor driver:imx219_v2.0.6
tegra-camrtc-capture-vi tegra-capture-vi: subdev imx219 9-0010 bound
imx219 10-0010: tegracam sensor driver:imx219_v2.0.6
tegra-camrtc-capture-vi tegra-capture-vi: subdev imx219 10-0010 bound

$ i2cdetect -y -r 9  | grep ^10:     ->  10: UU -- -- ...
$ i2cdetect -y -r 10 | grep ^10:     ->  10: UU -- -- ...
```

No `-121` on either bus, and `UU` at 0x10 on *both* — the healthy fingerprint
described below. Two capture nodes are present: `/dev/video0` and `/dev/video1`.

## Known-good baseline

Confirmed working configuration on the Orin Nano dev kit (JetPack R39.2.0,
kernel 6.8.12-tegra):

- `/boot/extlinux/extlinux.conf` default label `JetsonIO`, menu label
  `Custom Header Config: <CSI Camera IMX219 Dual>`.
- Overlay line: `OVERLAYS /boot/tegra234-p3767-camera-p3768-imx219-dual.dtbo`
- Base FDT: `/boot/dtb/kernel_tegra234-p3768-0000+p3767-0005-nv-super.dtb`

That overlay is applied with `sudo /opt/nvidia/jetson-io/jetson-io.py`
(Configure Jetson 24pin CSI Connector -> Camera IMX219 Dual -> save and reboot).

### Bus / port mapping

The two CSI ports hang off the `cam_i2cmux` in the device tree, one mux channel
each. Linux numbers them:

| Port | i2c bus | Device tree node | Sensor address | Capture node |
|------|---------|------------------|----------------|--------------|
| CAM0 | `/dev/i2c-9`  | `cam_i2cmux/i2c@0/rbpcv2_imx219_a@10` | 0x10 | `/dev/video1` |
| CAM1 | `/dev/i2c-10` | `cam_i2cmux/i2c@1/rbpcv2_imx219_c@10` | 0x10 | `/dev/video0` |

**The `/dev/video*` numbering is inverted relative to the port numbering** —
`video0` is CAM1 (bus 10), `video1` is CAM0 (bus 9). Don't assume; confirm:

```bash
cat /sys/class/video4linux/video0/name   # -> vi-output, imx219 10-0010
```

This matters downstream: `ORIO_CAMERA_INDEX` (default `0`, set in
`orio-jetson/orio/config.py`) is passed straight to `cv2.VideoCapture`, so the
out-of-the-box vision path looks through **CAM1**, not CAM0.

### Grabbing frames: you must go through Argus, not plain V4L2

Both nodes expose exactly one V4L2 format: `RG10`, 10-bit packed Bayer
RGRG/GBGB. **Debayering is done by the Jetson ISP, reached via Argus — the
V4L2 node does not do it.** A plain `cv2.VideoCapture(index)` therefore does
*not* work, even though it looks like it does.

#### Failure mode: `cap.read()` succeeds and returns a solid green frame

This is the trap. The call reports success and the array has the right shape,
so shape alone is **not** evidence of a working capture:

```python
cap = cv2.VideoCapture(0)
cap.isOpened()   # True
ok, f = cap.read()
# ok == True, f.shape == (2464, 3280, 3)   <- looks fine, is not
len(np.unique(f.reshape(-1, 3), axis=0))   # 1  <- ONE colour in 8 MP
f[0, 0]                                    # [0 154 0]  every pixel, every frame
```

OpenCV can't convert RG10, so it hands back a constant buffer and still
returns `True`. Downstream this looks like "the camera works but YOLO never
detects anything", and `ORIO_VISION_DEBUG=1` shows a plain green window (the
green FPS overlay is drawn on top of it, nearly invisible).

**Always check pixel content, not just shape** — `len(np.unique(...))` or
`frame.std()` over a single frame settles it in one line.

#### What does work

`nvarguscamerasrc` + `nvargus-daemon` (active by default) via a GStreamer
pipeline. Verified on 2026-09-05, both sensors returning real images:

```python
pipeline = (f"nvarguscamerasrc sensor-id={sid} ! "
            "video/x-raw(memory:NVMM),width=1920,height=1080,framerate=30/1 ! "
            "nvvidconv ! video/x-raw,width=1280,height=720,format=BGRx ! "
            "videoconvert ! video/x-raw,format=BGR ! appsink drop=true max-buffers=2")
cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
```

```
sensor 0: 1280x720  B=59.2 G=37.6 R=65.8  unique_colors=2168
sensor 1: 1280x720  B=58.5 G=36.4 R=64.6  unique_colors=1942
```

Note `sensor-id` here is the **Argus** sensor id, which is not necessarily the
`/dev/video*` number — see the inversion warning above. Give AWB/exposure a
few frames to settle before judging colour; the first frames come out dark and
magenta-cast in dim light.

#### The OpenCV split, and how orio-jetson resolves it

`opencv-python` wheels from PyPI are built **without** GStreamer, so the
pipeline above cannot open on them. Only JetPack's system OpenCV has it, and
that build is tied to the system interpreter:

| | Python | OpenCV | GStreamer |
|---|---|---|---|
| pip wheel | any | 5.0.0 | **No** |
| system (JetPack) | 3.12.3 | 4.8.0 | **Yes** (1.24.2) |

`orio-jetson` was moved onto the system build on 2026-09-05. Four pieces hold
it together, and each will look like pointless cruft to a future cleanup:

1. **`requires-python = ">=3.12,<3.13"`** — the system cv2 is built for 3.12
   only. The upper bound is load-bearing too: left open, uv also solves for
   3.14, where `fastembed` demands `numpy>=2.3` and the resolution fails.
2. **`numpy<2`** — system cv2 4.8.0 is compiled against numpy 1.26.4. Under
   numpy 2.x the import dies with `numpy.core.multiarray failed to import`.
3. **`[tool.uv] override-dependencies`** keeps two packages out entirely:
   `opencv-python` (pulled in transitively by `ultralytics`, would shadow the
   system build) and `tflite-runtime` (required by `openwakeword`'s metadata,
   has no cp312 wheels, and is never imported — the wake word runs on onnx).
4. **A symlink** from the venv's `site-packages/cv2` to
   `/usr/lib/python3.12/dist-packages/cv2`, created by
   `uv run python tools/link_system_cv2.py`. **`uv sync` does not restore it**
   — re-run that script after recreating the venv.

Verified end to end on 2026-09-05: both sensors deliver real frames, and the
`ORIO_VISION_DEBUG=1` window shows the scene with YOLO boxes instead of green.

#### Unrelated but adjacent: torch does not support this GPU

`torch 2.13.0+cu130` prints "No published PyTorch CUDA builds for release
2.13.0+cu130 support this GPU" on startup. The Orin is compute capability
**8.7**, and that build ships kernels for sm_80/90/100/110/120 only. GPU ops
still run (JIT from sm_80 PTX) and `torch.cuda.is_available()` is `True`, so
this is a performance/support caveat, **not** the cause of any camera problem.
Pre-existing and unrelated to the capture path.

## Diagnostic commands

```bash
sudo dmesg | grep imx219          # probe result per port
sudo i2cdetect -y -r 9            # CAM0 sensor presence
sudo i2cdetect -y -r 10           # CAM1 sensor presence
ls /dev/video*                    # one node per successfully bound sensor
cat /boot/extlinux/extlinux.conf  # confirm the dual-IMX219 overlay is active
```

The user `orio` is in the `i2c` group, so `i2cdetect` works without `sudo`.

### Reading `i2cdetect` on a camera bus

- `UU` at 0x10 — sensor present **and** claimed by the imx219 driver. This is
  the healthy state; `UU` (not `10`) is expected, because a bound driver makes
  i2cdetect skip probing that address.
- `--` at 0x10 — nothing on the bus answers at all.

Do not read an empty scan in isolation. Always scan the *other* port in the
same breath: a `UU` on one bus and `--` on the other is the fingerprint of a
single-port hardware fault, and it separates that from a whole-subsystem
(overlay / mux / driver) problem, where both buses would come back empty.

## Failure signature: one port dead, `-121` (historical)

```
imx219 9-0010: tegracam sensor driver:imx219_v2.0.6
imx219 9-0010: imx219_board_setup: error during i2c read probe (-121)
imx219 9-0010: board setup failed
imx219: probe of 9-0010 failed with error -121
imx219 10-0010: tegracam sensor driver:imx219_v2.0.6
tegra-camrtc-capture-vi tegra-capture-vi: subdev imx219 10-0010 bound
```

**`-121` is `EREMOTEIO`: the I2C transfer completed on the bus but nothing
ACKed the address.** It is not a bus error, not a mux error, and not a driver
error. It means the sensor is electrically absent — unpowered, not making
contact, or dead.

Software is ruled out whenever the *same* driver binds successfully on the
other port of the same overlay, as above. Do not go re-running jetson-io,
reflashing, or hunting for driver patches in this case.

The `Fixed dependency cycle(s)` lines about `nvcsi@15a00000/channel@N` at boot
are **normal and harmless** — they appear for both channels including working
ones. Ignore them; they are not the fault.

## Isolation procedure

Swapping cables alone is *not* decisive on a stereo board: the two sensors sit
on one PCB with two FPC connectors, so swapping the cables at the camera end
also swaps which sensor lands on CAM0. Cross-swap explicitly, one camera at a
time, powered off between changes:

1. Plug **only** the cable + sensor that is known to work into **CAM0**. Boot,
   `sudo dmesg | grep imx219`.
   - Still `-121` on bus 9 -> the **CAM0 port / carrier board** is at fault.
   - Binds -> the other sensor on the stereo board is dead.
2. Sanity check: put the suspect sensor alone on **CAM1**. If it binds there,
   both sensors are good, which confirms the CAM0 port.

## Physical checks before declaring the port dead

- **Orientation.** Per `imx219_83_stereo_camera.pdf` p.1-4: insert with the
  metal contacts facing the heatsink. Simplest rule: match the failing cable's
  orientation exactly to the working one. A reversed FPC gives precisely this
  symptom (no I2C, no damage).
- **Seating.** Open the latch, push the cable to the stop, then close. A cable
  seated ~1 mm short still latches and still reads as `--` on the bus.
- **Connector inspection.** Light into the ZIF for a lifted, bent, or bridged
  contact, and check the latch bar isn't cracked or was closed during insert.
- **Pin count.** The Orin Nano dev kit has **22-pin** CSI connectors; the
  Waveshare IMX219-83 ships **15-pin** cables. A 15->22 adapter cable is
  required. Confirm both ports use the same adapter type and that the adapter's
  polarity is right at *both* ends.

## No software workaround exists

If the cross-swap confirms a dead CAM0, that is an RMA. The stereo pair cannot
be remapped onto a single port — each sensor needs its own CSI lane group and
its own i2c mux channel. Running one camera meanwhile is fine; it just comes up
as `/dev/video0` with no depth.

## After any recabling: re-measure which sensor is the LEFT eye

Swapping which ribbon goes into which CSI port silently changes the eye/sensor
mapping, and stereo depth depends on it. Get it backwards and every disparity
comes out negative; `DepthEstimator.depth()` drops negative disparities as
unknown, so **the depth map goes blank rather than raising an error** — the
failure looks like "stereo just doesn't see anything", not like a config bug.

Measure it, don't reason about it:

```bash
cd ~/Development/orio_dev/orio-jetson
uv run python tools/check_stereo_eyes.py
```

It ORB-matches frames from sensor 0 against sensor 1 and reports
`dx = x(sensor0) - x(sensor1)`. A feature sits further **right** in the **left**
camera's image (disparity = x_left - x_right > 0), so:

- `dx > 0` -> **sensor 0 is the LEFT eye**
- `dx < 0` -> **sensor 1 is the LEFT eye**

Then set `ORIO_STEREO_LEFT_SENSOR_ID` / `ORIO_STEREO_RIGHT_SENSOR_ID` to match.

### History of this board

- **Until 2026-09-05** the ribbons were crossed: sensor **1** was the left eye,
  so config carried `LEFT=1, RIGHT=0` to compensate.
- **2026-09-05** the cables were swapped at the Jetson end. Measured
  `dx = +86 px` at 640x360 over 5 frame pairs (424 ORB inliers), so **sensor 0
  is now the left eye** and config was flipped to the natural `LEFT=0, RIGHT=1`.

The vertical offset is an independent, physical property of the module pair and
survives recabling: the physically-left camera's features sit ~31 px **higher**
at 360 px tall (`y_left - y_right ~= -31`, measured -31.6 after the swap vs.
-31 before). `STEREO_FALLBACK_VSHIFT_FRAC` (31/360 = 0.0861) therefore needs no
change. Its *per-sensor* sign does flip, though — `y(sensor0) - y(sensor1)` went
from +31 to -31.6 — which is a useful independent confirmation that the two
sensor IDs really did trade physical modules.

### If the check reports "too few matches"

Not a code fault: the cameras are looking at something untextured or too dark
(a blank wall, or a close-up of fabric at mean brightness ~39/255 gives ORB
nothing to match). Point the robot at a lit, textured scene and re-run. The tool
refuses to report a direction rather than guessing from a handful of matches.

The IMU on the same board connects separately — see
[[orio_stereo_camera_imu]].
