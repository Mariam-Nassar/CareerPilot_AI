"""Configuration for local CareerPilot retrieval."""

from __future__ import annotations

import os
from pathlib import Path

from config import BASE_DIR

COLLECTION_NAME = "careerpilot_knowledge_v1"
EMBEDDING_MODEL = "all-MiniLM-L6-v2 (Chroma default ONNX runtime)"


def _positive_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return value


KNOWLEDGE_DIR = BASE_DIR / "data" / "knowledge"
CHROMA_PATH = Path(os.getenv("CAREERPILOT_CHROMA_PATH", str(BASE_DIR / "data" / "chroma")))
if not CHROMA_PATH.is_absolute():
    CHROMA_PATH = BASE_DIR / CHROMA_PATH
CHUNK_SIZE = _positive_int("CAREERPILOT_CHUNK_SIZE", 900, 100)
CHUNK_OVERLAP = _positive_int("CAREERPILOT_CHUNK_OVERLAP", 120, 0)
if CHUNK_OVERLAP >= CHUNK_SIZE:
    raise ValueError("CAREERPILOT_CHUNK_OVERLAP must be smaller than CAREERPILOT_CHUNK_SIZE.")
DEFAULT_TOP_K = _positive_int("CAREERPILOT_RAG_TOP_K", 4)
MAX_TOP_K = 10
try:
    MAX_COSINE_DISTANCE = float(os.getenv("CAREERPILOT_RAG_MAX_DISTANCE", "0.60"))
except ValueError as exc:
    raise ValueError("CAREERPILOT_RAG_MAX_DISTANCE must be numeric.") from exc
if not 0.0 <= MAX_COSINE_DISTANCE <= 2.0:
    raise ValueError("CAREERPILOT_RAG_MAX_DISTANCE must be between 0 and 2 for cosine distance.")
