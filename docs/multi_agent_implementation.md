# Pathfinders multi-agent implementation

## Architecture

```mermaid
flowchart TD
  Chat[Streamlit AI Career Advisor] --> Route{Saved-memory answer?}
  Route -->|Yes, deterministic| SQLite[(Profile-scoped SQLite)]
  Route -->|No| WF[WorkflowService chat run]
  WF --> Supervisor[Pathfinders Supervisor]
  Supervisor -->|0 to 2 distinct delegates| Skill[Skill Analyst]
  Supervisor -->|0 to 2 distinct delegates| Planner[Learning Planner]
  Supervisor -->|0 to 2 distinct delegates| Knowledge[Knowledge Advisor]
  Skill --> AnalysisTools[Analyze skills and calculate coverage]
  Skill --> MCP[Read-only Filesystem MCP]
  Planner --> PlanTools[Generate roadmap and recommend resources]
  Knowledge --> RAG[Career knowledge retrieval]
  RAG --> VectorDB[(SQLite MiniLM vectors)]
  WF --> Trace[Allow-listed execution events]
  Trace --> SQLite
  WF -->|Completed response only| SQLite
```

The local environment used for implementation has Python 3.13.13 and OpenAI Agents SDK `openai-agents 0.26.2`. The team uses one Gemini-compatible `OpenAIChatCompletionsModel` and one per-request `AsyncOpenAI` client. SDK tracing remains disabled; HTTP retries are set to zero so the workflow service owns retries.

## Coordination mechanism and limits

The Supervisor receives three strict Agents SDK `function_tool` delegates. Each delegate calls its specialist with the SDK's `Runner.run`, passing the same typed `PathfindersAgentContext`; the specialist returns findings to the Supervisor, which writes one user-facing answer. This generated-task pattern keeps the Supervisor in control and does not transfer its chat history to a specialist. We use explicit function tools with `Runner.run` instead of SDK handoffs so the application can atomically reserve a request-scoped specialist slot and reject duplicate or third specialist calls before another model run. Specialist agents do not receive delegate tools, so recursion is impossible.

Limits are enforced in code and SDK configuration:

- At most two distinct specialists per user request. Repeated or third specialist calls return a bounded refusal string without another `Runner.run`.
- Supervisor `max_turns=4`; specialist `max_turns=3`.
- Gemini HTTP client retries are disabled. The existing workflow service allows one retry for coordinated chat, with its existing retry delay handling.
- The shared Gemini client is closed after a turn. The MCP server is scoped to the current async call.
- Simple deterministic progress/next-skill answers bypass Gemini as before. Multi-agent coordination is only used by the Streamlit model-backed chat; the existing terminal single-agent flow is preserved.
- Set `CAREERPILOT_AGENT_MODE=single_agent` in `.env` to select the preserved single-agent Streamlit fallback; the default is `multi_agent`. This operator-controlled mode avoids automatic second model calls after coordination failures.

## Agent responsibilities and tools

| Agent | Responsibilities | Assigned tools / data |
|---|---|---|
| Supervisor | Interpret intent, delegate only when useful, combine results, produce the final answer | `delegate_skill_analyst`, `delegate_learning_planner`, `delegate_knowledge_advisor` |
| Skill Analyst | Compare current skills with curated career requirements and explain gaps | `analyze_skills_tool`, `calculate_match_tool`; read-only Filesystem MCP is available for additional catalog details |
| Learning Planner | Explain saved progress/roadmap, order new plans by prerequisites, and cite catalog resources | `generate_roadmap_tool`, `recommend_resources_tool`; does not write roadmaps or progress |
| Knowledge Advisor | Answer career-learning questions grounded in retrieved passages | `search_career_knowledge`; exact current result titles and source URLs are required for citations |

All deterministic logic remains in `tools.py`, `rag_retrieval.py`, and the existing resource catalog. The typed context supplies the active career, current skills, experience, validated career requirements/priorities/prerequisites, saved roadmap, progress summary, up to eight recent completed messages truncated to 600 characters each, and a small workflow summary. The profile ID is held for workflow scoping but omitted from model instructions. No credentials or hidden reasoning are included.

## Workflow and memory integration

Each model-backed Streamlit chat turn gets a persisted workflow record and uses the existing `INITIALIZED → VALIDATING_PROFILE → LOADING_MEMORY → GENERATING_AGENT_EXPLANATION` state path. To avoid a database rebuild, schema v2's existing `agent_explanation` workflow type is retained, and the typed context's `workflow_purpose="multi_agent_chat"` distinguishes chat records from roadmap explanations. Workflow Monitor renders this purpose as “Multi-Agent Chat”. This reuse is visible in the underlying database type and is a known naming limitation.

Allow-listed events are stored through the existing compare-and-set workflow event API: Supervisor start/completion, specialist selection/start/completion, delegation rejection, tool start/completion, recoverable failure, retry, and final response status. Event details are validated and contain only approved agent/specialist/tool names, status/reason, and error class. Prompts, model output, tool arguments/results, and chain-of-thought are not written to workflow metadata.

The submitted user message begins as pending in the existing conversation table. Only a successful completed final response is committed as the assistant message. A failed/cancelled turn is marked failed and excluded from restored history. An exhausted transient workflow remains `retry_pending`; its profile-scoped pending message can be resumed from Workflow Monitor. No SDK tool-call sequence is persisted or replayed.

## Streamlit integration

The existing eight-page layout is unchanged. AI Career Advisor shows a compact, collapsed “Latest agent execution” summary from persisted workflow events: Supervisor, distinct specialists, tools, status, retry count, and measured workflow duration. Workflow Monitor identifies chat workflows and displays the real specialist/tool event rows and existing state sequence. It exposes the existing Resume and Cancel actions; cancellation marks the pending chat message failed.

## Failure handling

Gemini 429/5xx, connection errors, timeouts, MCP errors, and RAG service errors use the existing recoverable classifier and at most one workflow retry for coordinated chat. Invalid output and maximum-turn errors are not retried as transient service faults. Missing API credentials block only model-backed chat; deterministic offline features remain available. Errors surfaced in Streamlit continue through `safe_error` and do not expose provider response bodies or credentials. Existing saved roadmaps/progress are not written by specialist agents.

## Verification

### Automated

`tests/test_multi_agent.py` validates exact specialist tool assignment, non-recursive specialists, typed context propagation, two-specialist and duplicate-delegation limits, profile-scoped workflow events, successful retry, final-only conversation storage, and resumable retry exhaustion. Streamlit AppTest verifies the persisted trace renders in Workflow Monitor. Existing tests continue to cover the single-agent builder, MCP read-only filter, deterministic local chat, profile isolation, and other baseline functionality.

Baseline before Stage 5 was **87 passed, 1 skipped**. The final suite reports **94 passed, 1 skipped, 0 failed**. `python -m pip check`, targeted `py_compile`, and `git diff --check` passed. Streamlit started against a temporary database and `/_stcore/health` returned HTTP 200 (`ok`). The skipped test is the repository's manual live-agent placeholder; live cases below were run separately.

### Live Gemini acceptance

The authorized live checks use a temporary SQLite database/profile and the persistent SQLite MiniLM vector index; they do not update real user profiles. Each result should be assessed from both the final response and the saved workflow event trace. Actual results from this implementation run:

| Case | Expected evidence | Actual |
|---|---|---|
| Skill gap | Skill Analyst selected; both deterministic analysis tools called | Passed: Skill Analyst called `analyze_skills_tool` and `calculate_match_tool`; response reported the temporary profile's 25.0% curated coverage |
| Learning plan | Learning Planner selected and catalog resource tool used | Passed after tightening the planner instructions: Learning Planner called `recommend_resources_tool`; response followed the saved roadmap order |
| Knowledge question | Knowledge Advisor calls RAG and answer cites current retrieved metadata | Passed: `search_career_knowledge` ran; citation URLs included `https://d2l.ai/` and `https://www.onetonline.org/`, both present in the same-query retrieved metadata |
| Combined request | Supervisor delegates to Skill Analyst and Learning Planner | Passed: both specialists ran; analysis/coverage and resource tools completed; final answer combined gaps, order, and a resource with zero retries |
| Saved progress | Deterministic response without a model workflow | Passed: no new workflow was created |
| Failure recovery | Controlled mocks, not deliberate quota exhaustion | Passed in automated tests: one timeout retried successfully; exhausted timeout remained resumable with the pending message intact |

The successful live checks used the configured Gemini key without printing or persisting it. Output above is representative; citation URLs were programmatically compared with retrieved source metadata for the live Knowledge Advisor query. One early live skill-analysis attempt exhausted the specialist turn limit after the model repeated the same read-only MCP file read. The typed context was adjusted to provide the already validated career requirements for basic skill comparisons, leaving MCP available for extra catalog detail. The post-adjustment skill-analysis test completed with both deterministic tools. The early failure remains useful evidence that the turn budget handles an uncooperative specialist with a clear failed workflow rather than marking it complete.

## Known limitations

- `agent_explanation` is the persisted schema v2 workflow type used for both legacy explanations and coordinated chat; `workflow_purpose` distinguishes the records. A future schema migration could introduce a dedicated `agent_chat` type/state.
- The Supervisor and specialist outputs remain model-generated. Turn limits, specialist budget, deterministic tools, retrieval thresholds, and citation instructions bound errors but do not guarantee perfect routing or prose.
- The strict turn limit can still terminate a delegated task if the model repeats a tool call or fails to finish; the UI reports the saved failure state. MCP access is available to Skill Analyst for details beyond the validated profile context, and is not required for a basic comparison.
- Specialists share one Gemini API client and model. A request needing two specialists can be slower and consume more quota than the old single-agent chat; deterministic questions avoid this cost.
- The in-memory profile selector is not authentication. Public multi-user deployment still needs an identity and authorization design, persistent storage, and target-host validation.
- Live integration verifies the current local Gemini model/endpoint and local MiniLM/MCP services only; it is not evidence of deployed-host compatibility.

## Commands

```powershell
python -m pytest -v
python -m pip check
python -m streamlit run app.py
```
