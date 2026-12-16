"""Load, clean, chunk, and identify curated Markdown knowledge documents."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from rag_config import CHUNK_OVERLAP, CHUNK_SIZE, KNOWLEDGE_DIR

CAREERS = {"AI Engineer", "Data Scientist", "Data Analyst"}
FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", re.S)
FIELD = re.compile(r"^([a-z_]+):\s*(.*?)\s*$", re.M)
SOURCE = re.compile(r"\[Source:\s*([^\]]+)\]\((https?://[^)]+)\)")


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    text: str
    metadata: dict[str, str | int]


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\t ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_document(path: Path) -> tuple[dict[str, str], str]:
    match = FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    if not match:
        raise ValueError(f"Knowledge document {path.name} must start with YAML-style metadata.")
    metadata = dict(FIELD.findall(match.group(1)))
    required = {"document_id", "title", "career", "topic", "source_name", "source_url"}
    if not required.issubset(metadata):
        raise ValueError(f"Knowledge document {path.name} is missing required metadata fields.")
    if metadata["career"] not in CAREERS:
        raise ValueError(f"Knowledge document {path.name} has an unsupported career filter.")
    if not metadata["source_url"].startswith("https://"):
        raise ValueError(f"Knowledge document {path.name} source_url must use HTTPS.")
    return metadata, clean_text(match.group(2))


def load_documents(directory: Path = KNOWLEDGE_DIR) -> list[tuple[dict[str, str], str]]:
    """Load curated Markdown files, reporting missing or empty knowledge clearly."""
    if not directory.exists():
        raise FileNotFoundError(f"Knowledge directory is missing: {directory}")
    docs = []
    seen: set[str] = set()
    for path in sorted(directory.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        metadata, text = _parse_document(path)
        if not text:
            continue
        if metadata["document_id"] in seen:
            raise ValueError(f"Duplicate knowledge document ID: {metadata['document_id']}")
        seen.add(metadata["document_id"])
        docs.append((metadata, text))
    if not docs:
        raise FileNotFoundError(f"No non-empty Markdown knowledge documents found in {directory}")
    return docs


def chunk_documents(
    documents: list[tuple[dict[str, str], str]],
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[KnowledgeChunk]:
    """Chunk text on paragraph boundaries where possible with stable IDs."""
    if chunk_size < 1 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Chunk size must be positive and overlap must be smaller than chunk size.")
    chunks: list[KnowledgeChunk] = []
    for metadata, body in documents:
        sections = re.split(r"(?m)(?=^## )", body)
        section_chunks: list[tuple[str, str, str, str]] = []
        for section in sections:
            section = section.strip()
            if not section:
                continue
            lines = section.splitlines()
            heading = lines[0].lstrip("# ").strip() if lines[0].startswith("## ") else metadata["topic"]
            match = SOURCE.search(section)
            source_name = match.group(1) if match else metadata["source_name"]
            source_url = match.group(2) if match else metadata["source_url"]
            section = SOURCE.sub("", section).strip()
            section_chunks.extend((part, heading, source_name, source_url)
                                  for part in _split_text(section, chunk_size, overlap))
        seen_chunks: set[str] = set()
        for number, (part, topic, source_name, source_url) in enumerate(section_chunks):
            stable = f"{metadata['document_id']}\0{topic}\0{part}"
            chunk_id = hashlib.sha256(stable.encode("utf-8")).hexdigest()
            if chunk_id in seen_chunks:
                continue
            seen_chunks.add(chunk_id)
            item_metadata: dict[str, str | int] = {
                **metadata,
                "topic": topic,
                "source_name": source_name,
                "source_url": source_url,
                "chunk_index": number,
            }
            chunks.append(KnowledgeChunk(chunk_id, part, item_metadata))
    return chunks


def _split_text(text: str, size: int, overlap: int) -> list[str]:
    text = clean_text(text)
    result: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        part = text[start:end].strip()
        if part:
            result.append(part)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return result
