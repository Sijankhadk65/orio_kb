# IMX219-83 onboard IMU (ICM20948) — wiring to the Jetson

The Waveshare IMX219-83 stereo camera board carries a **third connector between
the two camera modules**: a 4-pin I2C header for the onboard **ICM20948 9-axis
IMU** (accelerometer + gyroscope + magnetometer). It is entirely separate from
the two CSI ribbons — the cameras and the stereo depth pipeline work without it.
Connect it only if you want the IMU data.

## Where it goes on the Jetson

The **40-pin expansion header**, not a CSI port. Per
`imx219_83_stereo_camera.pdf`: *"Users can connect it to the I2C pin of the
Jetson Nano with the provided 4-pin cable... respectively connect the SDA and
SCL pins of the camera to pins 3 and 5."*

| Camera 4-pin | Jetson 40-pin | Signal |
|---|---|---|
| SDA | **pin 3** | I2C1_SDA |
| SCL | **pin 5** | I2C1_SCL |
| GND | pin 6 (or 9) | optional — ground is already common via the CSI cables |
| VCC | *leave unconnected* | the board is already powered from the CSI ribbons |

The datasheet is explicit that "to read the sensor data normally, you only need
to connect the SDA and SCL pins", so two wires is the intended hookup. **Do not
put VCC on pin 2 or 4** — those are 5 V. The ICM20948's logic level is 3.3 V
(datasheet FAQ), matching the header directly, so no level shifter is needed.

## Which bus, and verifying the connection

40-pin pins 3/5 land on **`/dev/i2c-7`** on the Orin Nano dev kit. Confirmed
from the device tree rather than assumed:

```bash
$ cat /proc/device-tree/aliases/i2c7   # -> /bus@0/i2c@c250000
$ cat /sys/bus/i2c/devices/i2c-7/name  # -> c250000.i2c
```

(For contrast, 40-pin pins 27/28 are `/dev/i2c-1` = `c240000.i2c`.)

After wiring, scan the bus:

```bash
i2cdetect -y -r 7
```

**`68`** should appear — the ICM20948's default address (`69` if the AD0 pad is
strapped high). The magnetometer (AK09916, 0x0C) only shows up once I2C
passthrough is enabled in the ICM20948. Nothing at 0x68 means the cable is
reversed or seated short — the same failure signature as the CSI ribbons, see
[[orio_csi_camera_troubleshooting]].

Vendor demo code: `https://files.waveshare.com/upload/e/eb/D219-9dof.tar.gz`
(`cd D219-9dof/07-icm20948-demo && make && ./ICM20948-Demo`).

## No collision with the cameras

The two IMX219 sensors sit on buses **9 and 10** behind the `cam_i2cmux`, both
at address 0x10. The IMU on bus 7 is on a completely separate controller, so
adding it cannot disturb camera enumeration.

## Caveat: not time-synced to the frames

Waveshare states outright in the datasheet FAQ that the IMX219-83 has **no
hardware synchronization**, and that IMU data and camera data are **not
synchronized on the timestamp**. That is fine for tilt/orientation, fall
detection, and heading. It is *not* good enough for tight visual-inertial
odometry — any VIO use would need software timestamping with unbounded skew,
on top of the ~11 ms skew already present between the two eyes.
