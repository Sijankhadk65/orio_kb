# Orio — authoring the eyes animations (how-to)

Practical walkthrough for **creating** the eye-expression clips. The
architecture, decision rationale, and runtime are in
[[orio_face_eyes_display]]; this note is the authoring recipe. Both fit the
on-Jetson software map in [[orio_jetson_software_overview]].

Format is fixed: **designer-made Lottie clips played via `rlottie`** (CPU
raster, no GPU contention). Author one Lottie JSON per expression.

## Canvas / timing constraints (must match the renderer)
- **Canvas: 1024×600** — the Elecrow RC070N 7" panel. Fullscreen, no chrome.
- **24–30 fps** is plenty.
- Keep clips **vector** (simple shapes), not embedded bitmaps — rlottie
  rasterizes on the CPU, so heavy raster art undoes the "don't touch the GPU"
  reason Lottie was chosen.
- **No live blending between clips** — any smoothing between expressions must be
  an authored transition clip, not computed at runtime.

## Per-clip loop behavior (decide this first)
| Type | Expressions | Authoring note |
|---|---|---|
| **Looping** (sustained) | idle (+ periodic blink), listening, thinking, sleeping | First and last frame identical; motion settled at the loop point so it cycles seamlessly. |
| **One-shot** (reaction) | happy, confused, error | Plays once; face service then returns to the current sustained state. |
| **Transition** (optional) | e.g. idle→happy | Only author if hard cuts look abrupt. Short, ~0.2–0.5 s. |

## Authoring steps
1. **Tool:** After Effects + **Bodymovin**, or **LottieFiles / Lottielab**
   (browser, no AE license) → export **Lottie JSON** per expression.
2. Build eyes as **simple vector shapes** (two rounded rects/ellipses on a dark
   background) — reads well at 1024×600 and stays cheap for CPU raster.
3. **Idle blink:** keyframe eye height to ~0 for 2–3 frames every few seconds;
   keep everything else still so the clip loops cleanly.
4. **thinking / listening:** small parametric motion (drift, slight squint) —
   cheap and expressive.
5. **Name each file by `face_state`** (`idle.json`, `listening.json`, …) so the
   face service maps `face_state → clip` directly.

## Open decision before committing art style
Gaze-following (eyes tracking a detected person during `come_to_user()` /
`find_object()`) is **not possible with pre-baked clips**. If wanted, either
author a few **directional look clips** (left/right/up/down) and switch between
them, or add a small procedural overlay later. This multiplies authoring work,
so decide before finalizing the art. (Same limitation noted in
[[orio_face_eyes_display]].)

## Where this runs
Robot code (the rlottie render loop + SDL2/pygame blit + the `face_state`
systemd service) is written by the **Jetson-side Claude**, not from this KB.
This note is the spec/recipe it should follow.
</content>
</invoke>
