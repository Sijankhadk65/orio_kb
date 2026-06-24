# Orio — audio I/O (mic in, speaker out) wiring & gotchas

How sound gets into and out of Orio for the voice interface (see
[[orio_llm_command_layer]] for the mic→ASR→LLM→TTS→speaker pipeline).

## Hardware on hand
- **Mic**: a cheap USB microphone (off Amazon). Enumerates as a standard
  USB-audio capture device (ALSA/PulseAudio) on the Jetson. Fine for a first
  build; far-field / noisy-room pickup is the likely weak point later
  (a robot is heard from across a room) — revisit with a better/array mic if
  wake-word + ASR accuracy suffers.
- **Speaker**: the **Elecrow RC070N 7" HDMI touchscreen** ships with **2
  speakers** (manual `Elecrow_7_Inch_HDMI_Touchscreen_Monitor_User_Manua.pdf`
  p.1–5; back-panel connectors ⑤/⑥). Those speakers are driven by the audio
  **embedded in the monitor's HDMI input**.

## ⚠️ Gotcha: Jetson outputs DisplayPort, the Elecrow wants HDMI audio
- Jetson Orin Nano dev kit display out = **DisplayPort (DP 1.2)**, not HDMI
  (datasheet `jetson-orin-...pdf`). The Elecrow input is **Mini HDMI**, and its
  speakers only get sound from HDMI-embedded audio.
- To use the screen speakers you'd need a **DP→HDMI adapter that passes audio**
  (many cheap adapters are video-only) **and** ALSA routing audio over the
  display link.

## Recommendation: decouple audio from the display
For a deployable robot, do **not** depend on HDMI-embedded audio. Use a
**cheap USB audio dongle + small speaker** (or a USB speaker). It enumerates as
a clean ALSA device, is independent of the DP/HDMI path, and survives a screen
swap. Reserve the Elecrow speakers as a fallback only if the DP→HDMI-audio path
is proven to work.

## Open items
- Confirm the chosen USB mic's ALSA device name + sample rate once plugged in.
- Decide final speaker path (USB audio vs DP→HDMI to Elecrow) and record it here.
