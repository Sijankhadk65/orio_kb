# Orio — Jetson operator layer, first build (voice → LLM → speech)

The first working slice of the on-Jetson operator layer from
[[orio_llm_command_layer]] is built and running on the Jetson. It is a **fully
Python, `uv`-managed** conversational loop: **mic → ASR → local LLM → TTS →
speaker**, scoped to the robot by a system prompt. Semantic tool calls
(`drive_to`, `move_arm_to`, `stop`, `get_status`) are **not implemented yet** —
this stage only converses.

> Status (2026-06-25): built and verified on the Jetson Orin Nano. The LLM
> talks but cannot act; if asked to do something physical it acknowledges and
> says it'll be able to once its controls are wired. Tool layer is the next step.

## Where the code lives — `orio-dev` monorepo

The robot software moved into a single git repo so the Jetson and STM32 sides
stay version-locked (one commit/tag = matching brain + firmware):

```
~/Development/orio-dev/            # git root, branch `develop`
  README.md                        # monorepo layout + architecture
  orio-jetson/                     # this Python operator layer (uv)
  (orio-stm32/)                    # firmware — planned, not added yet
```

- Remote: `git@github.com:Sijankhadk65/orio_dev.git` (pushed on `develop`).
- Rationale for the monorepo: the Jetson↔STM32 framed protocol
  ([[orio_jetson_stm32_protocol]]) is a shared contract, so a protocol change is
  one atomic commit across both halves.

## `orio-jetson` module layout

| File | Role |
|---|---|
| `main.py` | Entry point — `uv run main.py` |
| `orio/config.py` | All tunables + the scope-limiting system prompt; every value env-overridable |
| `orio/asr.py` | Mic capture via `arecord` + RMS voice-activity gate + faster-whisper |
| `orio/llm.py` | Ollama chat wrapper: rolling history, streaming, preflight checks |
| `orio/tts.py` | Pluggable TTS — Piper engine, `console` (no-audio) fallback |
| `orio/conversation.py` | The talk loop (voice or keyboard input) |

## Concrete stack chosen (supersedes "options" lists in the design notes)

Where [[orio_jetson_software_overview]] and [[orio_llm_command_layer]] listed
candidate runtimes/models, the **actual picks** for this build are:

- **LLM runtime: Ollama** (`ollama` Python client). Default model
  **`llama3.2:3b`** (4-bit, ~2 GB — fits the Orin Nano 8 GB shared budget).
  Ollama daemon is a separate system install (`curl …/install.sh | sh`), then
  `ollama pull llama3.2:3b`. Temperature 0.3 (narrow job).
- **ASR: `faster-whisper`**, model **`base`**, **`int8`** on CPU. Installed
  clean on aarch64 (CTranslate2 wheel) — **no torch**. Model auto-downloads
  (~140 MB) to `~/.cache/huggingface` on first run.
- **TTS: Piper** (`piper-tts`), voice **`en_US-lessac-medium`** (~63 MB ONNX in
  `orio-jetson/voices/`, git-ignored; fetch with
  `uv run python -m piper.download_voices en_US-lessac-medium --download-dir voices`).
  Piper bundles its own espeak-ng data — no system espeak needed.
- **Audio I/O: ALSA `arecord`/`aplay`** (alsa-utils, preinstalled). Chose
  subprocess capture over `sounddevice` because **PortAudio is not installed**
  and this needs no extra system lib. See [[orio_audio_io_wiring]].
- **Torch-free**, matching the KB's own constraint — keeps the GPU free for the
  LLM + object detector.

Deps tracked in `pyproject.toml` / `uv.lock`: `ollama`, `piper-tts`,
`faster-whisper`.

## USB mic — device addressing (verified)

The connected USB mic is a **C-Media "USB PnP Sound Device"**, enumerating as
**ALSA card 2**. It is addressed by card **name**, not number, so it survives
re-enumeration:

```
ORIO_MIC_DEVICE = pipewire   # default (updated); was plughw:CARD=Device,DEV=0
```

> **Updated (2026-06-25):** the default is now `pipewire`, not the direct
> `plughw:` path. PipeWire holds the USB mic open on this Jetson, so the direct
> path fails with "Device or resource busy" and capture spins forever on
> "🎤 listening…". Capture through the PipeWire bridge instead (override back to
> `plughw:CARD=Device,DEV=0` only on a headless box with no sound server).
> Full story: [[orio_operator_fsm_wakeword]].

Capture format is **16 kHz mono S16_LE** (what Whisper wants). Measured ambient
RMS in a quiet room was ~150; the speech gate sits at
`max(noise_floor × 3, 300)` ≈ 450, so normal speech triggers but room hiss does
not. `aplay` plays TTS back through the **default** ALSA output (set
`ORIO_AUDIO_PLAYER`/device if the speaker is elsewhere).

## Voice-activity endpointing (in `asr.py`)

Wake word **now implemented** ("Hey Orio") — see [[orio_operator_fsm_wakeword]];
set `ORIO_WAKE=0` for the old always-on behavior described here. Per spoken
phrase: calibrate the noise
floor (~0.5 s), wait for speech to cross the RMS threshold (keeping a ~300 ms
pre-roll so the first word isn't clipped), then record until **800 ms of
trailing silence** (`ORIO_VAD_SILENCE_MS`) or a 15 s cap. The captured PCM goes
straight to faster-whisper as a float32 array.

## Scope control

`config.SYSTEM_PROMPT` keeps the small local model on-task: it speaks **as
Orio**, only discusses what the robot can do (drive, look, move arms/head,
report status), declines off-topic requests, keeps replies to 1–2 spoken
sentences (no markdown), and — since no tools are wired — does **not** pretend to
physically act.

## Run / configure

```bash
cd ~/Development/orio-dev/orio-jetson
uv run main.py                       # voice mode (default): speak at "🎤 listening…"
ORIO_INPUT=text uv run main.py       # keyboard instead of mic
ORIO_TTS=console uv run main.py      # no audio out (text only)
```

Key env knobs (all in `config.py`): `ORIO_LLM_MODEL`, `ORIO_INPUT`,
`ORIO_MIC_DEVICE`, `ORIO_ASR_MODEL`, `ORIO_VAD_MIN_RMS`, `ORIO_VAD_SILENCE_MS`,
`ORIO_TTS`, `ORIO_PIPER_VOICE`, `ORIO_AUDIO_PLAYER`. Stop the loop by saying
"power down" / "goodbye orio" or Ctrl-C.

## Gotchas found

- **Moving the project copied the `.venv`** (absolute paths inside). `uv run`
  auto-re-synced it at the new path — no manual fix needed.
- A bare `input()` keyboard loop hit **immediate EOF** in one run (stdin not a
  TTY); voice is the default input now, so it's moot, but text mode catches
  EOFError cleanly.
- `onnxruntime` prints harmless `GetGpuDevices … /sys/class/drm/cardN` warnings
  on the Jetson — ignore them.

## Next

Add the tool layer on top of this loop: define each Orio capability as one tool
with a strict input schema, use **constrained/grammar decoding** for valid
tool-call JSON, validate in the deterministic mediator, then emit the framed
command to the STM32. Details: [[orio_llm_command_layer]].

## Related notes
[[orio_llm_command_layer]] · [[orio_jetson_software_overview]] ·
[[orio_jetson_stm32_protocol]] · [[orio_audio_io_wiring]]
