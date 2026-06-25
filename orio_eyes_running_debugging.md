# Orio — running & debugging the eyes (operations)

Operational companion to the design note [[orio_face_eyes_display]] and the
authoring recipe [[orio_eyes_animation_authoring]]. This covers **how to run the
eyes, where the code lives, the env-var knobs, and how to debug them over SSH.**

## Where the code lives (NOT in this KB repo)
The eyes are part of the **`orio-jetson`** app, not this knowledge base:

```
/home/orio/Development/orio_dev/orio-jetson/
  orio/eyes.py          # EyesController — owns the pygame window + render thread
  orio/config.py        # all ORIO_EYES_* env knobs
  orio/conversation.py  # constructs EyesController for the live app
  tools/eyes_demo.py    # standalone: cycles every FSM state so you can eyeball it
```

The `main.py` in **`orio_kb`** is just the KB stub (`print("Hello from
orio-knowledgebase!")`) — running it does nothing eyes-related. Run the eyes
from the `orio-jetson` repo.

## Architecture recap (why debugging looks the way it does)
The eyes are a **subscriber to the FSM** (`orio.fsm.StateMachine`), not their own
state source. The conversation loop only transitions the FSM; a background render
thread in `EyesController` reads the latest state each frame and hard-cuts to the
matching pre-baked Lottie clip (no live blending — rlottie limitation). So
"is it working?" really means **"does the window switch clips when the FSM state
changes?"** — which is exactly what `tools/eyes_demo.py` exercises.

State → clip map: `ASLEEP→asleep, IDLE→idle, LISTENING→listening,
THINKING→thinking, SPEAKING→speaking, ERROR→error` (clips in
`assets/eyes/<name>.json`).

## Running over SSH — you need a display
SSH has no graphics display, so a GUI window has nowhere to draw; you'll see the
cmd/stdout output but no eyes. Point the app at the Jetson's physical panel:

```bash
export DISPLAY=:0          # the monitor/Elecrow panel plugged into the Jetson
```
- If you get `Authorization required, cannot connect to X server :0`, run
  `xhost +local:` once on the Jetson.
- Find the real display if `:0` is wrong: `ls /tmp/.X11-unix/` (`X0` ⇒ `:0`).
- The fullscreen window grabs the **Jetson's panel only** — your SSH terminal is
  NOT locked. `Ctrl-C` in the launching SSH session stops it; `pkill -f main.py`
  kills a backgrounded one. Use **tmux** to get multiple panes (eyes in one, logs
  in another) over a single SSH connection.
- To actually *see* the eyes from a Windows machine, use **NoMachine/VNC** into
  the Jetson and run windowed (`ORIO_EYES_FULLSCREEN=0`); plain `ssh -X`
  forwarding is laggy for animation and awkward fullscreen.

## Env-var knobs (orio/config.py)
| Var | Default | Meaning |
|---|---|---|
| `ORIO_EYES` | `0` (off) | Master enable. `1` to show the face. **`0` disables it** — common gotcha. |
| `ORIO_EYES_FULLSCREEN` | `1` | `1` = fullscreen kiosk on the panel; `0` = windowed (use over NoMachine while iterating). |
| `ORIO_EYES_SIZE` | `1024x600` | Render size; must match the Elecrow panel. |
| `ORIO_EYES_FPS` | `30` | Target frame rate (24–30 is plenty for CPU raster). |
| `ORIO_EYES_DEBUG` | `0` (off) | **On-screen state + FPS overlay** (see below). |
| `ORIO_EYES_CLIPS_DIR` | `assets/eyes` | Where the per-state Lottie JSON clips live. |

Off/false values for the boolean flags: `0, false, no, off, ""`.

## Debug overlay (added 2026-06-25)
`ORIO_EYES_DEBUG=1` draws the **current FSM state name + live render FPS** in the
top-left of the face (green text, black drop shadow). FPS is pygame's measured
`clock.get_fps()` — the *actual* achieved rate, not the `ORIO_EYES_FPS` target,
so a number well below target flags a render bottleneck. Off by default so the
kiosk panel stays clean.

Implementation: `EyesController.__init__` takes a `debug` flag and
`_draw_overlay()` renders it each frame; the live app passes `config.EYES_DEBUG`
from `conversation.py`. `tools/eyes_demo.py` forces `debug=True`.

## Recommended debug session
```bash
cd /home/orio/Development/orio_dev/orio-jetson
export DISPLAY=:0
# Windowed + overlay, cycles IDLE→LISTENING→THINKING→SPEAKING→ASLEEP→ERROR:
ORIO_EYES_FULLSCREEN=0 uv run python tools/eyes_demo.py   # overlay always on here
# Live app with overlay:
ORIO_EYES=1 ORIO_EYES_DEBUG=1 uv run main.py
```
The demo prints each state as it transitions and the overlay confirms the clip
followed — watch that the label and the animation agree, and that FPS holds near
30.
