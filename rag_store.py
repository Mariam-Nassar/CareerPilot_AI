"""Persistent SQLite storage for MiniLM vectors and curated source metadata."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from typing import Any

import numpy as np

from rag_config import COLLECTION_NAME, VECTOR_DB_PATH
from rag_documents import KnowledgeChunk, chunk_documents, load_documents
from rag_embeddings import EMBEDDING_DIMENSIONS, embed_texts


class SQLiteVectorStore:
    """Small local exact-cosine vector store; suitable for this curated corpus."""

    def __init__(self, path: str | Path = VECTOR_DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS rag_chunks (
                chunk_id TEXT PRIMARY KEY,
                career TEXT NOT NULL,
                document TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                embedding BLOB NOT NULL,
                dimensions INTEGER NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_rag_chunks_career ON rag_chunks(career)")

    def count(self) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0])

    def get(self, *, include: list[str] | None = None) -> dict[str, Any]:
        included = set(include or [])
        columns = ["chunk_id", "document", "metadata_json", "embedding", "dimensions"]
        with self._connect() as db:
            rows = db.execute("SELECT " + ",".join(columns) + " FROM rag_chunks ORDER BY chunk_id").fetchall()
        result: dict[str, Any] = {"ids": [row["chunk_id"] for row in rows]}
        if "documents" in included:
            result["documents"] = [row["document"] for row in rows]
        if "metadatas" in included:
            result["metadatas"] = [json.loads(row["metadata_json"]) for row in rows]
        if "embeddings" in included:
            result["embeddings"] = [np.frombuffer(row["embedding"], dtype=np.float32).copy() for row in rows]
        return result

    def query(self, *, query_embeddings: list[list[float]], n_results: int,
              where: dict[str, str], include: list[str] | None = None) -> dict[str, Any]:
        career = where.get("career")
        if not career:
            raise ValueError("A career filter is required for semantic retrieval.")
        query = np.asarray(query_embeddings[0], dtype=np.float32)
        if query.ndim != 1 or not np.isfinite(query).all():
            raise ValueError("The query embedding must be a finite vector.")
        with self._connect() as db:
            rows = db.execute("""SELECT chunk_id,document,metadata_json,embedding,dimensions
                FROM rag_chunks WHERE career=?""", (career,)).fetchall()
        if not rows:
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
        matrix = np.stack([np.frombuffer(row["embedding"], dtype=np.float32) for row in rows])
        if matrix.shape[1] != query.shape[0]:
            raise ValueError("Query and indexed embedding dimensions do not match.")
        distances = 1.0 - matrix @ query
        selected = np.argsort(distances)[:n_results]
        return {
            "ids": [[rows[i]["chunk_id"] for i in selected]],
            "documents": [[rows[i]["document"] for i in selected]],
            "metadatas": [[json.loads(rows[i]["metadata_json"]) for i in selected]],
            "distances": [[float(distances[i]) for i in selected]],
        }

    def delete_not_in(self, chunk_ids: set[str]) -> int:
        with self._connect() as db:
            existing = {row[0] for row in db.execute("SELECT chunk_id FROM rag_chunks")}
            stale = existing - chunk_ids
            if stale:
                db.executemany("DELETE FROM rag_chunks WHERE chunk_id=?", [(value,) for value in stale])
        return len(stale)


def open_vector_store(path: str | Path = VECTOR_DB_PATH) -> SQLiteVectorStore:
    return SQLiteVectorStore(path)


def _upsert(chunks: list[KnowledgeChunk], vectors: list[list[float]], path: str | Path) -> SQLiteVectorStore:
    if len(chunks) != len(vectors):
        raise ValueError("Provide one embedding vector for each document chunk.")
    store = open_vector_store(path)
    records = []
    for chunk, vector in zip(chunks, vectors):
        values = np.asarray(vector, dtype=np.float32)
        if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
            raise ValueError("Embeddings must be non-empty finite vectors.")
        metadata = dict(chunk.metadata)
        records.append((chunk.chunk_id, str(metadata["career"]), chunk.text,
                        json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                        values.tobytes(), len(values)))
    with store._connect() as db:
        db.executemany("""INSERT INTO rag_chunks(chunk_id,career,document,metadata_json,embedding,dimensions)
            VALUES(?,?,?,?,?,?) ON CONFLICT(chunk_id) DO UPDATE SET career=excluded.career,
            document=excluded.document,metadata_json=excluded.metadata_json,embedding=excluded.embedding,
            dimensions=excluded.dimensions,updated_at=CURRENT_TIMESTAMP""", records)
    return store


def index_knowledge(path: str | Path = VECTOR_DB_PATH,
                    knowledge_dir: str | Path | None = None) -> dict[str, int]:
    """Build/update the SQLite index with real ONNX MiniLM embeddings."""
    documents = load_documents(knowledge_dir) if knowledge_dir is not None else load_documents()
    chunks = chunk_documents(documents)
    vectors = embed_texts([chunk.text for chunk in chunks])
    store = _upsert(chunks, vectors, path)
    stale = store.delete_not_in({chunk.chunk_id for chunk in chunks})
    return {"documents": len(documents), "chunks": len(chunks), "removed_stale_chunks": stale}


def index_chunks(chunks: list[KnowledgeChunk], path: str | Path,
                 embeddings: list[list[float]] | None = None) -> SQLiteVectorStore:
    """Upsert chunks; production indexing computes real vectors unless explicitly supplied."""
    vectors = embeddings if embeddings is not None else embed_texts([chunk.text for chunk in chunks])
    return _upsert(chunks, vectors, path)
