"""Ingest local markdown knowledge notes into the existing ChromaDB collection.

Unlike ingest.py (which re-embeds the full PDF and recreates the collection),
this script *upserts* the curated .md notes into the existing collection without
touching the PDF chunks. Run it after editing or adding a note:

    uv run ingest_notes.py

It is also called at the end of ingest.py so a full re-ingest preserves notes.
"""

import re
from pathlib import Path

import chromadb
from rich.console import Console

from embedder import Embedder

DB_PATH = Path("chroma_db")
COLLECTION_NAME = "orio_docs"
NOTES_DIR = Path(".")
EXCLUDE = {"CLAUDE.md", "README.md"}   # project instructions, not domain knowledge
CHUNK_SIZE = 400                        # words per chunk
CHUNK_OVERLAP = 50

console = Console()


def discover_notes() -> list[Path]:
    """All .md knowledge notes in the repo root, excluding instruction files."""
    return sorted(p for p in NOTES_DIR.glob("*.md") if p.name not in EXCLUDE)


def chunk_text(text: str) -> list[str]:
    """Sliding-window word chunks for a single note."""
    words = re.sub(r"\s+", " ", text).strip().split()
    if not words:
        return []
    if len(words) <= CHUNK_SIZE:
        return [" ".join(words)]
    chunks = []
    start = 0
    while start < len(words):
        chunk = words[start : start + CHUNK_SIZE]
        chunks.append(" ".join(chunk))
        if start + CHUNK_SIZE >= len(words):
            break
        start += CHUNK_SIZE - CHUNK_OVERLAP
    return chunks


def ingest_notes(collection, model, notes: list[Path] | None = None) -> int:
    """Upsert markdown notes into the given collection. Returns chunk count."""
    notes = notes if notes is not None else discover_notes()
    documents, metadatas, ids = [], [], []
    for note in notes:
        slug = note.stem
        text = note.read_text(encoding="utf-8")
        chunks = chunk_text(text)
        for i, chunk in enumerate(chunks):
            documents.append(chunk)
            # start_page/end_page kept for query.py compatibility; 0 = "not a PDF page"
            metadatas.append({"start_page": 0, "end_page": 0, "source": note.name})
            ids.append(f"note_{slug}_{i}")
        console.print(f"  [green]{note.name}[/green] → {len(chunks)} chunk(s)")

    if not documents:
        console.print("[yellow]No notes found to ingest.")
        return 0

    embeddings = model.encode(documents, show_progress_bar=False).tolist()
    # upsert so re-running updates existing note chunks instead of duplicating
    collection.upsert(documents=documents, embeddings=embeddings, metadatas=metadatas, ids=ids)
    return len(documents)


def main():
    if not DB_PATH.exists():
        console.print("[red]No database found. Run [bold]uv run ingest.py[/bold] first.")
        return
    console.print("[bold green]Ingesting markdown notes into ChromaDB")
    console.print("[cyan]Loading embedding model...")
    model = Embedder()
    client = chromadb.PersistentClient(path=str(DB_PATH))
    collection = client.get_collection(COLLECTION_NAME)

    console.print("[cyan]Embedding and upserting notes...")
    n = ingest_notes(collection, model)
    console.print(f"\n[bold green]Done! {n} note chunk(s) upserted. Total in collection: {collection.count()}")


if __name__ == "__main__":
    main()
