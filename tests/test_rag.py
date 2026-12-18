"""Offline RAG tests; real MiniLM integration tests are explicitly marked as integration."""

from pathlib import Path

import pytest

from rag_documents import chunk_documents, load_documents
from rag_retrieval import search_knowledge


def test_load_curated_documents_and_required_metadata():
    docs = load_documents()
    assert {meta["career"] for meta, _ in docs} == {"AI Engineer", "Data Scientist", "Data Analyst"}
    expected_topics = {
        "AI Engineer": {"Python", "Git", "Machine Learning", "Deep Learning", "PyTorch", "LLM Applications",
                        "Docker", "Model Deployment", "Skill prerequisites", "Portfolio project recommendations",
                        "Learning strategies by experience"},
        "Data Scientist": {"Python", "SQL", "Statistics", "Pandas", "NumPy", "Machine Learning",
                            "Data Visualization", "Skill prerequisites", "Portfolio project recommendations",
                            "Learning strategies by experience"},
        "Data Analyst": {"Excel", "SQL", "Python", "Statistics", "Power BI", "Data Visualization",
                         "Data Cleaning", "Skill prerequisites", "Portfolio project recommendations",
                         "Learning strategies by experience"},
    }
    for metadata, body in docs:
        assert metadata["document_id"] and metadata["title"] and metadata["topic"]
        assert metadata["source_name"] and metadata["source_url"].startswith("https://")
        assert body
        headings = {line[3:] for line in body.splitlines() if line.startswith("## ")}
        assert expected_topics[metadata["career"]].issubset(headings)


def test_chunking_preserves_metadata_sources_and_stable_ids():
    docs = load_documents()
    first = chunk_documents(docs, chunk_size=320, overlap=40)
    second = chunk_documents(docs, chunk_size=320, overlap=40)
    assert first == second
    assert len({item.chunk_id for item in first}) == len(first)
    assert all(item.metadata["career"] in {"AI Engineer", "Data Scientist", "Data Analyst"} for item in first)
    assert all(item.metadata["source_url"].startswith("https://") for item in first)
    assert any(item.metadata["topic"] == "Git" and "Pro Git" in item.metadata["source_name"] for item in first)
    assert all(len(item.text) <= 320 for item in first)


def test_duplicate_chunk_content_is_deduplicated():
    metadata = {"document_id": "duplicate-test", "title": "Duplicate Test", "career": "AI Engineer",
                "topic": "guide", "experience_level": "all", "source_name": "Example",
                "source_url": "https://example.org/"}
    chunks = chunk_documents([(metadata, "## Git\n\nSame paragraph.\n\n## Git\n\nSame paragraph.")],
                             chunk_size=200, overlap=10)
    assert len(chunks) == 1


def test_missing_knowledge_directory_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="Knowledge directory is missing"):
        load_documents(tmp_path / "absent")


def test_empty_and_invalid_queries_are_explicit():
    with pytest.raises(ValueError, match="non-empty"):
        search_knowledge("  ", "AI Engineer", collection=object())
    with pytest.raises(ValueError, match="career must"):
        search_knowledge("Python", "Other", collection=object())
    with pytest.raises(ValueError, match="top_k"):
        search_knowledge("Python", "AI Engineer", 0, collection=object())


def test_sqlite_retrieval_preserves_sources_and_career_filter(tmp_path):
    from rag_documents import KnowledgeChunk
    from rag_store import index_chunks

    path = tmp_path / "vectors.sqlite3"
    analyst = KnowledgeChunk("chunk-1", "Cleaning addresses missing and inconsistent values.",
        {"title": "Data Analyst Guide", "career": "Data Analyst", "topic": "Data Cleaning",
         "source_name": "Kaggle Learn", "source_url": "https://www.kaggle.com/learn/data-cleaning"})
    engineer = KnowledgeChunk("chunk-2", "Git records project changes.",
        {"title": "AI Engineer Guide", "career": "AI Engineer", "topic": "Git",
         "source_name": "Pro Git", "source_url": "https://git-scm.com/book/en/v2"})
    store = index_chunks([analyst, engineer], path, embeddings=[[1, 0, 0], [0, 1, 0]])
    result = search_knowledge("difference between cleaning and visualization", "Data Analyst", 3,
                              collection=store, _query_embedding=[1, 0, 0])
    assert result["results"][0]["source_name"] == "Kaggle Learn"
    assert result["results"][0]["source_url"].startswith("https://")
    assert result["results"][0]["topic"] == "Data Cleaning"
    assert all(hit["career"] == "Data Analyst" for hit in result["results"])


def test_retrieval_rejects_distant_matches(tmp_path, monkeypatch):
    import rag_retrieval
    from rag_documents import KnowledgeChunk
    from rag_store import index_chunks

    monkeypatch.setattr(rag_retrieval, "MAX_COSINE_DISTANCE", 0.1)
    metadata = {"title": "Guide", "career": "Data Analyst", "topic": "Other",
                "source_name": "Example", "source_url": "https://example.org/"}
    store = index_chunks([KnowledgeChunk("far", "A distant vector", metadata)],
                         tmp_path / "vectors.sqlite3", embeddings=[[-1, 0, 0]])
    result = search_knowledge("unrelated topic", "Data Analyst", collection=store,
                              _query_embedding=[1, 0, 0])
    assert result["results"] == []
    assert "No relevant" in result["message"]


def test_empty_vector_index_has_setup_message(tmp_path):
    from rag_store import open_vector_store

    result = search_knowledge("Python", "AI Engineer", collection=open_vector_store(tmp_path / "empty.sqlite3"))
    assert result["results"] == []
    assert "empty" in result["message"].lower()


def test_sqlite_vector_index_persistence_and_query(tmp_path):
    from rag_documents import KnowledgeChunk
    from rag_store import index_chunks, open_vector_store

    path = tmp_path / "vectors.sqlite3"
    metadata = {"document_id": "integration", "title": "Integration Guide", "career": "AI Engineer",
                "topic": "Git", "experience_level": "all", "source_name": "Pro Git",
                "source_url": "https://git-scm.com/book/en/v2", "chunk_index": 0}
    chunks = [KnowledgeChunk("integration-git", "Git records changes and supports branches.", metadata),
              KnowledgeChunk("integration-other", "Excel tables summarize values.",
                             {**metadata, "title": "Other Guide", "topic": "Excel"})]
    store = index_chunks(chunks, path, embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    assert store.count() == 2
    reopened = open_vector_store(path)
    result = search_knowledge("version control and branches", "AI Engineer", collection=reopened,
                              _query_embedding=[1.0, 0.0, 0.0])
    assert result["results"][0]["source_name"] == "Pro Git"
    assert result["results"][0]["chunk_id"] == "integration-git"


def test_real_minilm_index_retrieval_restart_and_idempotency(tmp_path):
    """Exercise the production ONNX MiniLM function, not fixed test vectors."""
    import json
    import subprocess
    import sys

    import numpy as np
    from rag_embeddings import MODEL_CACHE
    from rag_retrieval import search_knowledge
    from rag_store import index_knowledge, open_vector_store

    model_dir = MODEL_CACHE / "onnx"
    if not (model_dir / "model.onnx").is_file() or not (model_dir / "tokenizer.json").is_file():
        pytest.skip("MiniLM model cache is not populated; run `python index_knowledge.py` once online")

    db_path = tmp_path / "minilm_vectors.sqlite3"
    first_summary = index_knowledge(path=db_path)
    collection = open_vector_store(db_path)
    assert first_summary["documents"] == 3
    assert first_summary["chunks"] > 0
    assert collection.count() == first_summary["chunks"]

    indexed = collection.get(include=["embeddings", "metadatas"])
    vectors = np.asarray(indexed["embeddings"], dtype=np.float32)
    assert vectors.shape == (first_summary["chunks"], 384)
    assert np.isfinite(vectors).all()

    scenarios = [
        ("AI Engineer", "Why should I learn Git before Docker?", {"Git", "Docker"}, "https://git-scm.com/book/en/v2"),
        ("Data Scientist", "What statistics topics should I study first?", {"Statistics"}, "https://www.openintro.org/book/os/"),
        ("Data Analyst", "What is the difference between data cleaning and data visualization?",
         {"Data Cleaning", "Data Visualization"}, "https://www.kaggle.com/learn/data-cleaning"),
    ]
    for career, query, expected_topics, expected_url in scenarios:
        result = search_knowledge(query, career, collection=collection)
        assert result["results"], f"No MiniLM results for {career}: {query}"
        assert all(hit["career"] == career for hit in result["results"])
        assert expected_topics.intersection({hit["topic"] for hit in result["results"]})
        assert any(hit["source_url"] == expected_url for hit in result["results"])

    unrelated = search_knowledge("How do I train for a professional violin performance?",
                                 "Data Analyst", collection=collection)
    assert unrelated["results"] == []
    assert "No relevant" in unrelated["message"]

    second_summary = index_knowledge(path=db_path)
    assert second_summary["chunks"] == first_summary["chunks"]
    assert second_summary["removed_stale_chunks"] == 0
    assert collection.count() == first_summary["chunks"]

    restart_script = (
        "import json, numpy as np, sys; "
        "from rag_store import open_vector_store; "
        "c=open_vector_store(sys.argv[1]); d=c.get(include=['embeddings','metadatas']); "
        "v=np.asarray(d['embeddings'],dtype=np.float32); "
        "print(json.dumps({'count':c.count(),'dimensions':v.shape[1],"
        "'finite':bool(np.isfinite(v).all()),'careers':sorted({m['career'] for m in d['metadatas']})}))"
    )
    import os
    child_env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    restarted = subprocess.run([sys.executable, "-c", restart_script, str(db_path)],
                               check=True, capture_output=True, text=True, env=child_env)
    persisted = json.loads(restarted.stdout.strip().splitlines()[-1])
    assert persisted == {"count": first_summary["chunks"], "dimensions": 384, "finite": True,
                         "careers": ["AI Engineer", "Data Analyst", "Data Scientist"]}

