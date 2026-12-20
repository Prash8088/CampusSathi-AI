"""SentenceTransformer embedding service using all-MiniLM-L6-v2."""

import logging
import threading
from typing import List

import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Lazy-loading, thread-safe embedding generator with long-chunk sub-window pooling."""

    def __init__(self) -> None:
        self._model: SentenceTransformer | None = None
        self._lock = threading.Lock()

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    settings = get_settings()
                    logger.info("Loading SentenceTransformer model '%s'...", settings.EMBEDDING_MODEL_NAME)
                    self._model = SentenceTransformer(settings.EMBEDDING_MODEL_NAME)
                    logger.info("Embedding model loaded successfully.")
        return self._model

    def _embed_long_text(self, model: SentenceTransformer, text: str) -> List[float]:
        """
        Mean-pool overlapping 180-word windows so chunks longer than MiniLM's 256-token
        context window retain full semantic coverage.
        """
        words = text.split()
        if len(words) <= 180:
            vec = model.encode(text, normalize_embeddings=True, show_progress_bar=False)
            return vec.tolist()

        windows: List[str] = []
        step = 140
        for start in range(0, len(words), step):
            window = " ".join(words[start : start + 180])
            windows.append(window)
            if start + 180 >= len(words):
                break

        vecs = model.encode(windows, normalize_embeddings=True, show_progress_bar=False)
        mean_vec = np.mean(vecs, axis=0)
        norm = np.linalg.norm(mean_vec)
        if norm > 0:
            mean_vec = mean_vec / norm
        return mean_vec.tolist()

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate normalized vector embeddings for a list of document chunks."""
        if not texts:
            return []
        model = self._get_model()

        # Fast-path batch encoding when all texts fit inside MiniLM's 256-token window
        if all(len(t.split()) <= 180 for t in texts):
            vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return [vec.tolist() for vec in vectors]

        return [self._embed_long_text(model, text) for text in texts]

    def embed_query(self, query: str) -> List[float]:
        """Generate a normalized vector embedding for a user query."""
        model = self._get_model()
        return self._embed_long_text(model, query.strip())


embedding_service = EmbeddingService()
