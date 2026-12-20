"""Persistent ChromaDB vector store service."""

import logging
import threading
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.api.models.Collection import Collection

from app.core.config import get_settings
from app.services.text_chunker import TextChunk

logger = logging.getLogger(__name__)


class VectorStoreService:
    """Manages persistent ChromaDB collection operations and metadata synchronization."""

    def __init__(self) -> None:
        self._client: Optional[chromadb.PersistentClient] = None
        self._collection: Optional[Collection] = None
        self._lock = threading.Lock()

    def _get_collection(self) -> Collection:
        if self._collection is None:
            with self._lock:
                if self._collection is None:
                    settings = get_settings()
                    chroma_dir = str(settings.chroma_path)
                    self._client = chromadb.PersistentClient(path=chroma_dir)
                    self._collection = self._client.get_or_create_collection(
                        name=settings.CHROMA_COLLECTION_NAME,
                        metadata={"hnsw:space": "cosine"},
                    )
                    logger.info(
                        "Initialized persistent ChromaDB at '%s' (collection='%s')",
                        chroma_dir,
                        settings.CHROMA_COLLECTION_NAME,
                    )
        return self._collection

    def reset_connection(self) -> None:
        """Reset cached ChromaDB client/collection (useful for restart/persistence tests)."""
        with self._lock:
            self._collection = None
            self._client = None

    def upsert_document_chunks(
        self,
        document_id: str,
        chunks: List[TextChunk],
        embeddings: List[List[float]],
    ) -> int:
        """Replace all chunks for document_id in ChromaDB atomically."""
        collection = self._get_collection()
        self.delete_document_chunks(document_id)

        if not chunks:
            return 0

        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [c.metadata for c in chunks]

        # Batch inserts in groups of 200 to stay comfortably under ChromaDB batch limits
        batch_size = 200
        for i in range(0, len(chunks), batch_size):
            collection.add(
                ids=ids[i : i + batch_size],
                embeddings=embeddings[i : i + batch_size],
                documents=documents[i : i + batch_size],
                metadatas=metadatas[i : i + batch_size],
            )
        return len(chunks)

    def update_document_metadata(self, document_id: str, updates: Dict[str, Any]) -> None:
        """Update metadata fields across all indexed chunks belonging to document_id."""
        collection = self._get_collection()
        existing = collection.get(where={"document_id": document_id}, include=["metadatas"])
        ids = existing.get("ids") or []
        metadatas = existing.get("metadatas") or []
        if not ids:
            return

        new_metadatas: List[Dict[str, Any]] = []
        for meta in metadatas:
            merged = dict(meta or {})
            merged.update(updates)
            new_metadatas.append(merged)

        collection.update(ids=ids, metadatas=new_metadatas)

    def delete_document_chunks(self, document_id: str) -> None:
        """Delete all vector chunks associated with document_id."""
        collection = self._get_collection()
        collection.delete(where={"document_id": document_id})

    def count_chunks(self, document_id: Optional[str] = None) -> int:
        """Count total chunks or chunks belonging to a single document."""
        collection = self._get_collection()
        if document_id:
            res = collection.get(where={"document_id": document_id}, include=[])
            return len(res.get("ids") or [])
        return collection.count()

    def query_chunks(
        self,
        query_embedding: List[float],
        where_filter: Optional[Dict[str, Any]],
        top_k: int,
    ) -> List[Dict[str, Any]]:
        """Run cosine similarity search against ChromaDB with metadata filtering."""
        collection = self._get_collection()
        total_count = collection.count()
        if total_count == 0:
            return []

        kwargs: Dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": min(top_k, total_count),
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter:
            kwargs["where"] = where_filter

        result = collection.query(**kwargs)
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        hits: List[Dict[str, Any]] = []
        for text, meta, dist in zip(docs, metas, dists):
            similarity = max(0.0, min(1.0, 1.0 - float(dist)))
            hits.append(
                {
                    "text": text,
                    "metadata": meta or {},
                    "distance": float(dist),
                    "similarity": round(similarity, 4),
                }
            )
        return hits


vector_store = VectorStoreService()
