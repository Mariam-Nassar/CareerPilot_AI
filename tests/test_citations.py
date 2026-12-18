"""Regression checks for preserving only current-run retrieved source links."""

from agent import CareerPilotAgentContext
from ui.services import preserve_verified_citations


def _context(sources, used=True):
    return CareerPilotAgentContext(
        profile_id="profile-test", target_career="AI Engineer", current_skills=[],
        experience_level="beginner", saved_roadmap=None, learning_progress={},
        recent_history=[], workflow_context={}, retrieved_sources=sources,
        knowledge_advisor_used=used,
    )


def test_verified_retrieved_citation_is_preserved():
    source = {"title": "Git Before Docker", "source_name": "Pathfinders Guide",
              "source_url": "https://example.org/git-docker"}
    answer = "Start with Git [Git Before Docker](https://example.org/git-docker)."
    result = preserve_verified_citations(answer, _context([source]))
    assert "[Git Before Docker](https://example.org/git-docker)" in result
    assert "— Pathfinders Guide" in result


def test_source_is_appended_when_supervisor_omits_citation():
    source = {"title": "Statistics Foundations", "source_name": "Pathfinders Guide",
              "source_url": "https://example.org/statistics"}
    result = preserve_verified_citations("Begin with descriptive statistics.", _context([source]))
    assert "Retrieved sources" in result
    assert "[Statistics Foundations](https://example.org/statistics)" in result


def test_source_attribution_block_is_stable_for_frontend_even_with_inline_link():
    source = {"title": "Learning Sequence", "source_name": "Pathfinders Guide",
              "source_url": "https://example.org/sequence"}
    result = preserve_verified_citations(
        "Start with foundations [Learning Sequence](https://example.org/sequence).",
        _context([source]))
    assert "- [Learning Sequence](https://example.org/sequence) — Pathfinders Guide" in result


def test_fabricated_citation_is_removed_and_no_result_is_not_cited():
    context = _context([], used=True)
    result = preserve_verified_citations(
        "No source found. [Claim](https://fake.example/cite)", context)
    assert "https://fake.example/cite" not in result
    assert "Claim" in result
    assert "Retrieved sources" not in result


def test_no_rag_run_does_not_change_answer():
    answer = "See [catalog](https://example.org/catalog)."
    assert preserve_verified_citations(answer, _context([], used=False)) == answer
