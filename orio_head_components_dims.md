# Orio Head Components — Mechanical Dimensions

Mechanical dimensions for the components mounted on Orio's head-frame (the
front face mount): the 7" Elecrow touchscreen, the IMX219-83 stereo camera, and
the USB mic. These feed the CAD model `orio_headframe.fs` in the
`orio_design` project. Values flagged "measured" were read off the datasheet
engineering drawing; values flagged "assumed" have no published number.

## Elecrow 7" HDMI Touchscreen Monitor

Source: engineering drawing on p.2 of
`Elecrow_7_Inch_HDMI_Touchscreen_Monitor_User_Manua.pdf` (read visually
2026-06-15 — the dimensions live in the figure, not the extractable text).

- **PCB outline:** 164.90 mm (W) × 122.96 mm (H) — measured.
- **Viewing / active area:** 156.90 mm × 114.96 mm — measured. Centered on the
  PCB, so there is a **4.0 mm border on every edge**.
- **Mounting holes:** 4×, one near each corner, on a **156.9 × 114.96 mm
  rectangle** (i.e. each hole center is **4.0 mm in from the two nearest PCB
  edges**). The viewing-area rectangle and the hole-pattern rectangle are the
  same 156.9 × 114.96 size — measured.
  - Horizontal hole spacing = 164.9 − 2×4.0 = **156.9 mm**.
  - Vertical hole spacing = 122.96 − 2×4.0 = **114.96 mm**.
- **Screw size:** packing list says "4 × M2.5 screws"; **no hole diameter is
  called out** on the drawing. The CAD uses Ø2.1 mm pilot bores for M2.5
  self-tapping screws — assumed.
- **PCB thickness:** not shown; **1.6 mm assumed**.
- **Display:** 7" IPS, 1024 × 600. Note the 156.9 × 114.96 viewing rectangle is
  the glass/window outline, not the lit 1024×600 pixel area (~154 × 86 mm).
- **Connectors (not yet dimensioned):** right edge has Mini-HDMI, two USB-C
  (one touch, one power), and a slide power switch + speaker headers; left edge
  has the button column (POWER / MENU / UP / DOWN / EXIT). Positions along the
  edges and connector protrusion depth still need to be read off the drawing
  before edge cutouts can be modeled.

## IMX219-83 Stereo Camera (Waveshare)

Source: Waveshare wiki (https://www.waveshare.com/wiki/IMX219-83_Stereo_Camera)
— the local PDF has no mechanical drawing.

- **PCB outline:** 85 mm (W) × 24 mm (H) — published.
- **Lens baseline (center-to-center):** 60 mm — published. Lenses are centered
  on the board, so lens centers sit at **X = ±30 mm** from the board center.
- **Sensor:** dual Sony IMX219, 8 MP each (3280×2464). Focal length 2.6 mm;
  FOV 83°/73°/50° (diag/horiz/vert). Onboard ICM20948 9-axis IMU (I2C).
- **Not published:** lens-barrel diameter, mounting-hole pattern, board
  thickness. The head-frame exposes the cameras through a slot, so these aren't
  required for the current mount.

## USB Mic

- No datasheet. Treated as a **small slot**, default 12 × 4 mm — assumed/design
  choice. Update if a specific mic module is selected.

## Head-frame CAD (derived layout)

Built in `orio_design/orio_headframe.fs` (feature "ORIO Head-frame"):

- Front face plate 188.9 (W) × 202.96 (H) × 5 mm, open-back tray, 3 mm walls,
  35 mm deep.
- Vertical stack (Z=0 at face bottom): mic slot center Z=16, screen center
  Z=93.48, camera slot center Z=178.96.
- Screen window = viewing area minus a 3 mm bezel lip per side
  (150.9 × 108.96 mm); screen retained by lip + 4 corner screws into the plate.
- Camera = 76 × 14 mm capsule slot + 85 × 24 locating pocket.
