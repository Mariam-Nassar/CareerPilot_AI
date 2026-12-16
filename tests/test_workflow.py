"""State-machine, checkpoint, retry, and integration tests on temporary databases."""

import asyncio
import sqlite3

import pytest

import workflow as workflow_module
from config import get_career
from memory_store import MemoryStore, RecordNotFound
from workflow import (
    InvalidTransition,
    StaleCheckpoint,
    WorkflowContext,
    WorkflowError,
    WorkflowService,
    WorkflowState,
    WorkflowStateMachine,
    is_recoverable_error,
    retry_delay,
)


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "workflow.sqlite3"


@pytest.fixture
def store(db_path):
    return MemoryStore(db_path)


def new_profile(store, career="AI Engineer", skills=None, experience="Beginner"):
    return store.create_profile(career, skills or [], experience)


@pytest.mark.parametrize(
    "career,skills,level,coverage,steps",
    [
        ("AI Engineer", ["Python", "SQL"], "Intermediate", 12.5, 7),
        ("Data Scientist", ["Python", "Pandas", "SQL"], "Beginner", 42.9, 4),
        ("Data Analyst", ["Excel", "SQL", "Power BI"], "Advanced", 42.9, 4),
    ],
)
def test_deterministic_workflow_for_each_career(store, career, skills, level, coverage, steps):
    profile = store.create_profile(career, skills, level)
    result = WorkflowService(store, backoff_seconds=0).start_analysis(profile["profile_id"])
    assert result.run_status == "completed"
    assert result.context.state == WorkflowState.COMPLETED
    assert result.context.skill_coverage["match_percentage"] == coverage
    assert len(result.context.missing_skills) == steps
    assert len(result.context.roadmap["steps"]) == steps
    assert result.context.roadmap_id
    assert result.context.results_validated is True
    assert result.context.completed_at
    assert result.context.executed_tools == [
        "analyze_skills", "calculate_match", "generate_roadmap",
        "recommend_resources", "sqlite.save_roadmap",
    ]
    saved = store.get_roadmap(profile["profile_id"])
    assert saved["roadmap_id"] == result.context.roadmap_id
    assert saved["coverage_percent"] == coverage
    service = WorkflowService(store, backoff_seconds=0)
    exposed = service.validated_results(profile["profile_id"], result.context.workflow_id)
    assert exposed["roadmap_id"] == saved["roadmap_id"]
    assert service.status(profile["profile_id"], result.context.workflow_id)["remaining_stages"] == []


def test_state_machine_rejects_invalid_and_missing_result_transitions(store):
    profile = new_profile(store)
    context = WorkflowService._context_for(profile, "career_analysis")
    machine = WorkflowStateMachine()
    with pytest.raises(InvalidTransition):
        machine.transition(context, WorkflowState.COMPLETED)
    context = machine.transition(context, WorkflowState.VALIDATING_PROFILE)
    context = machine.transition(context, WorkflowState.LOADING_MEMORY)
    context = machine.transition(context, WorkflowState.LOADING_CAREER_DATA)
    context = machine.transition(context, WorkflowState.ANALYZING_SKILLS)
    with pytest.raises(WorkflowError, match="Skill analysis"):
        machine.transition(context, WorkflowState.CALCULATING_COVERAGE)
    with pytest.raises(InvalidTransition):
        machine.transition(context, WorkflowState.SAVING_RESULTS)


def test_version_one_migration_preserves_existing_profile_roadmap_and_progress(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    legacy_store = MemoryStore(path)
    profile = new_profile(legacy_store, skills=["Python"])
    career = get_career("AI Engineer")
    from tools import analyze_skills, calculate_match, generate_roadmap
    analysis = analyze_skills(profile["current_skills"], career["required_skills"])
    coverage = calculate_match(analysis["matched_skills"], analysis["total_required_skills"])
    roadmap = generate_roadmap(analysis["missing_skills"], "beginner", career["skill_priorities"], career["skill_prerequisites"])
    roadmap_id = legacy_store.save_roadmap(profile["profile_id"], "AI Engineer", "beginner",
                                            coverage["match_percentage"], analysis["matched_skills"],
                                            analysis["missing_skills"], roadmap)
    skill = legacy_store.get_roadmap(profile["profile_id"])["steps"][0]["skill"]
    legacy_store.update_progress(profile["profile_id"], skill, "in_progress")

    # Recreate the v1 shape on a temporary copy to exercise the additive migration.
    db = sqlite3.connect(path)
    db.execute("DROP INDEX idx_roadmaps_workflow")
    db.execute("ALTER TABLE roadmaps DROP COLUMN workflow_id")
    for table in ("workflow_transitions", "workflow_checkpoints", "workflow_runs"):
        db.execute(f"DROP TABLE {table}")
    db.execute("PRAGMA user_version=1")
    db.commit()
    db.close()

    migrated = MemoryStore(path)
    with sqlite3.connect(path) as check:
        assert check.execute("PRAGMA user_version").fetchone()[0] == 2
        assert {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type='table'")} >= {
            "workflow_runs", "workflow_checkpoints", "workflow_transitions", "roadmaps"
        }
    assert migrated.get_profile(profile["profile_id"])["current_skills"] == ["Python"]
    saved = migrated.get_roadmap(profile["profile_id"])
    assert saved["roadmap_id"] == roadmap_id
    assert next(step for step in saved["steps"] if step["skill"] == skill)["status"] == "in_progress"


def test_interrupted_stage_resumes_after_process_restart_without_duplicate_roadmap(store, db_path, monkeypatch):
    profile = new_profile(store, skills=["Python", "SQL"])
    service = WorkflowService(store, backoff_seconds=0)
    original = workflow_module.calculate_match

    def interrupt(*args, **kwargs):
        raise SystemExit("controlled process interruption")

    monkeypatch.setattr(workflow_module, "calculate_match", interrupt)
    with pytest.raises(SystemExit):
        service.start_analysis(profile["profile_id"])
    interrupted = store.list_workflows(profile["profile_id"], interrupted_only=True)[0]
    assert interrupted["current_state"] == WorkflowState.CALCULATING_COVERAGE.value
    monkeypatch.setattr(workflow_module, "calculate_match", original)

    restarted_store = MemoryStore(db_path)
    resumed = WorkflowService(restarted_store, backoff_seconds=0).resume(profile["profile_id"], interrupted["workflow_id"])
    assert resumed.run_status == "completed"
    assert resumed.context.completed_stages[:3] == ["profile_validation", "profile_memory_loaded", "career_catalog_loaded"]
    assert len(restarted_store.list_workflows(profile["profile_id"])) == 1
    assert len([r for r in (restarted_store.get_roadmap(profile["profile_id"]),) if r]) == 1


def test_crash_after_roadmap_save_resumes_idempotently(store, db_path, monkeypatch):
    profile = new_profile(store)
    service = WorkflowService(store, backoff_seconds=0)
    original_transition = store.transition_workflow
    crashed = {"done": False}

    def crash_before_complete(profile_id, workflow_id, expected_state, context, **kwargs):
        if expected_state == WorkflowState.SAVING_RESULTS.value and context["state"] == WorkflowState.COMPLETED.value and not crashed["done"]:
            crashed["done"] = True
            raise SystemExit("simulated crash after idempotent roadmap insert")
        return original_transition(profile_id, workflow_id, expected_state, context, **kwargs)

    monkeypatch.setattr(store, "transition_workflow", crash_before_complete)
    with pytest.raises(SystemExit):
        service.start_analysis(profile["profile_id"])
    assert store.get_workflow(profile["profile_id"], store.list_workflows(profile["profile_id"])[0]["workflow_id"])["current_state"] == WorkflowState.SAVING_RESULTS.value
    assert store.get_roadmap(profile["profile_id"]) is not None
    monkeypatch.setattr(store, "transition_workflow", original_transition)

    workflow_id = store.list_workflows(profile["profile_id"])[0]["workflow_id"]
    result = WorkflowService(MemoryStore(db_path), backoff_seconds=0).resume(profile["profile_id"], workflow_id)
    assert result.run_status == "completed"
    with sqlite3.connect(db_path) as check:
        assert check.execute("SELECT COUNT(*) FROM roadmaps WHERE profile_id=?", (profile["profile_id"],)).fetchone()[0] == 1


def test_stale_checkpoint_fails_without_replacing_prior_roadmap(store, monkeypatch):
    profile = new_profile(store, skills=["Python"])
    service = WorkflowService(store, backoff_seconds=0)
    prior_id = service.start_analysis(profile["profile_id"]).context.roadmap_id
    original = workflow_module.calculate_match
    monkeypatch.setattr(workflow_module, "calculate_match", lambda *args, **kwargs: (_ for _ in ()).throw(SystemExit()))
    with pytest.raises(SystemExit):
        service.start_analysis(profile["profile_id"])
    interrupted = store.list_workflows(profile["profile_id"], interrupted_only=True)[0]
    store.update_profile(profile["profile_id"], skills=["Python", "Git"])
    monkeypatch.setattr(workflow_module, "calculate_match", original)
    stale = service.resume(profile["profile_id"], interrupted["workflow_id"])
    assert stale.run_status == "failed"
    assert stale.context.state == WorkflowState.FAILED
    assert store.get_roadmap(profile["profile_id"])["roadmap_id"] == prior_id


def test_recoverable_error_uses_bounded_retry_and_records_events(store, monkeypatch):
    profile = new_profile(store)
    original = workflow_module.calculate_match
    calls = {"count": 0}
    delays = []

    def once(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise TimeoutError("private transient details")
        return original(*args, **kwargs)

    monkeypatch.setattr(workflow_module, "calculate_match", once)
    result = WorkflowService(store, max_retries=1, backoff_seconds=0.1, sleeper=delays.append).start_analysis(profile["profile_id"])
    assert result.run_status == "completed"
    assert calls["count"] == 2
    assert result.context.retry_count == 1
    assert delays == [0.1]
    events = store.list_workflow_transitions(profile["profile_id"], result.context.workflow_id)
    assert any(event["event"] == "recoverable_error" for event in events)
    assert any(event["event"] == "bounded_retry_started" for event in events)
    assert all("private transient details" not in str(event) for event in events)


def test_retry_exhaustion_stays_resumable_and_permanent_errors_fail(store, monkeypatch):
    profile = new_profile(store)
    original = workflow_module.calculate_match
    monkeypatch.setattr(workflow_module, "calculate_match", lambda *args, **kwargs: (_ for _ in ()).throw(TimeoutError("hidden")))
    service = WorkflowService(store, max_retries=1, backoff_seconds=0)
    pending = service.start_analysis(profile["profile_id"])
    assert pending.run_status == "retry_pending"
    assert pending.context.state == WorkflowState.RETRY_PENDING
    assert pending.context.retry_count == 1
    monkeypatch.setattr(workflow_module, "calculate_match", original)
    resumed = service.resume(profile["profile_id"], pending.context.workflow_id)
    assert resumed.run_status == "completed"

    prior_id = resumed.context.roadmap_id
    monkeypatch.setattr(workflow_module, "analyze_skills", lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("unsafe raw details")))
    failed = service.start_analysis(profile["profile_id"])
    assert failed.run_status == "failed"
    assert failed.context.state == WorkflowState.FAILED
    assert "unsafe raw details" not in (failed.context.error_message or "")
    assert store.get_roadmap(profile["profile_id"])["roadmap_id"] == prior_id


def test_cancel_and_terminal_state_rules(store):
    profile = new_profile(store)
    service = WorkflowService(store, backoff_seconds=0)
    context = service._context_for(profile, "career_analysis")
    service._create(context)
    cancelled = service.cancel(profile["profile_id"], context.workflow_id)
    assert cancelled.context.state == WorkflowState.CANCELLED
    assert service.status(profile["profile_id"], context.workflow_id)["status"] == "cancelled"
    with pytest.raises(WorkflowError, match="terminal|unfinished"):
        service.cancel(profile["profile_id"], context.workflow_id)


def test_keyboard_interrupt_cancels_at_stage_boundary_and_preserves_prior_roadmap(store, monkeypatch):
    profile = new_profile(store)
    service = WorkflowService(store, backoff_seconds=0)
    prior_id = service.start_analysis(profile["profile_id"]).context.roadmap_id
    original = workflow_module.calculate_match
    monkeypatch.setattr(workflow_module, "calculate_match", lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt()))
    cancelled = service.start_analysis(profile["profile_id"])
    assert cancelled.run_status == "cancelled"
    assert cancelled.context.state == WorkflowState.CANCELLED
    monkeypatch.setattr(workflow_module, "calculate_match", original)
    assert store.get_roadmap(profile["profile_id"])["roadmap_id"] == prior_id


def test_interrupted_agent_explanation_resumes_as_a_fresh_agent_run(store, db_path):
    profile = new_profile(store)
    service = WorkflowService(store, max_retries=0, backoff_seconds=0)
    analysis = service.start_analysis(profile["profile_id"])

    async def interrupt(context, on_tool):
        on_tool("read_text_file")
        raise SystemExit("simulated restart during agent call")

    with pytest.raises(SystemExit):
        asyncio.run(service.run_agent_explanation(profile["profile_id"], analysis.context.workflow_id, interrupt))
    interrupted = next(row for row in store.list_workflows(profile["profile_id"], interrupted_only=True)
                       if row["workflow_type"] == "agent_explanation")
    assert interrupted["current_state"] == WorkflowState.GENERATING_AGENT_EXPLANATION.value

    restarted_service = WorkflowService(MemoryStore(db_path), max_retries=0, backoff_seconds=0)
    calls = []

    async def fresh_run(context, on_tool):
        calls.append("fresh-run")
        on_tool("analyze_skills_tool")
        return "A new safe model response"

    resumed = asyncio.run(restarted_service.resume_agent_explanation(
        profile["profile_id"], interrupted["workflow_id"], fresh_run))
    assert resumed.run_status == "completed"
    assert resumed.agent_output == "A new safe model response"
    assert calls == ["fresh-run"]
    assert "analyze_skills_tool" in resumed.context.executed_tools
    assert store.get_roadmap(profile["profile_id"])["roadmap_id"] == analysis.context.roadmap_id


def test_workflow_records_are_profile_scoped(store):
    first = new_profile(store)
    second = new_profile(store, career="Data Analyst")
    run = WorkflowService(store, backoff_seconds=0).start_analysis(first["profile_id"])
    with pytest.raises(RecordNotFound):
        store.get_workflow(second["profile_id"], run.context.workflow_id)


@pytest.mark.parametrize(
    "error,expected",
    [
        (TimeoutError(), True),
        (ConnectionError(), True),
        (type("RateLimitError", (Exception,), {"status_code": 429})(), True),
        (type("InternalServerError", (Exception,), {"status_code": 503})(), True),
        (type("MCPConnectionError", (Exception,), {})(), True),
        (type("MaxTurnsExceeded", (Exception,), {})(), False),
        (RuntimeError("Career knowledge search failed: local index unavailable"), True),
        (type("AuthenticationError", (Exception,), {"status_code": 401})(), False),
        (ValueError("invalid input"), False),
    ],
)
def test_error_classification(error, expected):
    assert is_recoverable_error(error) is expected


def test_provider_retry_after_is_respected_with_safe_fallback():
    rate_limit = type("RateLimitError", (Exception,), {
        "retry_after": 1.5, "status_code": 429,
    })()
    assert retry_delay(rate_limit, 1, 0.2) == 1.5
    assert retry_delay(TimeoutError(), 3, 0.2) == 0.8


def test_optional_agent_failure_preserves_saved_roadmap_and_records_tools(store):
    profile = new_profile(store)
    service = WorkflowService(store, max_retries=0, backoff_seconds=0)
    analysis = service.start_analysis(profile["profile_id"])
    roadmap_id = analysis.context.roadmap_id

    async def successful_executor(context, on_tool):
        on_tool("read_text_file")
        on_tool("analyze_skills_tool")
        return "Visible explanation"

    explained = asyncio.run(service.run_agent_explanation(profile["profile_id"], analysis.context.workflow_id,
                                                           successful_executor))
    assert explained.run_status == "completed"
    assert explained.agent_output == "Visible explanation"
    assert explained.context.executed_tools == ["read_text_file", "analyze_skills_tool"]
    assert store.get_roadmap(profile["profile_id"])["roadmap_id"] == roadmap_id

    async def failed_executor(context, on_tool):
        raise type("AuthenticationError", (Exception,), {"status_code": 401})("secret auth details")

    failed = asyncio.run(service.run_agent_explanation(profile["profile_id"], analysis.context.workflow_id,
                                                        failed_executor))
    assert failed.run_status == "failed"
    assert store.get_roadmap(profile["profile_id"])["roadmap_id"] == roadmap_id
