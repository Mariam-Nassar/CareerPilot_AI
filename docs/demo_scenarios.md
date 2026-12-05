# CareerPilot AI Demonstration Scenarios

## Demonstration steps

1. Install dependencies, set a valid `GEMINI_API_KEY` in `.env`, and ensure Node.js 24+ and npm are available.
2. Run `python main.py` and select a career, skills, and experience level.
3. Show the response fields: requirements, matches, gaps, curated-list coverage, ordered learning steps, and available catalog resources.
4. Ask a follow-up question, then type `exit`.
5. Show the local tool tests with `python -m pytest`.

## Example input and expected behavior

Career: `AI Engineer`; skills: `Python, SQL, Machine Learning`; level: `Beginner`.

The catalog contains eight requirements. Python and Machine Learning match, so deterministic calculation returns 2/8 = 25%. SQL is additional. The six absent requirements appear in a prerequisite-aware plan, with known resources linked from the local catalog. The agent should explain that 25% is curated-list coverage only.

For a full Data Analyst skill list, expect 100% coverage and no missing skills. For an empty list, expect 0% and a plan beginning with foundational skills. Invalid careers and levels are rejected with the supported options.

## Demonstrating function calling and MCP

Show model-initiated calls to `analyze_skills_tool`, `calculate_match_tool`, and `generate_roadmap_tool`. Show the Filesystem MCP call that reads `careers.json`. These calls are distinct: Python tools perform deterministic analysis; MCP exposes read-only filesystem access. The SDK filter permits only read tools and the server itself runs `--read-only` with `data/` as its allowed path. SDK tracing is disabled because Gemini is the configured model provider.

All three requested Gemini career profiles were verified twice, each in 7 model turns. The model requested `read_text_file` twice per run; both requests ran successfully and their call IDs matched the returned tool outputs. Follow-up conversation history was also tested through the SDK. Live requests use API quota, so avoid unnecessary repeats.

## Discussion questions and answers

**Why use tools for the percentage?** A deterministic formula is easier to test and prevents unsupported model estimates.

**What does the percentage mean?** It is the share of this curated starter list matched by the input, not a measure of job readiness.

**Why use MCP and custom tools?** MCP demonstrates a standard external tool connection for reading local career data; Python function tools implement project-specific analysis.

**What happens if MCP is unavailable?** The application reports a connection error and troubleshooting hint; it should not claim it retrieved career requirements.

**What is not part of Phase 2?** ChromaDB, SQLite memory, and Streamlit are planned for the final phase.
