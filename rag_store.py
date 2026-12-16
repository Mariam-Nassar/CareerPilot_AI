"""Persistent ChromaDB collection and idempotent knowledge indexing."""

from __future__ import annotations

from typing import Any

from rag_config import CHROMA_PATH, COLLECTION_NAME
from rag_documents import KnowledgeChunk, chunk_documents, load_documents


def _chroma():
    try:
        import chromadb
    except ImportError as exc:
        raise RuntimeError("ChromaDB is not installed. Run `python -m pip install -r requirements.txt`.") from exc
    return chromadb


def open_collection(path=CHROMA_PATH):
    try:
        client = _chroma().PersistentClient(path=str(path))
        return client.get_or_create_collection(name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"})
    except Exception as exc:
        raise RuntimeError(f"Could not initialize the local ChromaDB collection: {exc}") from exc


def index_knowledge(path=CHROMA_PATH, knowledge_dir=None) -> dict[str, int]:
    """Upsert stable IDs and remove stale IDs so reruns are safe."""
    docs = load_documents(knowledge_dir) if knowledge_dir is not None else load_documents()
    chunks = chunk_documents(docs)
    collection = open_collection(path)
    try:
        for start in range(0, len(chunks), 100):
            batch = chunks[start:start + 100]
            collection.upsert(
                ids=[item.chunk_id for item in batch],
                documents=[item.text for item in batch],
                metadatas=[item.metadata for item in batch],
            )
        expected = {item.chunk_id for item in chunks}
        existing = collection.get(include=[])
        stale = [chunk_id for chunk_id in existing.get("ids", []) if chunk_id not in expected]
        if stale:
            collection.delete(ids=stale)
    except Exception as exc:
        raise RuntimeError(f"Could not index curated career knowledge: {exc}") from exc
    return {"documents": len(docs), "chunks": len(chunks), "removed_stale_chunks": len(stale)}


def index_chunks(chunks: list[KnowledgeChunk], path, embeddings: list[list[float]] | None = None) -> Any:
    """Insert chunks; explicit vectors support deterministic store integration tests."""
    collection = open_collection(path)
    if chunks:
        if embeddings is not None and len(embeddings) != len(chunks):
            raise ValueError("Provide exactly one embedding vector per chunk.")
        values = {"ids": [c.chunk_id for c in chunks], "documents": [c.text for c in chunks],
                  "metadatas": [c.metadata for c in chunks]}
        if embeddings is not None:
            values["embeddings"] = embeddings
        collection.upsert(**values)
    return collection
