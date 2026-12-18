"""Typed, persistent state machine for deterministic analysis and optional Gemini explanation."""

from __future__ import annotations

import asyncio
import email.utils
import hashlib
import json
import logging
import math
import time
import uuid
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Awaitable, Callable

from config import (CAREERPILOT_WORKFLOW_BACKOFF_SECONDS,
                    CAREERPILOT_WORKFLOW_MAX_RETRIES, get_career)
from memory_store import MemoryStore, RecordNotFound, StorageUnavailable
from tools import analyze_skills, calculate_match, generate_roadmap, normalize_skill, recommend_resources

logger = logging.getLogger("careerpilot.workflow")


class WorkflowState(str, Enum):
    INITIALIZED = "INITIALIZED"
    VALIDATING_PROFILE = "VALIDATING_PROFILE"
    LOADING_MEMORY = "LOADING_MEMORY"
    LOADING_CAREER_DATA = "LOADING_CAREER_DATA"
    ANALYZING_SKILLS = "ANALYZING_SKILLS"
    CALCULATING_COVERAGE = "CALCULATING_COVERAGE"
    GENERATING_ROADMAP = "GENERATING_ROADMAP"
    RECOMMENDING_RESOURCES = "RECOMMENDING_RESOURCES"
    VALIDATING_RESULTS = "VALIDATING_RESULTS"
    SAVING_RESULTS = "SAVING_RESULTS"
    GENERATING_AGENT_EXPLANATION = "GENERATING_AGENT_EXPLANATION"
    RETRY_PENDING = "RETRY_PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_STATES = {WorkflowState.COMPLETED, WorkflowState.FAILED, WorkflowState.CANCELLED}
ACTIVE_STATES = set(WorkflowState) - TERMINAL_STATES - {WorkflowState.RETRY_PENDING}


class WorkflowError(Exception):
    """Safe workflow failure with retry classification."""

    def __init__(self, message: str, *, recoverable: bool = False):
        super().__init__(message)
        self.recoverable = recoverable


class InvalidTransition(WorkflowError):
    pass


class StaleCheckpoint(WorkflowError):
    pass


class WorkflowCancelled(WorkflowError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def profile_fingerprint(profile: dict[str, Any]) -> str:
    canonical = {
        "target_career": profile["target_career"],
        "current_skills": [normalize_skill(skill) for skill in profile["current_skills"]],
        "experience_level": profile["experience_level"],
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode("utf-8")).hexdigest()


@dataclass
class WorkflowContext:
    workflow_id: str
    profile_id: str
    workflow_type: str
    target_career: str
    current_skills: list[str]
    experience_level: str
    profile_fingerprint: str
    state: WorkflowState = WorkflowState.INITIALIZED
    completed_stages: list[str] = field(default_factory=list)
    required_skills: list[str] = field(default_factory=list)
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    skill_coverage: dict[str, Any] | None = None
    roadmap: dict[str, Any] | None = None
    recommended_resources: list[dict[str, Any]] = field(default_factory=list)
    roadmap_id: str | None = None
    results_validated: bool = False
    executed_tools: list[str] = field(default_factory=list)
    retry_count: int = 0
    retry_state: WorkflowState | None = None
    error_type: str | None = None
    error_message: str | None = None
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    completed_at: str | None = None
    parent_workflow_id: str | None = None
    workflow_purpose: str | None = None
    conversation_id: str | None = None
    user_message_id: int | None = None
    execution_events: list[dict[str, Any]] = field(default_factory=list)
    context_schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["state"] = self.state.value
        value["retry_state"] = self.retry_state.value if self.retry_state else None
        return value

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "WorkflowContext":
        data = dict(value)
        data["state"] = WorkflowState(data["state"])
        data["retry_state"] = WorkflowState(data["retry_state"]) if data.get("retry_state") else None
        return cls(**data)


@dataclass(frozen=True)
class WorkflowResult:
    context: WorkflowContext
    run_status: str
    agent_output: str | None = None


class WorkflowStateMachine:
    """Central transition guard and state-entry invariant checks."""

    _next = {
        WorkflowState.INITIALIZED: {WorkflowState.VALIDATING_PROFILE},
        WorkflowState.VALIDATING_PROFILE: {WorkflowState.LOADING_MEMORY},
        WorkflowState.LOADING_MEMORY: {WorkflowState.LOADING_CAREER_DATA, WorkflowState.GENERATING_AGENT_EXPLANATION},
        WorkflowState.LOADING_CAREER_DATA: {WorkflowState.ANALYZING_SKILLS},
        WorkflowState.ANALYZING_SKILLS: {WorkflowState.CALCULATING_COVERAGE},
        WorkflowState.CALCULATING_COVERAGE: {WorkflowState.GENERATING_ROADMAP},
        WorkflowState.GENERATING_ROADMAP: {WorkflowState.RECOMMENDING_RESOURCES},
        WorkflowState.RECOMMENDING_RESOURCES: {WorkflowState.VALIDATING_RESULTS},
        WorkflowState.VALIDATING_RESULTS: {WorkflowState.SAVING_RESULTS},
        WorkflowState.SAVING_RESULTS: {WorkflowState.COMPLETED},
        WorkflowState.GENERATING_AGENT_EXPLANATION: {WorkflowState.COMPLETED},
    }

    def transition(self, context: WorkflowContext, target: WorkflowState) -> WorkflowContext:
        allowed = set(self._next.get(context.state, set()))
        if context.state not in TERMINAL_STATES and context.state != WorkflowState.RETRY_PENDING:
            allowed.update({WorkflowState.RETRY_PENDING, WorkflowState.FAILED, WorkflowState.CANCELLED})
        if context.state == WorkflowState.RETRY_PENDING:
            if context.retry_state:
                allowed.add(context.retry_state)
            allowed.update({WorkflowState.FAILED, WorkflowState.CANCELLED})
        if target not in allowed:
            raise InvalidTransition(f"Transition {context.state.value} -> {target.value} is not allowed.")
        if target == WorkflowState.CALCULATING_COVERAGE and "skill_analysis" not in context.completed_stages:
            raise WorkflowError("Skill analysis must complete before calculating coverage.")
        if target == WorkflowState.GENERATING_ROADMAP and context.skill_coverage is None:
            raise WorkflowError("Coverage must be calculated before roadmap generation.")
        if target == WorkflowState.VALIDATING_RESULTS and context.roadmap is None:
            raise WorkflowError("A structured roadmap is required before validation.")
        if target == WorkflowState.SAVING_RESULTS and not context.results_validated:
            raise WorkflowError("Results must pass validation before saving.")
        if target == WorkflowState.COMPLETED:
            if context.workflow_type == "career_analysis" and not context.roadmap_id:
                raise WorkflowError("A career analysis cannot complete before its roadmap is saved.")
            if context.workflow_type == "agent_explanation" and "agent_explanation" not in context.completed_stages:
                raise WorkflowError("The agent explanation must finish before its workflow completes.")
        updated = replace(context, state=target, updated_at=utc_now())
        if context.state == WorkflowState.RETRY_PENDING and target == context.retry_state:
            updated.retry_state = None
            updated.error_type = None
            updated.error_message = None
        if target == WorkflowState.COMPLETED:
            updated.completed_at = updated.updated_at
        return updated


def is_recoverable_error(exc: BaseException) -> bool:
    """Classify transient infrastructure errors without exposing provider messages."""
    name = type(exc).__name__.casefold()
    status = getattr(exc, "status_code", None)
    if name in {"authenticationerror", "permissiondeniederror", "badrequesterror", "maxturnsexceeded"}:
        return False
    if status in {401, 403, 400, 404}:
        return False
    if isinstance(exc, (StorageUnavailable, TimeoutError, ConnectionError, asyncio.TimeoutError)):
        return True
    if status == 429 or (isinstance(status, int) and status >= 500):
        return True
    if isinstance(exc, RuntimeError) and "career knowledge search failed" in str(exc).casefold():
        return True
    if name in {"ratelimiterror", "apitimeouterror", "apiconnectionerror", "internalservererror"} or name.startswith("mcp"):
        return True
    return False


def retry_delay(exc: BaseException, attempt: int, base_seconds: float) -> float:
    """Honor a bounded provider Retry-After value; otherwise use exponential backoff."""
    retry_after = getattr(exc, "retry_after", None)
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if retry_after is None and headers is not None:
        retry_after = headers.get("retry-after")
    if retry_after is not None:
        try:
            seconds = float(retry_after)
        except (TypeError, ValueError):
            try:
                retry_at = email.utils.parsedate_to_datetime(str(retry_after))
                seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                seconds = -1
        if math.isfinite(seconds) and seconds >= 0:
            return min(seconds, 60.0)
    return min(max(0.0, base_seconds) * (2 ** max(0, attempt - 1)), 60.0)


class WorkflowService:
    """Checkpointed deterministic analysis plus an isolated optional agent run."""

    def __init__(self, store: MemoryStore, *, max_retries: int | None = None,
                 backoff_seconds: float | None = None,
                 sleeper: Callable[[float], Any] = time.sleep,
                 progress_callback: Callable[[WorkflowContext], None] | None = None):
        self.store = store
        retries = CAREERPILOT_WORKFLOW_MAX_RETRIES if max_retries is None else max_retries
        backoff = CAREERPILOT_WORKFLOW_BACKOFF_SECONDS if backoff_seconds is None else backoff_seconds
        self.max_retries = max(0, retries)
        self.backoff_seconds = max(0.0, backoff)
        self.sleeper = sleeper
        self.progress_callback = progress_callback
        self.machine = WorkflowStateMachine()

    @staticmethod
    def _context_for(profile: dict[str, Any], workflow_type: str,
                     parent_workflow_id: str | None = None) -> WorkflowContext:
        return WorkflowContext(
            workflow_id=str(uuid.uuid4()), profile_id=profile["profile_id"],
            workflow_type=workflow_type, target_career=profile["target_career"],
            current_skills=list(profile["current_skills"]), experience_level=profile["experience_level"],
            profile_fingerprint=profile_fingerprint(profile), parent_workflow_id=parent_workflow_id,
        )

    def _create(self, context: WorkflowContext) -> None:
        self.store.create_workflow(context.profile_id, context.workflow_id, context.workflow_type,
                                   context.target_career, context.profile_fingerprint, context.to_dict())
        self._notify_progress(context)
        logger.info("workflow=%s type=%s state=%s status=running", context.workflow_id,
                    context.workflow_type, context.state.value)

    def _move(self, context: WorkflowContext, target: WorkflowState, *, event: str = "state_transition",
              status: str = "running", error_type: str | None = None,
              error_message: str | None = None) -> WorkflowContext:
        updated = self.machine.transition(context, target)
        self.store.transition_workflow(
            context.profile_id, context.workflow_id, context.state.value, updated.to_dict(),
            run_status=status, event=event, retry_count=updated.retry_count,
            error_type=error_type, error_message=error_message,
            details={"workflow_type": context.workflow_type},
        )
        logger.info("workflow=%s type=%s transition=%s->%s", context.workflow_id,
                    context.workflow_type, context.state.value, target.value)
        self._notify_progress(updated)
        return updated

    def _notify_progress(self, context: WorkflowContext) -> None:
        if not self.progress_callback:
            return
        try:
            self.progress_callback(context)
        except Exception:
            logger.warning("workflow=%s progress_callback_failed", context.workflow_id)

    def _load_context(self, profile_id: str, workflow_id: str) -> tuple[WorkflowContext, str]:
        run = self.store.get_workflow(profile_id, workflow_id)
        return WorkflowContext.from_dict(run["context"]), str(run["run_status"])

    def status(self, profile_id: str, workflow_id: str) -> dict[str, Any]:
        run = self.store.get_workflow(profile_id, workflow_id)
        context = WorkflowContext.from_dict(run["context"])
        if context.workflow_type == "career_analysis":
            sequence = [state.value for state in (
                WorkflowState.INITIALIZED, WorkflowState.VALIDATING_PROFILE,
                WorkflowState.LOADING_MEMORY, WorkflowState.LOADING_CAREER_DATA,
                WorkflowState.ANALYZING_SKILLS, WorkflowState.CALCULATING_COVERAGE,
                WorkflowState.GENERATING_ROADMAP, WorkflowState.RECOMMENDING_RESOURCES,
                WorkflowState.VALIDATING_RESULTS, WorkflowState.SAVING_RESULTS,
                WorkflowState.COMPLETED,
            )]
        else:
            sequence = [state.value for state in (
                WorkflowState.INITIALIZED, WorkflowState.VALIDATING_PROFILE,
                WorkflowState.LOADING_MEMORY, WorkflowState.GENERATING_AGENT_EXPLANATION,
                WorkflowState.COMPLETED,
            )]
        state = context.retry_state.value if context.state == WorkflowState.RETRY_PENDING and context.retry_state else context.state.value
        position = sequence.index(state) if state in sequence else len(sequence)
        remaining = [] if context.state in TERMINAL_STATES else sequence[position:]
        return {
            "workflow_id": run["workflow_id"], "workflow_type": run["workflow_type"],
            "state": run["current_state"], "status": run["run_status"],
            "completed_stages": run["context"].get("completed_stages", []),
            "remaining_stages": remaining,
            "retry_count": run["retry_count"], "error_type": run["error_type"],
            "error_message": run["error_message"], "created_at": run["created_at"],
            "updated_at": run["updated_at"], "completed_at": run["completed_at"],
        }

    def validated_results(self, profile_id: str, workflow_id: str) -> dict[str, Any]:
        """Return structured results only after a successful deterministic completion."""
        run = self.store.get_workflow(profile_id, workflow_id)
        context = WorkflowContext.from_dict(run["context"])
        if (run["run_status"] != "completed" or context.workflow_type != "career_analysis"
                or not context.results_validated or not context.roadmap_id):
            raise WorkflowError("Validated career results are not available for this workflow.")
        return {
            "workflow_id": context.workflow_id, "profile_id": context.profile_id,
            "target_career": context.target_career, "current_skills": list(context.current_skills),
            "experience_level": context.experience_level, "matched_skills": list(context.matched_skills),
            "missing_skills": list(context.missing_skills), "skill_coverage": dict(context.skill_coverage or {}),
            "roadmap": dict(context.roadmap or {}), "roadmap_id": context.roadmap_id,
        }

    def _verify_fresh_profile(self, context: WorkflowContext) -> dict[str, Any]:
        profile = self.store.get_profile(context.profile_id)
        if profile_fingerprint(profile) != context.profile_fingerprint:
            raise StaleCheckpoint("Profile values changed after this workflow checkpoint. Start a new analysis.")
        return profile

    def start_analysis(self, profile_id: str) -> WorkflowResult:
        profile = self.store.get_profile(profile_id)
        context = self._context_for(profile, "career_analysis")
        self._create(context)
        return self._drive(context)

    def resume(self, profile_id: str, workflow_id: str) -> WorkflowResult:
        context, run_status = self._load_context(profile_id, workflow_id)
        if context.workflow_type != "career_analysis":
            raise WorkflowError("This workflow type cannot be resumed as a deterministic analysis.")
        if run_status in {"completed", "failed", "cancelled"}:
            raise WorkflowError("This workflow is terminal and cannot be resumed.")
        try:
            self._verify_fresh_profile(context)
        except StaleCheckpoint as exc:
            self._fail(context, exc)
            return WorkflowResult(self._load_context(profile_id, workflow_id)[0], "failed")
        if context.state == WorkflowState.RETRY_PENDING:
            if not context.retry_state:
                raise WorkflowError("The retry checkpoint is missing its safe resume state.")
            context = self._move(context, context.retry_state, event="resume_retry")
        logger.info("workflow=%s resume_attempt state=%s", workflow_id, context.state.value)
        return self._drive(context)

    def _drive(self, context: WorkflowContext) -> WorkflowResult:
        attempts_this_call = 0
        while context.state not in TERMINAL_STATES:
            started = time.perf_counter()
            current_state = context.state
            try:
                context = self._execute_stage(context)
                logger.info("workflow=%s stage=%s duration_seconds=%.3f status=completed",
                            context.workflow_id, current_state.value, time.perf_counter() - started)
            except KeyboardInterrupt:
                latest, _ = self._load_context(context.profile_id, context.workflow_id)
                if latest.state not in TERMINAL_STATES:
                    latest = self._move(latest, WorkflowState.CANCELLED, event="user_cancelled", status="cancelled")
                logger.info("workflow=%s cancelled_at=%s", latest.workflow_id, latest.state.value)
                return WorkflowResult(latest, "cancelled")
            except Exception as exc:
                logger.error("workflow=%s stage=%s error_type=%s", context.workflow_id,
                             current_state.value, type(exc).__name__)
                latest, _ = self._load_context(context.profile_id, context.workflow_id)
                if is_recoverable_error(exc) and attempts_this_call < self.max_retries:
                    attempts_this_call += 1
                    retry_context = replace(
                        latest, retry_count=latest.retry_count + 1, retry_state=latest.state,
                        error_type=type(exc).__name__,
                        error_message="Temporary service or local storage problem; retrying safely.",
                    )
                    retry_context = self._move(retry_context, WorkflowState.RETRY_PENDING,
                                               event="recoverable_error", status="retry_pending",
                                               error_type=retry_context.error_type,
                                               error_message=retry_context.error_message)
                    delay = retry_delay(exc, attempts_this_call, self.backoff_seconds)
                    if delay:
                        try:
                            self.sleeper(delay)
                        except KeyboardInterrupt:
                            latest, _ = self._load_context(context.profile_id, context.workflow_id)
                            cancelled = self._move(latest, WorkflowState.CANCELLED,
                                                  event="user_cancelled", status="cancelled")
                            return WorkflowResult(cancelled, "cancelled")
                    resume_context = replace(retry_context, retry_state=retry_context.retry_state)
                    context = self._move(resume_context, resume_context.retry_state,
                                         event="bounded_retry_started")
                    logger.info("workflow=%s retry=%s/%s delay_seconds=%.2f",
                                context.workflow_id, attempts_this_call, self.max_retries, delay)
                    continue
                stale = isinstance(exc, StaleCheckpoint) or (
                    isinstance(exc, ValueError) and "profile changed" in str(exc).casefold()
                )
                message = ("Temporary failure persisted after bounded retries; resume is available."
                           if is_recoverable_error(exc) else
                           "Profile changed during the run; start a new workflow with current values."
                           if stale else
                           "The workflow stopped because its input or execution result was invalid.")
                if is_recoverable_error(exc):
                    retry_context = replace(latest, retry_state=latest.state,
                                            retry_count=latest.retry_count,
                                            error_type=type(exc).__name__, error_message=message)
                    context = self._move(retry_context, WorkflowState.RETRY_PENDING,
                                         event="retry_exhausted", status="retry_pending",
                                         error_type=retry_context.error_type, error_message=message)
                    return WorkflowResult(context, "retry_pending")
                failed_context = replace(latest, error_type=type(exc).__name__, error_message=message)
                failed_context = self._move(failed_context, WorkflowState.FAILED, event="permanent_failure",
                                           status="failed", error_type=failed_context.error_type,
                                           error_message=message)
                return WorkflowResult(failed_context, "failed")
        return WorkflowResult(context, "completed" if context.state == WorkflowState.COMPLETED else context.state.value.lower())

    def _execute_stage(self, context: WorkflowContext) -> WorkflowContext:
        state = context.state
        if state == WorkflowState.INITIALIZED:
            return self._move(context, WorkflowState.VALIDATING_PROFILE)
        if state == WorkflowState.VALIDATING_PROFILE:
            profile = self._verify_fresh_profile(context)
            if not isinstance(profile["current_skills"], list) or not profile["target_career"]:
                raise WorkflowError("Profile data is invalid.")
            return self._advance(context, WorkflowState.LOADING_MEMORY, "profile_validation")
        if state == WorkflowState.LOADING_MEMORY:
            profile = self._verify_fresh_profile(context)
            context = replace(context, current_skills=list(profile["current_skills"]),
                              experience_level=profile["experience_level"])
            return self._advance(context, WorkflowState.LOADING_CAREER_DATA, "profile_memory_loaded")
        if state == WorkflowState.LOADING_CAREER_DATA:
            career = get_career(context.target_career)
            if not career or not isinstance(career.get("required_skills"), list):
                raise WorkflowError("Career catalog data is missing or invalid.")
            context = replace(context, required_skills=list(career["required_skills"]))
            return self._advance(context, WorkflowState.ANALYZING_SKILLS, "career_catalog_loaded")
        if state == WorkflowState.ANALYZING_SKILLS:
            analysis = analyze_skills(context.current_skills, context.required_skills)
            context = replace(context, matched_skills=analysis["matched_skills"],
                              missing_skills=analysis["missing_skills"],
                              executed_tools=context.executed_tools + ["analyze_skills"])
            return self._advance(context, WorkflowState.CALCULATING_COVERAGE, "skill_analysis")
        if state == WorkflowState.CALCULATING_COVERAGE:
            coverage = calculate_match(context.matched_skills, len(context.required_skills))
            context = replace(context, skill_coverage=coverage,
                              executed_tools=context.executed_tools + ["calculate_match"])
            return self._advance(context, WorkflowState.GENERATING_ROADMAP, "coverage_calculated")
        if state == WorkflowState.GENERATING_ROADMAP:
            career = get_career(context.target_career)
            if not career:
                raise WorkflowError("Career catalog data is missing.")
            roadmap = generate_roadmap(context.missing_skills, context.experience_level,
                                       career["skill_priorities"], career["skill_prerequisites"],
                                       include_resources=False)
            context = replace(context, roadmap=roadmap,
                              executed_tools=context.executed_tools + ["generate_roadmap"])
            return self._advance(context, WorkflowState.RECOMMENDING_RESOURCES, "roadmap_generated")
        if state == WorkflowState.RECOMMENDING_RESOURCES:
            groups = [recommend_resources(skill, context.experience_level) for skill in context.missing_skills]
            resource_map = {normalize_skill(group["skill"]): group["resources"] for group in groups}
            roadmap = dict(context.roadmap or {})
            roadmap["steps"] = [dict(step, resources=resource_map.get(normalize_skill(step["skill"]), []))
                                for step in roadmap.get("steps", [])]
            context = replace(context, roadmap=roadmap, recommended_resources=groups,
                              executed_tools=context.executed_tools + ["recommend_resources"])
            return self._advance(context, WorkflowState.VALIDATING_RESULTS, "resources_recommended")
        if state == WorkflowState.VALIDATING_RESULTS:
            self._validate_results(context)
            context = replace(context, results_validated=True)
            return self._advance(context, WorkflowState.SAVING_RESULTS, "results_validated")
        if state == WorkflowState.SAVING_RESULTS:
            profile = self._verify_fresh_profile(context)
            assert context.skill_coverage is not None and context.roadmap is not None
            roadmap_id = self.store.save_roadmap(
                context.profile_id, context.target_career, context.experience_level,
                float(context.skill_coverage["match_percentage"]), context.matched_skills,
                context.missing_skills, context.roadmap, workflow_id=context.workflow_id,
                expected_profile=profile,
            )
            context = replace(context, roadmap_id=roadmap_id,
                              executed_tools=context.executed_tools + ["sqlite.save_roadmap"])
            return self._advance(context, WorkflowState.COMPLETED, "roadmap_saved", status="completed")
        raise WorkflowError(f"State {state.value} cannot be executed by the deterministic workflow.")

    def _advance(self, context: WorkflowContext, target: WorkflowState, stage: str,
                 *, status: str = "running") -> WorkflowContext:
        context = replace(context, completed_stages=context.completed_stages + [stage])
        return self._move(context, target, status=status)

    @staticmethod
    def _validate_results(context: WorkflowContext) -> None:
        coverage, roadmap = context.skill_coverage, context.roadmap
        if coverage is None or roadmap is None:
            raise WorkflowError("Required analysis results are missing.")
        if len(context.matched_skills) + len(context.missing_skills) != len(context.required_skills):
            raise WorkflowError("Skill analysis does not account for every required skill.")
        expected = round(len(context.matched_skills) / len(context.required_skills) * 100, 1) if context.required_skills else 0.0
        if float(coverage.get("match_percentage", -1)) != expected:
            raise WorkflowError("Coverage result does not match the skill analysis.")
        steps = roadmap.get("steps", [])
        if len(steps) != len(context.missing_skills) or {normalize_skill(step.get("skill", "")) for step in steps} != {
            normalize_skill(skill) for skill in context.missing_skills
        }:
            raise WorkflowError("Roadmap steps do not match the missing skills.")
        if len(context.recommended_resources) != len(context.missing_skills):
            raise WorkflowError("Resource recommendations are incomplete.")

    def _fail(self, context: WorkflowContext, exc: Exception) -> WorkflowContext:
        latest, status = self._load_context(context.profile_id, context.workflow_id)
        if status in {"failed", "cancelled", "completed"}:
            return latest
        failed = replace(latest, error_type=type(exc).__name__,
                         error_message="Checkpoint is stale; start a new workflow using the current profile.")
        return self._move(failed, WorkflowState.FAILED, event="stale_checkpoint", status="failed",
                          error_type=failed.error_type, error_message=failed.error_message)

    def cancel(self, profile_id: str, workflow_id: str) -> WorkflowResult:
        context, status = self._load_context(profile_id, workflow_id)
        if status not in {"running", "retry_pending"}:
            raise WorkflowError("Only an unfinished workflow can be cancelled.")
        context = self._move(context, WorkflowState.CANCELLED, event="user_cancelled", status="cancelled")
        logger.info("workflow=%s cancelled", workflow_id)
        return WorkflowResult(context, "cancelled")

    def record_execution_event(self, profile_id: str, workflow_id: str, tool_name: str) -> None:
        context, _ = self._load_context(profile_id, workflow_id)
        if context.state != WorkflowState.GENERATING_AGENT_EXPLANATION:
            raise WorkflowError("Agent tools can only be recorded during an explanation workflow.")
        allowed = {"read_text_file", "analyze_skills_tool", "calculate_match_tool",
                   "generate_roadmap_tool", "recommend_resources_tool", "search_career_knowledge"}
        if tool_name not in allowed:
            raise WorkflowError("Unexpected agent tool execution.")
        context.executed_tools.append(tool_name)
        context.updated_at = utc_now()
        self.store.record_workflow_event(profile_id, workflow_id, context.state.value,
                                         context.to_dict(), "agent_tool_completed",
                                         {"tool_name": tool_name})
        logger.info("workflow=%s tool_completed=%s", workflow_id, tool_name)

    def record_coordination_event(self, profile_id: str, workflow_id: str, event: str,
                                  details: dict[str, Any] | None = None) -> None:
        """Persist an allow-listed coordination trace without prompts or model reasoning."""
        context, _ = self._load_context(profile_id, workflow_id)
        if context.state != WorkflowState.GENERATING_AGENT_EXPLANATION or context.workflow_purpose != "multi_agent_chat":
            raise WorkflowError("Coordination events can only be recorded during an active multi-agent chat.")
        allowed = {
            "supervisor_started", "supervisor_completed", "specialist_selected", "specialist_started",
            "specialist_completed", "delegation_rejected", "tool_started", "tool_completed",
            "recoverable_failure", "retry_started", "final_response_status",
        }
        if event not in allowed:
            raise WorkflowError("Unexpected agent coordination event.")
        safe_details: dict[str, Any] = {}
        for key, value in (details or {}).items():
            if key not in {"agent_name", "specialist", "tool_name", "status", "reason", "error_type"}:
                continue
            if isinstance(value, str) and len(value) <= 80:
                safe_details[key] = value
        agent_names = {"CareerPilot Supervisor", "Pathfinders Advisor", "Skill Analyst", "Learning Planner", "Knowledge Advisor"}
        known_tools = {"delegate_skill_analyst", "delegate_learning_planner", "delegate_knowledge_advisor",
                       "analyze_skills_tool", "calculate_match_tool", "generate_roadmap_tool",
                       "recommend_resources_tool", "search_career_knowledge", "read_text_file"}
        if safe_details.get("agent_name") not in agent_names and "agent_name" in safe_details:
            safe_details["agent_name"] = "Pathfinders Advisor"
        if safe_details.get("specialist") not in {"skill_analyst", "learning_planner", "knowledge_advisor"}:
            safe_details.pop("specialist", None)
        if safe_details.get("tool_name") not in known_tools:
            safe_details.pop("tool_name", None)
        entry = {"event": event, **safe_details}
        context.execution_events.append(entry)
        context.updated_at = utc_now()
        if event == "tool_completed" and safe_details.get("tool_name") in known_tools:
            if safe_details["tool_name"] not in {"delegate_skill_analyst", "delegate_learning_planner", "delegate_knowledge_advisor"}:
                context.executed_tools.append(safe_details["tool_name"])
        self.store.record_workflow_event(profile_id, workflow_id, context.state.value,
                                         context.to_dict(), event, safe_details)
        logger.info("workflow=%s coordination_event=%s", workflow_id, event)

    async def run_agent_chat(
        self, profile_id: str, conversation_id: str, user_message_id: int,
        executor: Callable[[WorkflowContext, Callable[..., None]], Awaitable[str]],
    ) -> WorkflowResult:
        """Run profile-scoped multi-agent chat under the existing checkpointed retry policy."""
        profile = self.store.get_profile(profile_id)
        context = self._context_for(profile, "agent_explanation")
        context.workflow_purpose = "multi_agent_chat"
        context.conversation_id = conversation_id
        context.user_message_id = user_message_id
        self._create(context)
        context = self._move(context, WorkflowState.VALIDATING_PROFILE)
        self._verify_fresh_profile(context)
        context = self._advance(context, WorkflowState.LOADING_MEMORY, "profile_validation")
        self._verify_fresh_profile(context)
        context = self._advance(context, WorkflowState.GENERATING_AGENT_EXPLANATION, "memory_loaded")
        return await self._execute_agent_explanation(context, executor)

    async def resume_agent_chat(
        self, profile_id: str, workflow_id: str,
        executor: Callable[[WorkflowContext, Callable[..., None]], Awaitable[str]],
    ) -> WorkflowResult:
        context, run_status = self._load_context(profile_id, workflow_id)
        if context.workflow_type != "agent_explanation" or context.workflow_purpose != "multi_agent_chat":
            raise WorkflowError("This is not a resumable multi-agent chat workflow.")
        if run_status in {"completed", "failed", "cancelled"}:
            raise WorkflowError("This workflow is terminal and cannot be resumed.")
        try:
            self._verify_fresh_profile(context)
        except StaleCheckpoint as exc:
            failed = replace(context, error_type=type(exc).__name__,
                             error_message="Profile changed; start a new chat using the current profile.")
            failed = self._move(failed, WorkflowState.FAILED, event="stale_checkpoint", status="failed",
                                error_type=failed.error_type, error_message=failed.error_message)
            return WorkflowResult(failed, "failed")
        if context.state == WorkflowState.RETRY_PENDING:
            if not context.retry_state:
                raise WorkflowError("The retry checkpoint is missing its safe resume state.")
            context = self._move(context, context.retry_state, event="resume_retry")
        while context.state != WorkflowState.GENERATING_AGENT_EXPLANATION:
            if context.state == WorkflowState.INITIALIZED:
                context = self._move(context, WorkflowState.VALIDATING_PROFILE)
            elif context.state == WorkflowState.VALIDATING_PROFILE:
                self._verify_fresh_profile(context)
                context = self._advance(context, WorkflowState.LOADING_MEMORY, "profile_validation")
            elif context.state == WorkflowState.LOADING_MEMORY:
                self._verify_fresh_profile(context)
                context = self._advance(context, WorkflowState.GENERATING_AGENT_EXPLANATION, "memory_loaded")
            else:
                raise WorkflowError(f"Chat cannot safely resume from {context.state.value}.")
        return await self._execute_agent_explanation(context, executor)

    async def run_agent_explanation(
        self, profile_id: str, parent_workflow_id: str,
        executor: Callable[[WorkflowContext, Callable[[str], None]], Awaitable[str]],
    ) -> WorkflowResult:
        parent = self.store.get_workflow(profile_id, parent_workflow_id)
        if parent["run_status"] != "completed" or parent["workflow_type"] != "career_analysis":
            raise WorkflowError("Agent explanation requires a completed saved career analysis.")
        profile = self.store.get_profile(profile_id)
        context = self._context_for(profile, "agent_explanation", parent_workflow_id)
        self._create(context)
        context = self._move(context, WorkflowState.VALIDATING_PROFILE)
        self._verify_fresh_profile(context)
        context = self._advance(context, WorkflowState.LOADING_MEMORY, "profile_validation")
        self._verify_fresh_profile(context)
        context = self._advance(context, WorkflowState.GENERATING_AGENT_EXPLANATION, "memory_loaded")
        return await self._execute_agent_explanation(context, executor)

    async def resume_agent_explanation(
        self, profile_id: str, workflow_id: str,
        executor: Callable[[WorkflowContext, Callable[[str], None]], Awaitable[str]],
    ) -> WorkflowResult:
        context, run_status = self._load_context(profile_id, workflow_id)
        if context.workflow_type != "agent_explanation" or not context.parent_workflow_id:
            raise WorkflowError("This is not a resumable agent explanation workflow.")
        if run_status in {"completed", "failed", "cancelled"}:
            raise WorkflowError("This workflow is terminal and cannot be resumed.")
        parent = self.store.get_workflow(profile_id, context.parent_workflow_id)
        if parent["run_status"] != "completed":
            raise WorkflowError("The parent deterministic analysis is no longer complete.")
        try:
            self._verify_fresh_profile(context)
        except StaleCheckpoint as exc:
            failed = replace(context, error_type=type(exc).__name__,
                             error_message="Profile changed; start a new explanation from the current analysis.")
            failed = self._move(failed, WorkflowState.FAILED, event="stale_checkpoint", status="failed",
                                error_type=failed.error_type, error_message=failed.error_message)
            return WorkflowResult(failed, "failed")
        if context.state == WorkflowState.RETRY_PENDING:
            if not context.retry_state:
                raise WorkflowError("The retry checkpoint is missing its safe resume state.")
            context = self._move(context, context.retry_state, event="resume_retry")
        while context.state != WorkflowState.GENERATING_AGENT_EXPLANATION:
            if context.state == WorkflowState.INITIALIZED:
                context = self._move(context, WorkflowState.VALIDATING_PROFILE)
            elif context.state == WorkflowState.VALIDATING_PROFILE:
                self._verify_fresh_profile(context)
                context = self._advance(context, WorkflowState.LOADING_MEMORY, "profile_validation")
            elif context.state == WorkflowState.LOADING_MEMORY:
                self._verify_fresh_profile(context)
                context = self._advance(context, WorkflowState.GENERATING_AGENT_EXPLANATION, "memory_loaded")
            else:
                raise WorkflowError(f"Explanation cannot safely resume from {context.state.value}.")
        logger.info("workflow=%s resume_attempt state=%s", workflow_id, context.state.value)
        return await self._execute_agent_explanation(context, executor)

    async def _execute_agent_explanation(
        self, context: WorkflowContext,
        executor: Callable[[WorkflowContext, Callable[[str], None]], Awaitable[str]],
    ) -> WorkflowResult:
        attempts = 0
        while True:
            try:
                def record(event_or_tool: str, **details: Any) -> None:
                    if details:
                        self.record_coordination_event(context.profile_id, context.workflow_id,
                                                       event_or_tool, details)
                    elif context.workflow_purpose == "multi_agent_chat":
                        self.record_coordination_event(context.profile_id, context.workflow_id,
                                                       "tool_completed", {"tool_name": event_or_tool})
                    else:
                        self.record_execution_event(context.profile_id, context.workflow_id, event_or_tool)

                output = await executor(context, record)
                context, _ = self._load_context(context.profile_id, context.workflow_id)
                if context.workflow_purpose == "multi_agent_chat":
                    self.record_coordination_event(context.profile_id, context.workflow_id,
                                                   "final_response_status", {"status": "completed"})
                    context, _ = self._load_context(context.profile_id, context.workflow_id)
                context.completed_stages.append("agent_explanation")
                context = self._move(context, WorkflowState.COMPLETED, status="completed")
                return WorkflowResult(context, "completed", output)
            except asyncio.CancelledError:
                latest, _ = self._load_context(context.profile_id, context.workflow_id)
                latest = self._move(latest, WorkflowState.CANCELLED, event="user_cancelled", status="cancelled")
                logger.info("workflow=%s optional_explanation_cancelled", latest.workflow_id)
                return WorkflowResult(latest, "cancelled")
            except Exception as exc:
                latest, _ = self._load_context(context.profile_id, context.workflow_id)
                retryable = is_recoverable_error(exc)
                if latest.workflow_purpose == "multi_agent_chat":
                    try:
                        self.record_coordination_event(context.profile_id, context.workflow_id,
                                                       "recoverable_failure" if retryable else "final_response_status",
                                                       {"status": "retrying" if retryable else "failed",
                                                        "error_type": type(exc).__name__})
                        latest, _ = self._load_context(context.profile_id, context.workflow_id)
                    except WorkflowError:
                        pass
                if retryable and attempts < self.max_retries:
                    attempts += 1
                    latest.retry_count += 1
                    latest.retry_state = latest.state
                    latest.error_type = type(exc).__name__
                    latest.error_message = "Temporary Gemini or MCP failure; retrying the explanation safely."
                    latest = self._move(latest, WorkflowState.RETRY_PENDING, event="recoverable_error",
                                        status="retry_pending", error_type=latest.error_type,
                                        error_message=latest.error_message)
                    delay = retry_delay(exc, attempts, self.backoff_seconds)
                    if delay:
                        try:
                            await asyncio.sleep(delay)
                        except asyncio.CancelledError:
                            latest, _ = self._load_context(context.profile_id, context.workflow_id)
                            latest = self._move(latest, WorkflowState.CANCELLED,
                                                event="user_cancelled", status="cancelled")
                            return WorkflowResult(latest, "cancelled")
                    latest = self._move(latest, latest.retry_state, event="bounded_retry_started")
                    if latest.workflow_purpose == "multi_agent_chat":
                        self.record_coordination_event(context.profile_id, context.workflow_id, "retry_started",
                                                       {"status": str(attempts)})
                        latest, _ = self._load_context(context.profile_id, context.workflow_id)
                    context = latest
                    continue
                if retryable:
                    latest.retry_state = latest.state
                    latest.error_type = type(exc).__name__
                    latest.error_message = "The optional explanation is unavailable after bounded retries; the saved roadmap is intact."
                    if latest.workflow_purpose == "multi_agent_chat":
                        self.record_coordination_event(context.profile_id, context.workflow_id,
                                                       "final_response_status", {"status": "retry_pending"})
                        latest, _ = self._load_context(context.profile_id, context.workflow_id)
                        latest.retry_state = latest.state
                        latest.error_type = type(exc).__name__
                        latest.error_message = "The optional explanation is unavailable after bounded retries; the saved roadmap is intact."
                    latest = self._move(latest, WorkflowState.RETRY_PENDING, event="retry_exhausted",
                                        status="retry_pending", error_type=latest.error_type,
                                        error_message=latest.error_message)
                    return WorkflowResult(latest, "retry_pending")
                latest.error_type = type(exc).__name__
                latest.error_message = "The optional explanation stopped because the request or agent result was invalid. The saved roadmap is intact."
                latest = self._move(latest, WorkflowState.FAILED, event="permanent_failure", status="failed",
                                    error_type=latest.error_type, error_message=latest.error_message)
                return WorkflowResult(latest, "failed")
