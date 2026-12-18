# Pathfinders RAG and Semantic Search

## Current implementation

Pathfinders keeps three data paths separate:

- `data/careers.json` is structured career requirements read through the read-only Filesystem MCP.
- `data/resources.json` remains the deterministic learning resource catalog.
- `data/knowledge/*.md` contains curated career guides that are chunked, embedded with local MiniLM ONNX, and indexed in SQLite.

`search_career_knowledge` computes a natural-language query embedding and performs exact cosine ranking over stored 384-dimensional vectors. SQL filters by the requested career before ranking. Each result preserves its document title, topic, career, source name, source URL, chunk ID, and excerpt. Results beyond the configured cosine-distance threshold are rejected. This keeps retrieval semantic: it does not use keyword matching or fixture embeddings in production.

MCP reads structured career JSON; RAG retrieves relevant prose. Neither replaces deterministic skill calculations or the existing four Python tools. Gemini remains the generation model.

## Documents and chunking

Each Markdown guide has front matter with `document_id`, `title`, `career`, `topic`, `experience_level`, `source_name`, and `source_url`. Headings define retrieval sections. A section-level source link can override the document source for that section. The authored guides contain concise summaries and learning suggestions rather than copied reference text.

The loader validates metadata and supported careers, normalizes whitespace, splits by headings, and forms overlapping character windows (default 900 characters with 120 overlap). IDs are SHA-256 hashes of the document ID, topic, and cleaned chunk. Duplicate chunks are removed. Indexing upserts current IDs and removes stale IDs. Repeated indexing is idempotent.

## Embeddings and the tokenizer incident

The embedding implementation uses `all-MiniLM-L6-v2` locally through ONNX Runtime. It loads the cached `model.onnx` and `tokenizer.json`, enables truncation/padding, runs CPU inference, applies attention-mask mean pooling, and L2-normalizes each 384-dimensional vector. Startup/download artifacts are hash checked before extraction. The existing downloaded model cache was preserved.

The original Chroma failure came from ChromaDB 1.5.9's ONNX embedding implementation calling `Tokenizer.enable_truncation()` and `enable_padding()` after its unbounded `tokenizers` dependency resolved to the incompatible 1.0 API. The production code no longer invokes Chroma. The replacement uses the verified `tokenizers==0.23.3` API directly and retains `onnxruntime==1.32.0`; Windows Python 3.13.13 execution confirmed the methods exist. `numpy==2.5.5` is pinned for the pooling/math implementation. No installed third-party source was modified or patched.

ChromaDB was also removed from `requirements-prod.txt` because the reviewed Chroma release had no verified fixed release for the reported advisories. The old `data/chroma/` directory and model cache were not deleted. Active vectors live at `data/pathfinders_vectors.sqlite3` by default; override with `CAREERPILOT_VECTOR_DB_PATH`. The current store can be rebuilt from curated Markdown with `python index_knowledge.py`.

## Source attribution and agent behavior

`Knowledge Advisor` has only the search tool and is configured to require a tool call. Explicit requests for citations, source URLs, or the curated knowledge base are routed directly to that specialist rather than relying on the Supervisor's discretionary delegation. General chat still uses the bounded Supervisor and specialist policy. The specialist returns only current retrieval results; source-preservation logic removes unverified links and appends the exact returned title, URL, and source name when needed. FastAPI emits citation cards only when the persisted execution trace records `search_career_knowledge` for that turn. No results means no source cards or invented links.

Career instructions distinguish current profile skills, learner-confirmed acquired skills, completed roadmap steps, and future planned steps. Skill-gap percentages remain deterministic Python outputs.

## Commands

From the project root, using the existing Windows virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe index_knowledge.py
.\.venv\Scripts\python.exe -m pytest tests/test_rag.py -q
```

The production container installs only `requirements-prod.txt`; local Streamlit/Plotly extras remain in `requirements.txt`. The first run needs network access if the verified MiniLM cache is absent. Search settings are `CAREERPILOT_RAG_TOP_K` and `CAREERPILOT_RAG_MAX_DISTANCE` (default 0.60).

## Verification results

The production index contains **3 documents and 34 chunks**. Re-indexing retains 34 rows and removes zero stale chunks. The real MiniLM integration regression checks finite 384-dimensional vectors, semantic questions for all three careers, career filtering, source metadata, unrelated-question rejection, idempotency, and reopening the SQLite file from a fresh process.

Observed local semantic retrieval:

- AI Engineer Git-before-Docker: three relevant hits, including Pro Git and career prerequisite material.
- Data Scientist statistics: one relevant OpenIntro result.
- Data Analyst cleaning versus visualization: two results from Kaggle Learn and Matplotlib.
- Unrelated violin question: zero relevant results.

Live Gemini tests verified actual `search_career_knowledge` calls for all three supported career questions. Returned source URLs matched each tool result's metadata. The unrelated violin request returned no citation and was labeled general guidance. A post-fix live response also produced validated API citation cards. The original skill-analysis workflow and all four custom tools were separately verified earlier.

Latest full Python suite: **118 passed, 1 skipped**. The skip is the existing opt-in live-agent pytest placeholder; live agent/RAG checks were run separately with the configured rotated key. `pip check`, Python compilation, production dependency audit, frontend tests/lint/typecheck/build, npm production audit, and `git diff --check` passed.

## Security and limitations

`pip-audit -r requirements-prod.txt` now reports no known vulnerabilities after removing ChromaDB and its production orjson dependency path. The `tokenizers==0.23.3` pin is outside the affected range (through 0.23.2) recorded for CVE-2026-85670 in OSV. The development environment can still have previously installed ChromaDB/orjson packages; they are not part of the production requirements manifest or active RAG path. Keep the public deployment gate disabled until target deployment, Docker and all other production controls are verified.

This is a small curated corpus and exact linear cosine search, appropriate to the current set of 34 chunks. It is not a general vector database replacement for large corpora or multi-instance writes. The distance threshold is hand-checked rather than calibrated on a labeled evaluation set. Career guidance is educational and does not predict employability.
