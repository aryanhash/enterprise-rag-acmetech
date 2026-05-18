"""Local embedding model + cross-encoder reranker."""

from __future__ import annotations

from functools import lru_cache
from typing import Sequence

import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer

from app.config import get_settings


@lru_cache
def _embedding_model() -> SentenceTransformer:
    s = get_settings()
    return SentenceTransformer(s.embedding_model)


@lru_cache
def _cross_encoder() -> CrossEncoder:
    s = get_settings()
    return CrossEncoder(s.cross_encoder_model)


def embed_texts(texts: list[str]) -> np.ndarray:
    model = _embedding_model()
    emb = model.encode(texts, normalize_embeddings=True)
    return np.asarray(emb, dtype=np.float32)


def embed_query(q: str) -> np.ndarray:
    return embed_texts([q])[0]


def rerank_pairs(query: str, passages: list[str], top_k: int) -> list[tuple[int, float]]:
    if not passages:
        return []
    ce = _cross_encoder()
    pairs = [[query, p] for p in passages]
    scores = ce.predict(pairs)
    order = sorted(range(len(passages)), key=lambda i: float(scores[i]), reverse=True)
    return [(i, float(scores[i])) for i in order[:top_k]]
