"""Agents SDK custom tool factory for source-attributed career search."""

from rag_retrieval import search_knowledge


def create_search_career_knowledge_tool():
    try:
        from agents import function_tool
    except ImportError as exc:
        raise RuntimeError("OpenAI Agents SDK is required for the RAG agent tool.") from exc

    @function_tool
    def search_career_knowledge(query: str, career: str, top_k: int = 4) -> str:
        """Search curated career documents and return matched excerpts with source titles and links."""
        import json
        return json.dumps(search_knowledge(query, career, top_k), ensure_ascii=False)

    return search_career_knowledge
