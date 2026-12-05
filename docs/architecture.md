# CareerPilot AI Architecture

## System architecture

```mermaid
flowchart TD
  User[User in terminal] --> Main[main.py profile and chat loop]
  Main --> Agent[Single CareerPilot Agent]
  Agent --> MCP[Filesystem MCP stdio server]
  MCP --> CareerJSON[(data/careers.json read-only)]
  Agent --> Compare[analyze_skills Python tool]
  Agent --> Match[calculate_match Python tool]
  Agent --> Roadmap[generate_roadmap Python tool]
  Agent --> Resources[recommend_resources Python tool]
  Roadmap --> ResourcesJSON[(data/resources.json)]
  Resources --> ResourcesJSON
  Agent --> Main --> User
```

## Agent workflow

1. The terminal validates one supported career and experience level, then collects current skills.
2. The agent retrieves `data/careers.json` through the Filesystem MCP read tools.
3. `analyze_skills` normalizes skills and identifies matched, missing, and additional skills.
4. `calculate_match` computes matched required skills divided by required skills times 100.
5. `generate_roadmap` orders missing skills by prerequisite and priority and attaches a known resource when available.
6. The agent explains the results and accepts follow-up questions during the same session.

## Tools and boundaries

The four custom Python tools are local deterministic functions exposed with the Agents SDK `function_tool` decorator. They validate their inputs and return structured dictionaries serialized for function calling. The percentage is coverage of a curated list, not a hiring or ability score. `recommend_resources` only returns entries present in `resources.json`.

The Filesystem MCP server is a distinct external stdio process. It is passed only the project `data/` directory, starts in `--read-only` mode, and the SDK filter further exposes only `read_file`, `read_text_file`, and `list_directory`. Tool names are filtered to those supplied by the installed package; if a package version lacks a listed tool, the live connection should expose that mismatch rather than inventing retrieved content.

## Data flow

Career definitions include descriptions, required skills, categories, priority, prerequisites, and learning order. The agent reads that data from the filesystem MCP server. Python tools read the resource catalog locally. The API receives the prompt and tool results; the local app holds no persistent conversation store. `.env` provides API configuration and is excluded from Git.

## Future extension points

Career and resource access is separated from terminal interaction and analysis. A later phase can replace JSON lookup with ChromaDB retrieval, add SQLite-backed conversation state, and provide a Streamlit front end. None of those components is part of Phase 2.
