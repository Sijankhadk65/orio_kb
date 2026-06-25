# Orio — LLM command layer (local on-Jetson) over the STM32 controller

> ✅ **First build done (2026-06-25):** the voice → LLM → speech loop described
> here is running on the Jetson (Ollama + faster-whisper + Piper). Tool calls
> not wired yet. Concrete stack, module layout, and run steps:
> [[orio_jetson_operator_layer_build]].

Orio's high-level operator interface is a **local LLM running on the Jetson,
using tool calling**, fronted by a **voice pipeline** (people talk to the robot
via the mic). The LLM turns spoken natural-language requests into high-level
tool calls. It sits **on top of** the existing two-tier stack and never talks to
hardware directly.

> **Decision (2026-06-23): run the conversational LLM LOCALLY on the Jetson —
> this SUPERSEDES the 2026-06-09 cloud-Claude decision below.** Rationale: the
> goal is a production-ready, deployable, no-ROS device, and the robot only
> caters to a **few, fixed requests**. That closed action set means we don't
> need cloud-scale reasoning, and local inference wins on offline operation, low
> predictable latency, and mic-audio privacy. A quantized small model + bounded
> tools is enough. Hybrid (escalate to cloud for rare hard cases) was considered
> and deferred — start fully local.
>
> ~~Decision (2026-06-09): cloud Claude for now (not a local on-Jetson model),
> for stronger reasoning and reliable structured tool-calling. Trade-off:
> requires connectivity and adds inference latency. Revisit local/hybrid
> later.~~ Superseded — kept for history.

## Three-layer architecture

```
Voice pipeline (Jetson) ── mic → wake-word → ASR (speech→text) → … → TTS → speaker
        │  user request as text
Local LLM + tools        ── cognition / operator interface (on-Jetson inference, non-deterministic)
        │  semantic intents: drive_to(), move_arm_to(), stop(), get_status()
Deterministic mediator   ── on Jetson: validate, bound, plan, reactive avoidance, e-stop
        │  framed command protocol: CMD_DRIVE, CMD_ARM, CMD_STOP, HEARTBEAT, TELEMETRY
STM32 "PLC"              ── real-time control loops + safety (1 kHz, hard real-time)
        │  → FSESCs (wheels, see orio_fsesc_wiring.md) and arm drivers
```

The **deterministic mediator on the Jetson is the only thing that talks to the
STM32.** The local LLM calls tools → mediator validates and translates → STM32.

## Voice pipeline (mic → speaker)

People interact by speaking. The chain runs entirely on the Jetson and competes
with the LLM for the shared 8GB:

`mic → wake-word → ASR → LLM/intent → TTS → speaker`

- **ASR** (speech→text): Whisper via `whisper.cpp` / `faster-whisper` (small/base
  for memory budget).
- **TTS** (text→speech): a lightweight engine such as Piper.
- These are out of the real-time/safety path, like the LLM.

## Hard rules (non-negotiable)

1. **LLM proposes, deterministic stack disposes, STM32 is last-line safety.**
   Everything below the LLM must stay safe even if Claude is absent, slow, or
   returns garbage.
2. **LLM is never in the control loop.** Reactive behavior (collision stop,
   obstacle avoidance) lives in the mediator or STM32 — never wait on inference.
3. **Tools are semantic and bounded, never raw control.**
   - Good: `drive_to(location)`, `move_arm_to(pose)`, `stop()`, `get_status()`
   - Banned: `set_motor_rpm()`, `set_pwm()`, raw actuator values.
4. **Validate every tool call** in the mediator (joint limits, max velocity,
   reachable target) and reject bad ones. The STM32 independently enforces its
   own bounds + heartbeat watchdog.
5. **Confirmation for dangerous actions** — risky tools return a plan and
   require an explicit confirm step before executing.
6. **Log every tool call → command** for audit.

## Local model specifics

- **Memory budget is the binding constraint.** The Orin Nano 8GB is shared
  CPU+GPU. Ubuntu/JetPack idle ~2GB; ASR ~1–2GB; TTS light → the LLM realistically
  gets **~3–4GB**, i.e. a **4-bit quantized ~3B (comfortable) to ~8B (tight)**
  model. Runtimes: `llama.cpp`, `ollama`, MLC-LLM, or NVIDIA TensorRT-LLM.
- **Bounded tool calls from a small model → use constrained decoding.** Force
  valid tool-call JSON with grammar/schema-guided decoding (e.g. GBNF in
  llama.cpp) so the small model can't emit malformed arguments. Define each Orio
  capability as one tool with a strict input schema.
- **Fixed action set → consider intent classification + slot-filling.** Because
  the robot caters to only a few requests, the LLM's main job is absorbing varied
  human phrasing and mapping it onto a small, closed tool set — not open reasoning.
  A classifier front-end (or a tightly-prompted small model) is enough.
- **No connectivity dependency** (the win of going local): inference is on-device,
  so a network outage doesn't disable the robot. The mediator/STM32 still hold the
  robot safe if the LLM stalls (heartbeat watchdog — see
  [[orio_jetson_stm32_protocol]]).
- **Hybrid escalation (deferred):** if a rare request exceeds the local model,
  optionally escalate to cloud Claude (Messages API tool use; e.g.
  `claude-sonnet-4-6` / `claude-opus-4-8`) when online. Not in the initial build.

## Related
- Wheels / FSESC drive: [[orio_fsesc_wiring]]
