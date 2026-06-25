# Orio — operator FSM + "Hey Orio" wake word

Second stage on top of the first conversational build
([[orio_jetson_operator_layer_build]]): the on-Jetson operator loop now has a
real **state machine** and is gated behind a spoken **wake word**. Still
conversation-only — no tool calls yet ([[orio_llm_command_layer]]).

> Status (2026-06-25): built and verified on `orio-dev` branch **`feature/FSM`**
> (commits "Add operator FSM and \"Hey Orio\" wake word" + the deferred eyes
> plan). Logic is unit-tested and boots on the Jetson; the one thing to confirm
> by talking to it is how Whisper renders "Orio" through the real mic.

## Operator state machine — `orio/fsm.py`

A single source of truth for *what Orio is doing right now*. The conversation
loop **drives** transitions; other subsystems (the eyes display, status LEDs,
motion safety) **subscribe** to state changes instead of being wired into the
loop. This is the seam the eyes feature plugs into
([[orio_eyes_animation_authoring]], [[orio_face_eyes_display]]).

| State | Meaning |
|---|---|
| `ASLEEP` | Dormant; mic still transcribes but everything is ignored except the wake word. Resting state of **voice** mode. |
| `IDLE` | Awake and waiting, no wake word needed. Resting state of **text** (keyboard) mode + initial boot + error-recovery landing. |
| `LISTENING` | Mic open, capturing a command phrase. |
| `THINKING` | Phrase captured; LLM generating the reply. |
| `SPEAKING` | Reply being spoken aloud (TTS). |
| `ERROR` | A subsystem failed; recoverable. |

`ASLEEP` vs `IDLE` are **not** redundant: they're the resting states of the two
input modes and differ on "does Orio need waking?" — voice is wake-gated
(`ASLEEP`), keyboard dev input is not (`IDLE`).

- **Explicit transition table** — illegal jumps (e.g. `LISTENING → SPEAKING`
  skipping `THINKING`) raise `InvalidTransition` instead of silently passing.
  `ERROR` is reachable from anywhere and recovers to `IDLE`/`ASLEEP`.
- **Thread-safe** (lock-guarded), and `subscribe(listener)` fires `(old, new)`
  on every transition, returning an unsubscribe callable. Listener callbacks run
  outside the lock and must be cheap/non-blocking; a buggy subscriber is caught
  and logged, never breaks the loop.

Wake-gated flow:
`ASLEEP →(wake)→ LISTENING → THINKING → SPEAKING → LISTENING (follow-up) → … → ASLEEP`.

## Wake word "Hey Orio" — `orio/wake.py` (Whisper-match)

No dedicated hotword model: it **reuses the already-loaded Whisper ASR**. Each
endpointed phrase is transcribed and checked for a wake phrase — **zero extra
model/dependency**, and the literal name "Orio" works out of the box. Trade-off:
the CPU cost of transcribing ambient phrases while dormant (the same work the
loop already did when it was always-on).

- **Token-based matching:** exact whole-word phrase match for any configured
  phrase (incl. a bare "Orio"), then **fuzzy** matching on *multi-word* phrases
  to absorb mishearings ("hey oreo", "hey ario"). Single-word fuzzy is **not**
  done — a lone "orio" can't be told apart from real words (measured: `ohio`,
  `rio` score as high as `oreo`). The `WAKE_FUZZY` ratio is tuned to **0.82**,
  which accepts `hey oreo`/`hey ario`/`hey rio` (≥0.875) and rejects
  `hey audio`/`play radio` (≤0.71).
- **Trailing command** in the same utterance is returned verbatim (punctuation
  intact), so **"Hey Orio, what's your status?"** runs the command immediately
  with no second listen.

## Follow-up window + loop restructure — `orio/conversation.py`

After Orio replies it stays in `LISTENING` for a **follow-up window**
(`FOLLOWUP_WINDOW_S`, default 8 s) so you can chain commands without re-saying
the wake word; if the window lapses in silence it returns to `ASLEEP`. The loop
is now three pieces, all driving the FSM:

- `_run_voice` — wake-gated voice loop with the follow-up window.
- `_run_text` — keyboard loop (no wake word; typing is intentional → rests in `IDLE`).
- `_handle_turn` — shared `THINKING → stream → SPEAKING → speak`.

`asr.listen()` gained an **`onset_timeout`** so the follow-up window can give up
(today it otherwise blocks forever waiting for speech onset). It also now
**surfaces a failed `arecord`** (busy/missing device) as a `RuntimeError`
instead of looping silently — see the mic fix below.

## Config knobs (all env-overridable, `orio/config.py`)

| Env var | Default | Meaning |
|---|---|---|
| `ORIO_WAKE` | `1` | Wake gating on. `0` → always-on listening (old behavior). |
| `ORIO_WAKE_PHRASES` | `hey orio,okay orio,ok orio,hello orio,hi orio,orio` | Accepted wake phrases (comma-sep). |
| `ORIO_WAKE_FUZZY` | `0.82` | Fuzzy ratio for multi-word phrases; >1.0 disables fuzzy. |
| `ORIO_FOLLOWUP_WINDOW_S` | `8.0` | Seconds awake for a follow-up before sleeping. |

If real-world Whisper renders "Orio" as something off (e.g. "Ariel"), just add
it to `ORIO_WAKE_PHRASES`.

## Mic device fix — default is now `pipewire` (supersedes plughw)

The first-build note set `ORIO_MIC_DEVICE=plughw:CARD=Device,DEV=0` (direct
hardware). On the Jetson, **PipeWire holds the USB mic open** (a NoMachine voice
loopback grabs it), so the direct path fails with **"Device or resource busy"** —
`arecord` then captures nothing and the loop spins forever on "🎤 listening…"
with numpy "Mean of empty slice" warnings. **Fix: capture through PipeWire's
ALSA bridge**, which shares the device:

```
ORIO_MIC_DEVICE = pipewire    # new default (was plughw:CARD=Device,DEV=0)
```

`pipewire` routes to the default PipeWire source (the USB PnP Sound Device). For
a headless box with no sound server, override back to
`plughw:CARD=Device,DEV=0`. See [[orio_audio_io_wiring]].

## Eyes — deferred, will subscribe to this FSM

The eyes animation is shelved until this FSM lands; it will be a **subscriber**
to FSM transitions (one look per state — `ASLEEP` gets a sleeping look), not its
own state source. Plan lives in `orio-jetson/docs/eyes_animation_plan.md`.
Authoring + hardware: [[orio_eyes_animation_authoring]], [[orio_face_eyes_display]].

## Related notes
[[orio_jetson_operator_layer_build]] · [[orio_llm_command_layer]] ·
[[orio_jetson_software_overview]] · [[orio_audio_io_wiring]] ·
[[orio_eyes_animation_authoring]] · [[orio_face_eyes_display]]
