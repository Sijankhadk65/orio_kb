"""Shared, torch-free text embedder for the Orio knowledge base.

Embeddings are produced by Chroma's built-in ONNXMiniLM_L6_V2 — the *same*
`all-MiniLM-L6-v2` model used before, but executed on onnxruntime (CPU) instead
of PyTorch. This drops a ~1GB CUDA torch install from the deploy and keeps the
KB off the GPU, which on the Jetson is reserved for the LLM + object detector.

`Embedder.encode()` mirrors the small slice of the old SentenceTransformer API
the scripts relied on (`.encode(texts).tolist()`), so call sites are unchanged.
"""

import numpy as np
from chromadb.utils import embedding_functions

# The ONNX build of this same model is fetched + cached on first use.
EMBED_MODEL = "all-MiniLM-L6-v2"


class Embedder:
    """Minimal stand-in for SentenceTransformer, backed by onnxruntime."""

    def __init__(self):
        self._ef = embedding_functions.ONNXMiniLM_L6_V2()

    def encode(self, texts, show_progress_bar: bool = False):
        """Embed a string or list of strings -> np.ndarray (call .tolist() for Chroma)."""
        if isinstance(texts, str):
            texts = [texts]
        return np.array(self._ef(list(texts)))
