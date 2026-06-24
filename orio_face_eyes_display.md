# Orio — face / eyes display on the Elecrow screen

Orio shows **animated eyes** on the Elecrow 7" screen as its face — expressions
for different occasions (idle, listening, thinking, speaking, happy, confused,
error, sleeping). This is the robot's primary "alive" signal and pairs with the
voice interface ([[orio_llm_command_layer]]).

> Decision (2026-06-23): **designer-made Lottie clips played via `rlottie`.**
> Considered procedural eyes (RoboEyes-style) and Rive; chose Lottie because the
> expressions are a small set of pre-rendered clips, `rlottie` is lightweight and
> embedded-friendly, and it **rasterizes on the CPU** — so the always-on face
> does NOT contend with the GPU running the object detector / LLM. Rive was the
> richer option (live state-machine blending) but its native ARM64/Linux
> integration is heavier; revisit only if canned clips feel too stiff.

## Display target
- **Elecrow RC070N 7" IPS, 1024×600** (manual
  `Elecrow_7_Inch_HDMI_Touchscreen_Monitor_User_Manua.pdf`), driven over the
  Jetson **DisplayPort → HDMI** link. Render **fullscreen, no window chrome**.

## Architecture — decouple state from renderer
The rest of the system never talks to the renderer directly. It publishes a
single **`face_state`** and a separate **face service** maps it to a clip:

```
app state  ──►  face_state (idle|listening|thinking|speaking|happy|confused|error|sleeping)
                     │
            face service (own systemd service, fullscreen kiosk)
                     │  state → Lottie clip
            rlottie (CPU raster) ──► SDL2/pygame blit ──► Elecrow
```
This keeps the renderer swappable (Lottie now; could become Rive/procedural
later) without touching the rest of the stack.

## Clip design
- **Looping clips** for sustained states: idle (with periodic blink), listening,
  thinking, sleeping.
- **One-shot clips** for reactions/transitions: happy (greeting), confused
  (didn't understand), error.
- Author short **transition clips** (e.g. idle→happy) if hard cuts between
  expressions look too abrupt — Lottie has **no live blending** between clips.

## Pipeline
- **Author:** After Effects + Bodymovin, or LottieFiles / Lottielab → export
  Lottie JSON per expression.
- **Runtime:** `rlottie` (Samsung, C++, MIT) with Python bindings
  (`rlottie-python`) — load JSON, render frames to a buffer, blit each frame.
- Match canvas to **1024×600**; pick a sane frame rate (24–30 fps is plenty).

## Known limitation — gaze tracking
Lottie clips are pre-baked, so they can't do **continuous parametric gaze**
(eyes smoothly following a detected person/object). If gaze-following is wanted
(e.g. during `come_to_user()` / `find_object()`), either fake it with a few
directional look clips (left/right/up/down) or add a small procedural overlay
later. Decide if/when this is needed.

## Runs as
A fullscreen, boot-start **systemd service** (kiosk style), like the other Jetson
services. CPU-only rendering, small memory footprint — safe to keep always-on
alongside ASR + LLM + detector + TTS.
