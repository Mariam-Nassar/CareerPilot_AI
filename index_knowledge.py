"""Build or refresh the local MiniLM SQLite vector index from curated Markdown documents."""

from __future__ import annotations

from rag_store import index_knowledge


if __name__ == "__main__":
    summary = index_knowledge()
    print("Career knowledge index updated:")
    for name, count in summary.items():
        print(f"  {name}: {count}")
