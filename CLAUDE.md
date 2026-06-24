# Orio Knowledge Base

This folder is a local RAG knowledge base for **Orio** — the codename for a
wheel-based mobile robot. It answers questions about the robot's hardware
components and their integration, drawn from the per-component datasheets and
documentation ingested here.

## Hardware overview

Orio is a wheeled robot built around:

- **NVIDIA Jetson Orin Nano** — main compute (perception, planning, high-level control)
- **STM32 microcontroller(s)** — real-time / low-level control, talking to the Jetson
- **2 drive motors** — differential wheel drive
- **Stereo camera** — depth perception / vision
- **Arms & neck (3 servos)** — 2 servos for the arms, 1 for the neck (pan/tilt head)
- **Microphones** — audio input
- **Speaker** — audio output
- **A slew of additional sensors** — (IMU, encoders, etc. — documented per component)

Component documentation is uploaded and ingested over time, one source PDF per
component (or grouped), so the knowledge base grows as the build progresses.

## What's here

- `pdf/` — Source documentation PDF(s). Any `.pdf` dropped here is auto-detected and ingested.
- `chroma_db/` — ChromaDB vector store with the embedded chunks (built by `ingest.py`).
- `*.md` — Curated knowledge notes (everything except `CLAUDE.md`/`README.md` is indexed).
- `ingest.py` — Full (re)ingest of the PDF(s) + notes: `uv run ingest.py`
- `ingest_pdf.py` — Incrementally add a single component PDF without re-embedding the rest: `uv run ingest_pdf.py pdf/<file>.pdf`
- `ingest_notes.py` — Upsert just the markdown notes without re-embedding the PDF: `uv run ingest_notes.py`
- `query.py` — CLI query tool: `uv run query.py "question"`
- `app.py` — Terminal UI: `uv run app.py`
- `embedder.py` — Shared, torch-free embedder used by all the scripts above.

## First-time setup

1. Drop the documentation PDF(s) into `pdf/`.
2. Run `uv run ingest.py` to build the vector store.
3. Query with `uv run query.py "your question"`.

> First run needs internet: the embedder fetches a ~79 MB ONNX model on first
> use and caches it at `~/.cache/chroma/onnx_models/` (offline thereafter).

## Embeddings & dependencies (torch-free)

Embeddings are produced by `embedder.py`, a thin wrapper over ChromaDB's
built-in **`ONNXMiniLM_L6_V2`** — the **`all-MiniLM-L6-v2`** model run on
**onnxruntime (CPU)**. There is intentionally **no PyTorch / sentence-transformers**
dependency: the previous torch stack was ~1 GB (CUDA) and the embedding workload
is tiny, so CPU ONNX is faster to install, lighter, and keeps the KB **off the
GPU** (reserved on the Jetson for the LLM + object detector). All four scripts
import `Embedder` from `embedder.py`, so the embedding model lives in exactly
one place — don't reintroduce `SentenceTransformer`.

**Deploying to the Jetson (ARM64):** `git clone` carries the sources *and* the
prebuilt `chroma_db/` (it isn't gitignored), so the Jetson needs no re-ingest.
Just install `uv`, then the first `uv run` resolves light aarch64 wheels
(chromadb, onnxruntime) — no torch — and downloads the ONNX model once. If you
ever change the embedding model, re-run `uv run ingest.py` so stored vectors and
query vectors come from the same pipeline.

## How to answer Orio questions

**Always query the knowledge base before answering any question about Orio.**

Use this command to retrieve relevant chunks:

```bash
uv run query.py "the user's question here"
```

This returns the top 5 most relevant passages, each with a source location
(a PDF page number, or a note filename) and a relevance score. Read those
passages and synthesize a clear, direct answer. Always cite the source so the
user can cross-reference.

If the results are off-topic or low relevance (<0.3), rephrase the query with
more specific terms and run it again.

## Adding component docs

As you receive a new component's documentation, drop the PDF in `pdf/` and add
it incrementally — this only embeds the new file, leaving existing chunks alone:

```bash
uv run ingest_pdf.py pdf/jetson_orin_nano.pdf
```

Re-running on the same file replaces that file's chunks (no duplicates). Use the
full `uv run ingest.py` only when you want to rebuild the whole store from
scratch (e.g. after changing chunk settings). Name PDFs by component, since the
filename is the citation shown in results (e.g. `jetson_orin_nano.pdf p.42`).

### Image-heavy PDFs: vision-caption pre-pass

The text extractor is blind to images — diagrams, wiring drawings, dimensioned
mechanical drawings, and assembly photos contribute nothing to retrieval on
their own. For docs where the information lives in the pictures, add a caption
sidecar and `ingest_pdf.py` will fold it in automatically:

- Put captions in `captions/<pdf-stem>.captions.json` — a JSON object mapping
  page number (as a string) to an image description, e.g.
  `{"6": "Dimension drawing: base plate outer diameter Phi 110 mm ..."}`.
- Captions are appended to that page's text as a `[Figure] ...` block and
  embedded with it. Pages that had **no** extractable text (full-bleed photo
  pages) are still ingested via their caption.
- Citations stay page-accurate (e.g. `yahboom_2dof_ptz.pdf p.6`), so a caption
  answer points back to the right page of the source PDF.

Generate captions with a vision pass over the rendered pages (`pdftoppm -png`),
describing diagrams/photos and transcribing any labels and measurements so they
become searchable. Only caption pages where images carry real information;
text-heavy pages need none. No sidecar = plain text-only ingest (unchanged).

## Adding knowledge notes

For facts not in any PDF (gotchas, wiring decisions, setup steps, fixes you've
discovered), add a markdown file in the repo root and run
`uv run ingest_notes.py`. The filename becomes the cited source, so name notes
descriptively (e.g. `orio_power_wiring.md`).

## Topics covered

As component docs are ingested, the knowledge base will cover:

- **Compute** — NVIDIA Jetson Orin Nano (pinout, power, GPIO, CSI/USB, JetPack)
- **Microcontrollers** — STM32 (peripherals, comms with the Jetson, firmware)
- **Drive** — the 2 motors and their drivers (control signals, wiring, specs)
- **Vision** — stereo camera (interface, calibration, depth)
- **Audio** — microphones (input) and speaker (output)
- **Sensors** — IMU, encoders, and other onboard sensors
- **Integration** — wiring, power distribution, and inter-component communication

> Update this list as new component datasheets are added to `pdf/`.
