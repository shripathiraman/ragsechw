"""Embedding helper for BAAI/bge-small-en-v1.5 (384 dimensions)."""

from __future__ import annotations

from functools import lru_cache
import numpy as np
from sentence_transformers import SentenceTransformer

from .config import get_embedding_model_name

# BGE v1.5 recommends a short retrieval instruction on queries (not on passages).
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=1)
def get_model() -> SentenceTransformer:
    return SentenceTransformer(get_embedding_model_name())


def embed_passages(texts: list[str], batch_size: int = 32) -> np.ndarray:
    """Return L2-normalized 384-d embeddings for document chunks."""
    model = get_model()
    return model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )


def embed_query(query: str) -> list[float]:
    """Return L2-normalized 384-d embedding for a search query."""
    model = get_model()
    vec = model.encode(
        [f"{BGE_QUERY_PREFIX}{query}"],
        normalize_embeddings=True,
        show_progress_bar=False,
    )[0]
    return vec.tolist()
