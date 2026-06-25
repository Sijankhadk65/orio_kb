# Orio — dedicated "Hey Orio" wake word via openWakeWord (built)

The first wake gate ([[orio_operator_fsm_wakeword]]) transcribed **every** dormant
phrase with the full Whisper ASR and string-matched it — reliable-ish but
**spotty**, because Whisper is built for sentences not 2-syllable hotwords:
short utterances get mistranscribed or never endpointed, and "Orio" is
out-of-vocabulary so it lands as `Ariel`/`oreo`/`audio`/`Ohio`. Replaced the
transcribe-and-match gate with a **dedicated openWakeWord hotword engine**;
Whisper now does ASR only *after* Orio is awake.

> Status (2026-06-25): **built and committed**, not yet merged. Branch
> `bug/spotty-wake-word` off `develop` in the `orio-dev` monorepo — commits
> `15edc91` (engine), `dbe08ea` (training script), `e88f9c2` (split training into
> its own component). The runtime engine is verified (constructs + runs ONNX
> inference). **The custom "Orio" model is not trained yet**, so the engine still
> defaults to the Whisper matcher; flip to `oww` once `hey_orio.onnx` exists.

## Why openWakeWord

- Purpose-built for always-on hotword spotting — low false-negative on the short
  "Hey Orio", the exact failure mode Whisper-as-detector had.
- **CPU / ONNX, torch-free** — runs on `onnxruntime`, no PyTorch, keeping the
  Jetson GPU for the LLM + object detector
  ([[orio_jetson_software_overview]], [[orio_jetson_operator_layer_build]]).
- Runs **no Whisper while `ASLEEP`** — kills the ambient-transcription CPU cost.
- Custom keyword trainable from **TTS-synthesized** samples (no recorded data).
- vs Porcupine (Picovoice): kept as fallback — commercial, custom keywords need
  an account/key. Prefer the open, offline path first.

## What was built (in `orio-dev`, `orio-jetson/`)

- **`orio/wake_oww.py`** — `OpenWakeWord`: streams 16 kHz mono **80 ms
  (1280-sample)** chunks from `arecord` through the model; wakes when the max
  score ≥ threshold. `await_wake()` returns `""` on wake (no trailing command),
  or `None` on Ctrl-C / capture failure — surfacing a failed `arecord` like
  `asr.py` rather than spinning.
- **`orio/wake.py`** — `WakeWord` matcher stays a pure string brain; new
  `WhisperWaker` wraps it + the ASR behind the same `label` / `await_wake()`
  interface, so the two engines are interchangeable.
- **`orio/conversation.py`** — `_make_waker(stt)` picks the engine via
  `ORIO_WAKE_ENGINE`; the loop is engine-agnostic. Default stays `whisper` so
  behavior is unchanged until opted in.
- **Dep**: `openwakeword>=0.6.0` added to `orio-jetson` (pulls onnxruntime, CPU;
  still torch-free). First run downloads small shared feature models + any
  built-in keyword to its cache.
- Behavior change: the old "Hey Orio, what's your status?" one-breath trailing
  command is gone — openWakeWord only flags the wake *event*, so Orio opens the
  mic for the command next.

## Config knobs (env, `orio/config.py`)

| Env var | Default | Meaning |
|---|---|---|
| `ORIO_WAKE_ENGINE` | `whisper` | `oww` = openWakeWord, `whisper` = the matcher |
| `ORIO_WAKE_OWW_MODEL` | `hey_jarvis` | Path to a trained `.onnx`/`.tflite`, or a built-in name to smoke-test |
| `ORIO_WAKE_OWW_THRESHOLD` | `0.5` | Score in [0,1] to fire on; tune on the real mic |
| `ORIO_WAKE_OWW_FRAMEWORK` | `onnx` | `onnx` (torch-free) or `tflite` |

`ORIO_WAKE=0` still disables gating entirely (always-on), independent of engine.
`ORIO_WAKE_PHRASES` / `ORIO_WAKE_FUZZY` apply only to the Whisper matcher.

## Training is a separate, off-device component — `wakeword-training/`

openWakeWord's trainer needs **PyTorch** + multi-GB datasets, which must never
touch the Jetson. So training is its own top-level monorepo component (sibling of
`orio-jetson/`), with its own venv (`requirements.txt`: torch + training stack)
and README. **Train heavy off-device, run lean on-device.**

- `wakeword-training/train_orio_wakeword.py` scaffolds an annotated openWakeWord
  config and drives the 3 phases: **generate** synthetic positives (via a
  `piper-sample-generator` clone) → **augment** (mix with background audio + room
  impulse responses) → **train + export** `hey_orio.onnx`. A `preflight()`
  refuses to run if torch isn't present.
- Datasets to fetch on the training box: background audio, RIRs, and
  openWakeWord's precomputed negative features + a false-positive validation set
  (Hugging Face). The generated config has placeholder paths for each.
- **Deploy**: copy the exported model to `orio-jetson/models/hey_orio.onnx` — it
  is committed there (the `models/.gitignore` tracks `*.onnx`), so a `git clone`
  carries it onto the Jetson with no retraining. Then run with
  `ORIO_WAKE_ENGINE=oww ORIO_WAKE_OWW_MODEL=models/hey_orio.onnx`.

## Still open

- Train the actual "Orio" model (until then, `oww` only smoke-tests with a
  built-in keyword like `hey_jarvis`).
- Tune `ORIO_WAKE_OWW_THRESHOLD` on the real USB mic — far-field pickup is the
  likely weak point ([[orio_audio_io_wiring]]); revisit mic hardware if needed.
- Merge `bug/spotty-wake-word` → `develop` (and the parallel eyes work).

## Related notes
[[orio_operator_fsm_wakeword]] · [[orio_jetson_operator_layer_build]] ·
[[orio_jetson_software_overview]] · [[orio_audio_io_wiring]] ·
[[orio_llm_command_layer]]
