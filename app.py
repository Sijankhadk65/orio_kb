"""Orio Knowledge Base — Terminal UI."""

from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import ScrollableContainer, Vertical
from textual.widgets import Footer, Header, Input, Label, Static

DB_PATH = Path("chroma_db")
COLLECTION_NAME = "orio_docs"
EMBED_MODEL = "all-MiniLM-L6-v2"
TOP_K = 5


def location_label(start_page: int, end_page: int, source: str | None) -> str:
    """Human-readable source: a note name, or a PDF page/range."""
    if start_page == 0 and end_page == 0:
        return f"note: {source}" if source else "note"
    page = f"p.{start_page}" if start_page == end_page else f"p.{start_page}–{end_page}"
    return f"{source} {page}" if source else page


class ResultCard(Static):
    DEFAULT_CSS = """
    ResultCard {
        border: round $primary-darken-2;
        padding: 1 2;
        margin: 0 0 1 0;
        background: $surface;
    }
    ResultCard .card-header {
        color: $accent;
        text-style: bold;
    }
    ResultCard .card-body {
        color: $text;
        margin-top: 1;
    }
    """

    def __init__(self, rank: int, text: str, start_page: int, end_page: int, score: float, source: str | None):
        super().__init__()
        loc = location_label(start_page, end_page, source)
        self._header = f"#{rank}  {loc}  (relevance {score:.2f})"
        self._body = text

    def compose(self) -> ComposeResult:
        yield Label(self._header, classes="card-header")
        yield Label(self._body, classes="card-body")


class QueryBlock(Static):
    DEFAULT_CSS = """
    QueryBlock {
        border: round $accent-darken-2;
        padding: 0 2;
        margin: 0 0 1 0;
        background: $boost;
        color: $accent;
        text-style: bold italic;
    }
    """

    def __init__(self, query: str):
        super().__init__(f" {query}")


class StatusBar(Static):
    DEFAULT_CSS = """
    StatusBar {
        height: 1;
        background: $primary-darken-3;
        color: $text-muted;
        padding: 0 2;
    }
    """


class OrioApp(App):
    CSS = """
    Screen {
        layout: vertical;
    }

    #results {
        border: none;
        height: 1fr;
        padding: 0 1;
    }

    #input-row {
        height: auto;
        padding: 1 1 0 1;
        background: $panel;
        border-top: solid $primary-darken-2;
    }

    #query-input {
        width: 1fr;
    }

    #hint {
        height: 1;
        padding: 0 2;
        color: $text-muted;
        background: $panel;
    }
    """

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit"),
        Binding("ctrl+l", "clear", "Clear"),
    ]

    TITLE = "Orio Knowledge Base"

    def __init__(self):
        super().__init__()
        self._model: SentenceTransformer | None = None
        self._collection = None
        self._loaded = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield ScrollableContainer(id="results")
        yield Vertical(
            Input(placeholder="Ask anything about Orio… (Enter to search)", id="query-input"),
            id="input-row",
        )
        yield Static("Loading model and database…", id="hint")
        yield Footer()

    def on_mount(self) -> None:
        self.run_worker(self._load_resources, exclusive=True, thread=True)

    def _load_resources(self) -> None:
        model = SentenceTransformer(EMBED_MODEL)
        client = chromadb.PersistentClient(path=str(DB_PATH))
        collection = client.get_collection(COLLECTION_NAME)
        self._model = model
        self._collection = collection
        self._loaded = True
        count = collection.count()
        self.call_from_thread(self._set_ready, count)

    def _set_ready(self, count: int) -> None:
        self.query_one("#hint", Static).update(
            f"Ready — {count:,} chunks indexed  |  Ctrl+L to clear  |  Ctrl+C to quit"
        )
        self.query_one("#query-input", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        query = event.value.strip()
        if not query or not self._loaded:
            return
        event.input.clear()
        self.run_worker(lambda: self._do_search(query), exclusive=False, thread=True)

    def _do_search(self, query: str) -> None:
        self.call_from_thread(self._show_query, query)
        embedding = self._model.encode([query]).tolist()
        results = self._collection.query(
            query_embeddings=embedding,
            n_results=TOP_K,
            include=["documents", "metadatas", "distances"],
        )
        hits = [
            {
                "text": doc,
                "start_page": meta.get("start_page", 0),
                "end_page": meta.get("end_page", 0),
                "source": meta.get("source"),
                "score": 1 - dist,
            }
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ]
        self.call_from_thread(self._show_results, hits)

    def _show_query(self, query: str) -> None:
        container = self.query_one("#results", ScrollableContainer)
        container.mount(QueryBlock(query))
        container.scroll_end(animate=False)

    def _show_results(self, hits: list[dict]) -> None:
        container = self.query_one("#results", ScrollableContainer)
        for i, hit in enumerate(hits, start=1):
            card = ResultCard(i, hit["text"], hit["start_page"], hit["end_page"], hit["score"], hit.get("source"))
            container.mount(card)
        container.scroll_end(animate=True)

    def action_clear(self) -> None:
        container = self.query_one("#results", ScrollableContainer)
        container.remove_children()


if __name__ == "__main__":
    OrioApp().run()
