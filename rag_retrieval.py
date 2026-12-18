"""Career-filtered semantic retrieval with source attribution."""

from __future__ import annotations

from typing import Any

from rag_config import DEFAULT_TOP_K, MAX_COSINE_DISTANCE, MAX_TOP_K
from rag_store import open_vector_store
from rag_embeddings import embed_texts
from rag_documents import CAREERS


def search_knowledge(query: str, career: str, top_k: int = DEFAULT_TOP_K,
                     collection: Any | None = None,
                     _query_embedding: list[float] | None = None) -> dict[str, Any]:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string.")
    if not isinstance(career, str) or career not in CAREERS:
        raise ValueError("career must be one of: AI Engineer, Data Scientist, Data Analyst.")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
        raise ValueError(f"top_k must be an integer between 1 and {MAX_TOP_K}.")
    try:
        selected = collection or open_vector_store()
        if selected.count() == 0:
            return {"results": [], "message": "The career knowledge index is empty. Run the indexing command first."}
        vector = _query_embedding if _query_embedding is not None else embed_texts([query.strip()])[0]
        raw = selected.query(query_embeddings=[vector], n_results=top_k, where={"career": career},
                             include=["documents", "metadatas", "distances"])
    except Exception as exc:
        raise RuntimeError(f"Career knowledge search failed ({type(exc).__name__}). Check the local MiniLM cache and vector database path.") from exc
    results = []
    ids = (raw.get("ids") or [[]])[0]
    documents = (raw.get("documents") or [[]])[0]
    metadatas = (raw.get("metadatas") or [[]])[0]
    distances = (raw.get("distances") or [[]])[0]
    for chunk_id, text, metadata, distance in zip(ids, documents, metadatas, distances):
        if distance is None or float(distance) > MAX_COSINE_DISTANCE:
            continue
        results.append({
            "chunk_id": chunk_id,
            "text": text,
            "title": metadata.get("title", "Untitled"),
            "career": metadata.get("career", career),
            "topic": metadata.get("topic", "general"),
            "experience_level": metadata.get("experience_level", "all"),
            "source_name": metadata.get("source_name", "Unknown source"),
            "source_url": metadata.get("source_url", ""),
            "distance": distance,
        })
    return {"results": results,
            "message": "" if results else "No relevant curated career knowledge was found for this query."}
