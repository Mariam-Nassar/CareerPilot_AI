# Pathfinders UI redesign

## Brand and design system

Pathfinders is the user-facing product name. Its tagline is **Find your path. Build your future.** The product description is **AI-Powered Career Development Platform**. The reusable compass mark is in `assets/pathfinders_logo.svg`; `assets/favicon.svg` is the compact browser icon. The design uses an Emerald & Forest identity: light primary `#047857`, background `#F0FDF4`, white surface, text `#142D24`, muted text `#527365`, and border `#D1E5DB`; dark primary `#34D399`, background `#081C16`, surface `#142D24`, elevated surface `#1D3B30`, text `#F0FDF4`, muted text `#A7C4B5`, and border `#29483C`. Amber `#D97706` is the accent. Small CSS additions only theme supported Streamlit elements and include a narrow-screen media rule; there are no external frontend dependencies.

## Navigation and reusable UI

The sidebar groups the existing eight routes under Workspace, AI Assistant, Tracking, and Account. It shows the compass wordmark, selected career, local profile selector, and a clear reminder that local profile selection is not authentication. Category labels are encoded in the existing radio selector so the app keeps its compact render-function architecture and AppTest route coverage.

`ui/components.py` provides branded page headings, metric rows, skill chips, charts, structured recommendation rendering, and safe error display. Skill labels are HTML-escaped before rendering. Existing routes continue to call the same UI services and backend; no saved profile, roadmap, workflow, or conversation schema changed.

## Page layouts

- **Landing/onboarding:** Pathfinders hero, tagline, three supported career cards, workflow summary, existing-profile selection, and profile creation with a progress indicator. Profile creation uses the same validating SQLite service and does not call Gemini.
- **Dashboard:** Personalized career heading, four metrics, skill coverage and roadmap visuals, next-step recommendation fields, current profile summary, latest workflow, and quick actions.
- **Skill Analysis:** Coverage metrics, matched/missing skill chips, additional skills and curated requirements in a disclosure, deterministic roadmap action, and optional Gemini explanation.
- **My Roadmap:** Visible progress bar, next eligible step, compact step cards with expandable objectives, practice, prerequisites, resource links, and progress controls. Current-profile skills and completed roadmap steps remain distinct.
- **Learning Resources:** Existing filters and verified catalog data rendered as a two-column card grid. No ratings, cost, duration, or certification claims are added.
- **AI Career Advisor:** Pathfinders welcome, suggested prompts for empty history, persistent chat, and a compact execution disclosure for Supervisor, selected specialists, actual tools, status, retries, and trace notes.
- **My Progress:** Four metrics, a Streamlit progress bar that remains visible at zero, separate groups for current skills, completed/in-progress/remaining steps, acquired-skill confirmations, and curated-list coverage.
- **Workflow Monitor:** Chronological compact event cards replace the overlapping horizontal labels. The recent sequence is visible, older events remain available in an expander, and actual coordination detail, timestamps, errors, retry/resume/cancel behavior remain intact.
- **Profile Settings:** Existing compact edit/switch forms and typed `DELETE` confirmation are preserved.

## Citation preservation

`main._debug_hooks` captures only title, source name, and HTTPS URL metadata returned by the current `search_career_knowledge` tool call into ephemeral agent context. That context is cleared on each workflow retry and is not persisted as profile memory. `ui.services.preserve_verified_citations` keeps exact current-run links, strips unverified links from answers after a Knowledge Advisor run, and appends the retrieved source list if the Supervisor omits it. If no source was retrieved, generated links are removed. Without a Knowledge Advisor run, the answer is unchanged. This does not independently verify the contents or current availability of curated documents.

Regression tests cover exact verified links, omission repair, fabricated links/no-result handling, and non-RAG answers.

## Verification and responsive review

Automated AppTest covers all eight routes on temporary SQLite databases, onboarding, profile isolation, progress updates, zero-progress visibility, and workflow traces. Citation tests cover verified, omitted, fabricated, and non-RAG links. The final suite reports **100 passed, 1 skipped**; the skipped case is the existing opt-in live-agent test. `pip check`, targeted `py_compile`, and `git diff --check` passed. A local Streamlit run returned HTTP 200 from both `/` and `/_stcore/health` using a temporary database. Run:

```powershell
python -m pytest -v
streamlit run app.py
```

No browser automation runtime is installed in the current environment. AppTest verifies rendered app behavior but does not count as visual browser verification. After startup, manually inspect at a desktop width and a narrow mobile width (about 390 px): sidebar/category usability, card wrapping, chart readability, chat text wrapping, forms, zero-progress visibility, and timeline labels. Stop the local server after review.

## Limitations

The application remains a local educational project with local profile selection rather than authentication. CSS is intentionally limited and may need adjustment against a different Streamlit release or browser. The sidebar still uses Streamlit radio widgets, with category names in each item rather than a separate native multi-page section router. Retrieved sources are curated project content; metadata validation prevents invented links but does not establish that an external source remains live. Public deployment remains out of scope.
