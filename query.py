"""Query the Orio knowledge base."""

import sys
from pathlib import Path

import chromadb
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.text import Text

from embedder import Embedder

DB_PATH = Path("chroma_db")
COLLECTION_NAME = "orio_docs"
TOP_K = 5

console = Console()


def load_resources():
    if not DB_PATH.exists():
        console.print("[red]No database found. Run [bold]uv run ingest.py[/bold] first.")
        sys.exit(1)
    model = Embedder()
    client = chromadb.PersistentClient(path=str(DB_PATH))
    collection = client.get_collection(COLLECTION_NAME)
    return model, collection


def search(query: str, model, collection, top_k: int = TOP_K) -> list[dict]:
    embedding = model.encode([query]).tolist()
    results = collection.query(query_embeddings=embedding, n_results=top_k, include=["documents", "metadatas", "distances"])
    hits = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        hits.append({
            "text": doc,
            "start_page": meta.get("start_page", 0),
            "end_page": meta.get("end_page", 0),
            "source": meta.get("source"),
            "score": 1 - dist,
        })
    return hits


def _location(hit: dict) -> str:
    """Human-readable source location: a note name, or a PDF page/range."""
    if hit["start_page"] == 0 and hit["end_page"] == 0:
        return f"note: {hit['source']}" if hit.get("source") else "note"
    page = f"p.{hit['start_page']}" if hit["start_page"] == hit["end_page"] else f"p.{hit['start_page']}–{hit['end_page']}"
    return f"{hit['source']} {page}" if hit.get("source") else page


def display_hits(query: str, hits: list[dict]):
    console.print()
    console.print(Panel(f"[bold yellow]{query}", title="Query", border_style="yellow"))
    for i, hit in enumerate(hits, start=1):
        score = f"{hit['score']:.2f}"
        header = Text(f"#{i}  {_location(hit)}  (relevance {score})", style="bold cyan")
        console.print(Panel(hit["text"], title=header, border_style="dim"))
    console.print()


def interactive():
    console.print(Panel("[bold green]Orio Knowledge Base[/bold green]\nType your question or [bold]quit[/bold] to exit.", border_style="green"))
    console.print("[dim]Loading model and database...[/dim]")
    model, collection = load_resources()
    count = collection.count()
    console.print(f"[green]Ready — {count} chunks indexed\n")

    while True:
        try:
            query = Prompt.ask("[bold yellow]Ask")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Bye.[/dim]")
            break
        query = query.strip()
        if not query:
            continue
        if query.lower() in ("quit", "exit", "q"):
            console.print("[dim]Bye.[/dim]")
            break
        hits = search(query, model, collection)
        display_hits(query, hits)


def one_shot(query: str):
    model, collection = load_resources()
    hits = search(query, model, collection)
    display_hits(query, hits)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        one_shot(" ".join(sys.argv[1:]))
    else:
        interactive()
