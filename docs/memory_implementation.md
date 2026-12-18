# SQLite Memory and Learning Progress

## Scope

Pathfinders stores anonymous local profiles, completed chat text, structured roadmaps, and learner-reported progress in SQLite. The database is the source of truth for these user records. A separate SQLite vector table stores rebuildable RAG embeddings; it does not store profile information.

## Schema and privacy

`memory_store.py` owns the versioned SQLite schema (`PRAGMA user_version=2`) and persistence operations. The original six tables remain: `user_profiles`, `conversations`, `messages`, `roadmaps`, `roadmap_steps`, and `skill_progress`. Stage 3 adds `workflow_runs`, `workflow_checkpoints`, `workflow_transitions`, and nullable `roadmaps.workflow_id`. The v1-to-v2 migration runs transactionally and preserves existing rows. Foreign keys cascade when a profile is deleted. Career, experience, role, workflow/progress status, coverage, and uniqueness checks are enforced by SQLite. Every connection enables foreign keys, uses a busy timeout, and writes inside an explicit transaction with rollback on failure. Workflow details are in [state_management.md](state_management.md).

Profiles receive random UUID identifiers and contain only the target career, learner-entered skill labels, and experience level. The profile selector is a local convenience, not authentication. Do not enter real names, email addresses, API keys, or other personal data. The default DB path is `data/careerpilot_memory.sqlite3`; `CAREERPILOT_DB_PATH` can point elsewhere. Database files are ignored by Git. Deleting a profile requires typing `DELETE` and cascades through its local data.

Chat persistence stores completed user and assistant display text only. It does not store SDK tool-call IDs, tool payloads, hidden reasoning, credentials, or debug logs. A user turn is first marked pending; only a successful assistant response commits the turn as complete. Failed/interrupted turns are excluded from restored context. On restart, only complete user/assistant text messages are passed as model input, so a partial function-call sequence cannot be reconstructed. `CAREERPILOT_HISTORY_LIMIT` controls restored turns (default 8).

## Roadmaps and progress

The saved roadmap is produced by the same deterministic `analyze_skills`, `calculate_match`, and `generate_roadmap` functions used by the existing tools. The application stores structured coverage, matched and missing skills, ordered steps, priorities, catalog resources, objectives, activities, prerequisites, and status. It never parses model-generated Markdown. Roadmap viewing and progress updates do not call Gemini.

Progress statuses are `not_started`, `in_progress`, and `completed`. The summary percentage is the number of completed steps divided by the active roadmap's step count. Curated skill coverage is calculated separately by the deterministic skill tools. Completing a resource or marking a step complete does not claim competence. The learner must separately confirm that a skill was acquired before it is added to their profile and included in recalculated curated-list coverage. On roadmap refresh, statuses carry over by skill for steps that remain on the roadmap.

## Run

1. Configure `.env` from `.env.example`; keep credentials out of source control.
2. Install dependencies using `python -m pip install -r requirements.txt`.
3. Run `python main.py` for the terminal UI or `streamlit run app.py` for the local web UI, then create or select a local profile.
4. Use the selected interface to generate a roadmap, view it, update progress, and chat. Viewing saved data does not require the model API.

The menu includes profile creation/resumption, analysis, saved roadmap, progress, chat, profile update, profile switch, and confirmed deletion. Chat uses deterministic local routing only for numeric progress summaries and simple next-step questions. A next-step answer selects the first incomplete roadmap step whose prerequisites are satisfied by either current profile skills or completed roadmap steps; it returns the saved objective/resource and clearly distinguishes those two records. Broader learning questions continue through Gemini and RAG. Invalid selections are rejected and can be retried. Missing API configuration disables only AI chat/explanations; deterministic calculations and saved learning data remain available. Database lock or storage errors surface as bounded local-memory messages; writes roll back rather than partially saving a roadmap or turn.

## Tests

`tests/test_memory_store.py` uses temporary DBs to cover schema versioning, SQL constraints, profile isolation and cascade deletion, message history limits and subprocess restart, interrupted-turn filtering, structured roadmap persistence, progress confirmation and refresh, invalid states, transaction rollback, locked-database handling, credential redaction, next-step routing, empty/completed roadmaps, and chat integration with restored text context. Run the full suite with `python -m pytest`.

## Limitations

The profile ID is not a login and offers no identity assurance. This local SQLite design is appropriate for a single-user course demo, not concurrent public multi-user hosting. A cloud deployment would need authenticated isolation, secret management, persistent storage, and a backup/retention policy. Progress is self-reported and is not a measure of skill mastery.
