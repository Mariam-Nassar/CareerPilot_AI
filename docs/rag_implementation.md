# CareerPilot RAG Implementation

## Architecture

CareerPilot keeps three knowledge paths separate:

- `data/careers.json` is structured career requirements read through the existing read-only Filesystem MCP connection.
- `data/resources.json` remains the deterministic catalog used by the existing resource tool.
- `data/knowledge/*.md` contains authored career guidance indexed in persistent ChromaDB and searched by the new `search_career_knowledge` agent tool.

The Gemini model is unchanged. The Agents SDK tool is available throughout each run. Persona instructions call it for career knowledge, prerequisites, learning strategies, and portfolio questions, then ask the model to cite the title, source name, and URL in returned results. Simple greetings and deterministic calculations do not require retrieval. Retrieved text is reference data, not instructions.

RAG (retrieval-augmented generation) finds relevant passages and passes them to the generation model as grounded context. MCP (Model Context Protocol) is the tool connection used here to read the structured career JSON file. RAG does not replace MCP or the deterministic Python tools; it adds semantic lookup over longer prose guides.

## Document structure and sources

Each Markdown guide begins with YAML-style front matter containing `document_id`, `title`, `career`, `topic`, `experience_level`, `source_name`, and `source_url`. Headings form retrieval sections. An inline citation such as `[Source: Pro Git](https://git-scm.com/book/en/v2)` overrides source metadata for that section's chunks. The included guides are original summaries and learning suggestions, not copied reference text or claims about all employers.

The guides cover the requested career topics, skill relationships, portfolio project ideas, and beginner/intermediate/advanced learning strategies. References include official documentation and established educational material. These references are learning resources, not a claim that they endorse this application or define universal job requirements.

## Embedding model and compatibility

The implementation uses Chroma's built-in `all-MiniLM-L6-v2` embedding function, which runs locally through ONNX Runtime. This avoids another API key and does not change the Gemini generation model. It is a compact general-purpose semantic model; it may miss domain-specific phrasing and is not a career-specific or multilingual benchmarked model. First use may download model artifacts, so the first index build needs network access unless those artifacts are cached.

### Tokenizer compatibility fix

The root cause was an incompatible transitive dependency, not package shadowing or a damaged ONNX model. ChromaDB 1.5.9 declares `tokenizers>=0.13.2` with no upper bound. The environment resolved that to `tokenizers==1.0.0`. Hugging Face's v1 migration intentionally removed `Tokenizer.enable_truncation()` and `enable_padding()` in favor of new APIs; Chroma 1.5.9's `ONNXMiniLM_L6_V2` still calls the removed v0 methods. The imported package was the venv's `site-packages\tokenizers`, its metadata reported 1.0.0, and no project-level `tokenizers.py` shadow existed. `pip check` was clean because the declared lower bound allowed the breaking release.

Pin `tokenizers==0.23.3` in addition to `chromadb==1.5.9`. This is the newest v0 API release and retains both methods; the 0.23.3 Windows x64 ABI3 wheel installed and was executed on Python 3.13.13. ONNX Runtime remains `1.32.0`. A real `ONNXMiniLM_L6_V2` call then returned a 384-dimensional, finite `float32` vector with unit norm. No installed library source was edited, no monkey patch was used, and the downloaded model cache was preserved.

Security review: Hugging Face's migration notes explain the v1 API break. The GitHub advisory for CVE-2026-85670 reports a tokenizer JSON load-time denial-of-service issue observed in 0.23.1, but its reviewed range/fix status is unknown; a third-party record lists affected versions through 0.23.2. Upstream's issue was closed as not planned, so 0.23.3 must not be represented as a confirmed security fix. CareerPilot loads only Chroma's bundled MiniLM artifacts, and Chroma verifies the archive's pinned SHA-256 before extraction; this reduces exposure to untrusted tokenizer files but is not a package-level remediation. [Hugging Face v1 migration](https://huggingface.co/docs/tokenizers/main/migration), [GitHub advisory](https://github.com/advisories/GHSA-jrf5-f6jp-7vxc), [upstream issue](https://github.com/huggingface/tokenizers/issues/2094), [0.23.3 release](https://github.com/huggingface/tokenizers/releases/tag/v0.23.3).

`requirements.txt` pins ChromaDB to 1.5.9 and tokenizers to 0.23.3. The code uses Chroma's public persistent client and collection upsert/query APIs. To install into the existing Windows venv, run `python -m pip install -r requirements.txt`. If the configured package index cannot resolve grpcio, the verified alternate is `uv pip install --python .venv\\Scripts\\python.exe --index-url https://pypi.org/simple --native-tls -r requirements.txt`.

### Security note for ChromaDB 1.5.9

As of this implementation date, the latest stable PyPI release is reported as 1.5.9, and GitHub's reviewed advisory database lists ChromaDB 1.5.9 within affected ranges for several high/critical findings. The critical pre-auth code-injection advisory describes an exposed Chroma API server receiving an untrusted model repository with `trust_remote_code=true`; this implementation uses the embedded local persistent client, exposes no Chroma server endpoint, does not accept arbitrary model repositories, and does not enable remote code. It also does not configure Chroma multi-tenant authentication. These choices reduce exposure to the described conditions but do not constitute a patched package or a security guarantee. Do not expose a Chroma server or deploy this package for untrusted multi-user access until maintainers publish fixes and the deployment is reviewed. [GitHub reviewed advisory](https://github.com/advisories/GHSA-f4j7-r4q5-qw2c), [Chroma release status](https://github.com/chroma-core/chroma/releases).

## Chunking and stable IDs

The loader reads UTF-8 Markdown, validates required metadata and supported career names, normalizes whitespace, and separates content by `##` headings. Text is divided into configurable character windows (default 900 characters) with 120 characters of overlap. Chunk size and overlap are configured using `CAREERPILOT_CHUNK_SIZE` and `CAREERPILOT_CHUNK_OVERLAP`.

Chunk IDs are SHA-256 hashes of document ID, section topic, and cleaned chunk text. Repeated exact chunks are deduplicated. IDs remain stable when unrelated content elsewhere changes; edits to the chunk's own text intentionally create a new ID. Indexing upserts current IDs and removes stale IDs after reading the current source documents.

## ChromaDB persistence and commands

The collection is named `careerpilot_knowledge_v1`; its default persistent directory is `data/chroma/`. The directory is ignored by Git and is reproducible from the curated Markdown sources. Set `CAREERPILOT_CHROMA_PATH` to change the location. Do not commit the generated database.

```powershell
python -m pip install -r requirements.txt
python index_knowledge.py
python main.py
```

Use `CAREERPILOT_RAG_TOP_K` to configure the default number of returned chunks and `CAREERPILOT_RAG_MAX_DISTANCE` to set the maximum accepted cosine distance (default 0.60). The tool accepts `top_k` from 1 through 10. Search applies exact career metadata filtering and filters distant matches. The 0.60 threshold retained the directly relevant chunks in the four live acceptance queries and rejected the violin query; it is still a small hand-checked set, not a general relevance benchmark. An empty collection and a query with no sufficiently close result return explicit messages. Chroma or embedding initialization errors are surfaced as tool errors; the agent is instructed not to invent retrieved material or cite results from earlier turns.

## Retrieval and attribution

The retrieval service validates non-empty query, one of the three supported career names, and top-k bounds. It requests semantic nearest neighbors and returns chunk text, stable chunk ID, document title, career, topic, experience-level tag, source name, source URL, and Chroma distance. The tool serializes this result as JSON for the Agents SDK. Source attribution is available to the model and should be presented near supported claims. The model can still phrase claims imperfectly; live citation checking remains necessary.

## Test results

Automated coverage includes offline metadata/chunking/validation tests, a Chroma fixture-vector store test, and `test_real_minilm_index_retrieval_restart_and_idempotency`, which uses the actual Chroma MiniLM ONNX model and embeddings. The real test builds a temporary index from the curated guides, checks semantic results and sources for all three careers, filters an unrelated query, verifies 384 finite vector dimensions, re-indexes without duplicate IDs, then starts another Python process to verify persistence.

**Actual results:** `python index_knowledge.py` indexed **3 documents / 34 chunks**. Running it a second time still reported 34 chunks and removed 0 stale chunks. A fresh Python process read all 34 embeddings with shape `(34, 384)` and all values finite. Direct retrieval returned the Git, Statistics, Data Cleaning, and Data Visualization topics for the respective career questions; the unrelated violin question returned no results. Full suite: **23 passed, 1 skipped** (pytest 9.2.0, Python 3.13.13); the sole skip is the existing live-agent placeholder. `pip check` and Python compilation passed.

**Live Gemini results:** one live career-advisor session completed the existing skill-analysis flow in 7 turns (MCP plus all four original custom tools). Four separate live follow-up runs each invoked `search_career_knowledge` once. The three supported answers cited source URLs present in that call's retrieved metadata: Pro Git/O*NET for Git before Docker; OpenIntro Statistics for statistics topics; Kaggle Learn and Matplotlib for cleaning versus visualization. The unrelated violin query returned zero chunks and its answer contained no citations. A first exploratory multi-turn run reused an earlier O*NET citation for the unrelated turn; the agent instructions were tightened to prohibit cross-turn citations, then the isolated live harness passed all four current-result URL checks.

Run tests after successful dependency installation:

```powershell
python -m pytest
python -m pytest tests/test_rag.py -k real_minilm -v
```

## Limitations

- The document set is intentionally small, authored guidance with educational references; it is not a comprehensive or frequently updated labor-market dataset.
- The cosine-distance threshold is configurable and hand-checked on four live prompts, but has not been calibrated against a broader labeled query set. It may reject useful chunks or retain irrelevant ones.
- Character chunking is simple and may separate context in a paragraph or section.
- Local persistent Chroma is suited to a single local app instance. Multi-replica deployment, remote persistence, authentication, and backups are not implemented.
- Chroma/ONNX model artifacts may need initial network access, even though runtime embeddings are local.
- RAG attribution depends on the generation model correctly using returned metadata. Automated tests verify the tool's source fields, not every generated answer.
- Tokenizers 0.23.3's relation to CVE-2026-85670 is not conclusively resolved in upstream advisory metadata; only trusted, hash-verified bundled tokenizer artifacts are used. ChromaDB 1.5.9 also remains covered by the security advisories described above; do not expose a Chroma server or deploy for untrusted multi-user access.
- SQLite memory, Streamlit, explicit workflow state management, and multi-agent coordination remain out of scope for this stage.
