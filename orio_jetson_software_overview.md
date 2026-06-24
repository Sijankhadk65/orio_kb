# Orio — Jetson software architecture & development overview

Big-picture map of Orio's **on-Jetson software** and how to develop it. The
Jetson Orin Nano is the high-level brain; real-time actuation lives on the STM32.
This note ties together the detailed component notes — follow the `[[links]]`
for specifics.

> Session of 2026-06-23 consolidated several decisions: **no ROS**, **local LLM
> on the Jetson**, **lightweight object detector (not a VLM)**, and **Lottie eyes
> on the Elecrow screen**. Details + rationale in the linked notes.

## Hardware at a glance
- **Compute:** Jetson Orin Nano **8GB** — shared CPU+GPU memory is the binding
  budget for everything below.
- **Screen:** Elecrow RC070N 7" HDMI touchscreen, **1024×600**, driven over the
  Jetson **DisplayPort → HDMI** link. Used as the robot's animated face.
- **Audio:** cheap USB mic (in); speaker out — see [[orio_audio_io_wiring]].
- **Camera:** stereo camera over MIPI CSI-2 (carrier has 2 connectors).
- **Drive:** 2 motors via FSESC; **Servos:** 3 (2 arms + 1 neck/PTZ).
- **MCU:** STM32 (NUCLEO-F103RB) — separate real-time firmware.

## Layered architecture (LLM is never in the control loop)
```
Face (Elecrow)            Lottie eyes ← face_state            [[orio_face_eyes_display]]
Voice pipeline (Jetson)   mic → wake-word → ASR → (LLM) → TTS → speaker
Local LLM + tools         semantic intents only              [[orio_llm_command_layer]]
Deterministic mediator    validate / bound / plan / e-stop   (only thing that talks to STM32)
STM32 "PLC"               1 kHz real-time control + safety   [[orio_jetson_stm32_protocol]]
```

## Key decisions (this session)

### 1. No ROS — production-deployable stack
Orio runs a **standalone application** managed as **systemd service(s)**
(optionally containerized). No ROS / ROS 2 / micro-ROS, no DDS. The Jetson↔STM32
link is a **hand-rolled framed binary protocol** over UART. See
[[orio_jetson_stm32_protocol]].

### 2. Conversational LLM runs LOCALLY on the Jetson
Supersedes the earlier cloud-Claude plan. The robot caters to a **few fixed
requests**, so a **4-bit quantized small model (~3B, up to ~8B)** via
`llama.cpp`/`ollama`/MLC-LLM/TensorRT-LLM is enough. Use **constrained/grammar
decoding** so the small model only emits valid tool-call JSON. Wins: offline,
low latency, mic-audio privacy. Full detail: [[orio_llm_command_layer]].

### 3. Voice pipeline (all on-device, out of the real-time path)
`mic → wake-word → ASR → LLM/intent → TTS → speaker`.
- **ASR:** Whisper (`whisper.cpp`/`faster-whisper`, small/base).
- **TTS:** lightweight, e.g. Piper.
- **Audio gotcha:** Elecrow speakers need HDMI-embedded audio but the Jetson
  outputs DisplayPort — prefer a **USB audio dongle + speaker**.
  See [[orio_audio_io_wiring]].

### 4. Vision = lightweight detector, NOT a VLM
Robot only needs **generic labels** ("person", "cat", "dog", "apple"). Use
`jetson-inference` `detectNet` (SSD-MobileNet/COCO) or a **YOLO nano** exported
to TensorRT — tens of MB, COCO's 80 classes already cover the vocabulary, no
training. Avoids the multi-GB cost of a vision-language model.

### 5. Face = Lottie eyes on the Elecrow
Designer-made **Lottie clips played via `rlottie`** (CPU raster → no GPU
contention), as a decoupled fullscreen kiosk service driven by `face_state`.
Detail + limitations (no live blending, no gaze tracking): [[orio_face_eyes_display]].

## Safety hard rules (non-negotiable)
- LLM proposes; the deterministic stack disposes; STM32 is last-line safety.
- Tools are **semantic and bounded** — `come_to_user()`, `go_to(location)`,
  `stop()`. **Banned:** `set_motor_rpm()`, `set_pwm()`, raw actuator values.
- **Validate every tool call**; STM32 independently enforces bounds.
- **Heartbeat watchdog:** Jetson pings ~50–100 ms; STM32 stops the robot if none
  within ~200 ms. Everything fails safe if the LLM is absent/slow/garbage.

## Tentative request → tool set (will grow)
| Spoken request | Tool |
|---|---|
| "hello / hi / bye" | `greet(kind)` |
| "come here" | `come_to_user()` |
| "go there" | `go_to(location)` |
| "can you see / find this" | `find_object(label)` |
| "can you identify this" | `identify(target)` |
| (always) | `stop()` |

## Memory budget (the recurring constraint)
8GB shared CPU+GPU. Rough split: OS/JetPack ~2GB; ASR ~1–2GB; small LLM ~2–4GB
(4-bit); detector ~tens of MB; TTS light; Lottie face CPU-only/small. Fits with
the detector kept lean — load-test the full resident stack to confirm.

## Development workflow
- **Edit from the laptop, run on the Jetson** (it has the GPU/CUDA, camera,
  serial). Connect via **VS Code Remote-SSH** over the Jetson's Wi-Fi IP.
- **Two Claudes:** the laptop Claude owns this **knowledge base** (query the
  datasheets/notes); a second **Claude Code running on the Jetson** writes/runs
  the robot code, guided by a project `CLAUDE.md` that mirrors these decisions.
- When the Jetson Claude needs a hardware spec it lacks, query this KB and relay
  it back — don't guess pinouts/specs.
- Package each subsystem (mediator, voice, vision, face) as a **systemd service**
  so it starts on boot and restarts on crash.

## Related notes
[[orio_llm_command_layer]] · [[orio_jetson_stm32_protocol]] ·
[[orio_audio_io_wiring]] · [[orio_face_eyes_display]] · [[orio_fsesc_wiring]] ·
[[orio_power_architecture]]
