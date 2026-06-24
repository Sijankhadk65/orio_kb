"""Ingest Orio PDF(s) into ChromaDB vector store.

Drop one or more PDFs into the pdf/ folder — they are auto-detected, so there
is no filename to hard-code. Run a full (re)ingest with:

    uv run ingest.py

This recreates the collection from the PDFs, then upserts the curated markdown
notes so they survive a re-ingest.
"""

import re
import sys
from pathlib import Path

import chromadb
from pypdf import PdfReader
from rich.console import Console
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeRemainingColumn

from embedder import Embedder

PDF_DIR = Path("pdf")
DB_PATH = Path("chroma_db")
COLLECTION_NAME = "orio_docs"
CHUNK_SIZE = 400      # words per chunk
CHUNK_OVERLAP = 50    # words overlap between chunks
BATCH_SIZE = 64

console = Console()


def discover_pdfs(pdf_dir: Path) -> list[Path]:
    """All PDFs in the pdf/ folder."""
    return sorted(pdf_dir.glob("*.pdf"))


def extract_pages(pdf_path: Path) -> list[tuple[int, str]]:
    """Return list of (page_number, text) tuples for one PDF."""
    reader = PdfReader(str(pdf_path))
    pages = []
    with Progress(
        TextColumn(f"[cyan]Extracting {pdf_path.name}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeRemainingColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("", total=len(reader.pages))
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            text = re.sub(r"\s+", " ", text).strip()
            if text:
                pages.append((i, text))
            progress.advance(task)
    return pages


def chunk_pages(pages: list[tuple[int, str]], source: str) -> list[dict]:
    """Sliding-window word chunks across pages, preserving page + source refs."""
    chunks = []
    word_buffer: list[str] = []
    page_buffer: list[int] = []

    def flush(start_page: int, end_page: int):
        text = " ".join(word_buffer)
        chunks.append({
            "text": text,
            "start_page": start_page,
            "end_page": end_page,
            "source": source,
        })

    for page_num, text in pages:
        words = text.split()
        for word in words:
            word_buffer.append(word)
            page_buffer.append(page_num)
            if len(word_buffer) >= CHUNK_SIZE:
                flush(page_buffer[0], page_buffer[-1])
                # keep overlap
                word_buffer = word_buffer[-CHUNK_OVERLAP:]
                page_buffer = page_buffer[-CHUNK_OVERLAP:]

    if len(word_buffer) > CHUNK_OVERLAP:
        flush(page_buffer[0], page_buffer[-1])

    return chunks


def ingest():
    pdfs = discover_pdfs(PDF_DIR)
    if not pdfs:
        console.print(f"[red]No PDFs found in {PDF_DIR}/ — drop a documentation PDF there first.")
        sys.exit(1)

    console.print(f"[bold green]Orio Knowledge Base Ingestion")
    for p in pdfs:
        console.print(f"PDF: {p}  ({p.stat().st_size / 1e6:.0f} MB)")
    console.print()

    console.print("[cyan]Loading embedding model...")
    model = Embedder()

    all_chunks: list[dict] = []
    for pdf in pdfs:
        console.print(f"[cyan]Extracting text from {pdf.name}...")
        pages = extract_pages(pdf)
        console.print(f"  [green]Extracted {len(pages)} pages with text")
        chunks = chunk_pages(pages, source=pdf.name)
        console.print(f"  [green]{len(chunks)} chunks created")
        all_chunks.extend(chunks)

    console.print(f"[cyan]Connecting to ChromaDB...")
    client = chromadb.PersistentClient(path=str(DB_PATH))

    # Drop and recreate collection for a clean ingest
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    texts = [c["text"] for c in all_chunks]
    metadatas = [
        {"start_page": c["start_page"], "end_page": c["end_page"], "source": c["source"]}
        for c in all_chunks
    ]
    ids = [f"chunk_{i}" for i in range(len(all_chunks))]

    console.print(f"[cyan]Embedding and storing {len(all_chunks)} chunks (batch size {BATCH_SIZE})...")
    with Progress(
        TextColumn("[cyan]Embedding"),
        BarColumn(),
        TaskProgressColumn(),
        TimeRemainingColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("", total=len(all_chunks))
        for i in range(0, len(all_chunks), BATCH_SIZE):
            batch_texts = texts[i : i + BATCH_SIZE]
            batch_meta = metadatas[i : i + BATCH_SIZE]
            batch_ids = ids[i : i + BATCH_SIZE]
            embeddings = model.encode(batch_texts, show_progress_bar=False).tolist()
            collection.add(documents=batch_texts, embeddings=embeddings, metadatas=batch_meta, ids=batch_ids)
            progress.advance(task, len(batch_texts))

    # Also ingest the curated markdown notes so a full re-ingest doesn't drop them.
    console.print("\n[cyan]Ingesting markdown knowledge notes...")
    from ingest_notes import ingest_notes
    n_notes = ingest_notes(collection, model)
    console.print(f"  [green]{n_notes} note chunk(s) added")

    console.print(f"\n[bold green]Done! {len(all_chunks)} PDF chunks + {n_notes} note chunks stored in '{DB_PATH}'")
    console.print("Run [bold]uv run query.py[/bold] to start querying.")


if __name__ == "__main__":
    ingest()
