# Example Knowledge Note

This is a template for curated knowledge notes. Each `.md` file in the repo root
(except `CLAUDE.md` and `README.md`) is chunked and embedded into the vector
store, and its filename is shown as the citation source in query results.

Use notes for knowledge that is **not** in the source PDF, or that you want to
surface more reliably:

- Setup steps and environment quirks specific to this machine
- Fixes and workarounds you've discovered
- Distilled summaries of important procedures
- Error codes and their resolutions

## How to use

1. Copy this file to a descriptive name, e.g. `orio_setup.md`.
2. Write the knowledge in plain markdown — headings, code blocks, lists all work.
3. Run `uv run ingest_notes.py` to index it (no need to re-ingest the PDF).
4. Delete this `example_note.md` once you have real notes.
