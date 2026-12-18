"""Offline career analysis tools, usable independently of the language model."""

from __future__ import annotations

import re
from typing import Any

from config import RESOURCES_PATH, load_json

ALIASES = {
    "py": "python", "python programming": "python", "scikit learn": "machine learning",
    "sklearn": "machine learning", "ml": "machine learning", "deep learning frameworks": "deep learning",
    "powerbi": "power bi", "ms excel": "excel", "microsoft excel": "excel",
    "pytorch framework": "pytorch", "llm app development": "llm applications",
    "large language model applications": "llm applications", "data visualisation": "data visualization",
    "visualization": "data visualization", "visualisation": "data visualization",
    "deployment": "model deployment", "deploying models": "model deployment",
}
EXPERIENCE_LEVELS = {"beginner", "intermediate", "advanced"}


def normalize_skill(skill: str) -> str:
    """Normalize a skill name and map common aliases to a canonical name."""
    if not isinstance(skill, str):
        raise TypeError("Each skill must be a string.")
    normalized = re.sub(r"\s+", " ", skill.strip().casefold())
    normalized = ALIASES.get(normalized, normalized)
    return normalized


def analyze_skills(current_skills: list[str], required_skills: list[str]) -> dict[str, Any]:
    """Compare user skills to career requirements with alias-aware matching."""
    if not isinstance(current_skills, list) or not isinstance(required_skills, list):
        raise TypeError("current_skills and required_skills must be lists of strings.")
    current = {normalize_skill(skill) for skill in current_skills if normalize_skill(skill)}
    required_ordered: list[str] = []
    required_map: dict[str, str] = {}
    for skill in required_skills:
        canonical = normalize_skill(skill)
        if canonical and canonical not in required_map:
            required_map[canonical] = skill.strip()
            required_ordered.append(canonical)
    matched = [required_map[s] for s in required_ordered if s in current]
    missing = [required_map[s] for s in required_ordered if s not in current]
    canonical_required = set(required_ordered)
    current_display: dict[str, str] = {}
    for skill in current_skills:
        canonical = normalize_skill(skill)
        if canonical and canonical not in current_display:
            current_display[canonical] = " ".join(skill.strip().split())
    additional = [current_display[s] for s in sorted(current) if s not in canonical_required]
    return {"matched_skills": matched, "missing_skills": missing,
            "additional_skills": additional, "total_required_skills": len(required_ordered)}


def calculate_match(matched_skills: list[str], total_required_skills: int) -> dict[str, Any]:
    """Return curated-list coverage; this is not an employability measure."""
    if not isinstance(matched_skills, list):
        raise TypeError("matched_skills must be a list.")
    if isinstance(total_required_skills, bool) or not isinstance(total_required_skills, int) or total_required_skills < 0:
        raise ValueError("total_required_skills must be a non-negative integer.")
    matched_count = min(len(matched_skills), total_required_skills)
    percentage = round(matched_count / total_required_skills * 100, 1) if total_required_skills else 0.0
    return {"matched_count": matched_count, "total_required_skills": total_required_skills,
            "match_percentage": percentage,
            "interpretation": "Coverage of this curated starter skill list only; it does not measure employability or professional competence."}


def generate_roadmap(missing_skills: list[str], experience_level: str,
                     skill_priorities: dict[str, str],
                     skill_prerequisites: dict[str, list[str]], *,
                     include_resources: bool = True) -> dict[str, Any]:
    """Order missing skills by prerequisites, priority, and experience level."""
    if not isinstance(missing_skills, list) or not all(isinstance(s, str) for s in missing_skills):
        raise TypeError("missing_skills must be a list of strings.")
    level = experience_level.strip().casefold() if isinstance(experience_level, str) else ""
    if level not in EXPERIENCE_LEVELS:
        raise ValueError("Experience level must be Beginner, Intermediate, or Advanced.")
    requested = list(dict.fromkeys(s.strip() for s in missing_skills if s.strip()))
    requested_keys = {normalize_skill(s): s for s in requested}
    pending = set(requested)
    ordered: list[str] = []
    while pending:
        available = [skill for skill in pending if not any(
            normalize_skill(dep) in requested_keys and requested_keys[normalize_skill(dep)] in pending
            for dep in skill_prerequisites.get(skill, []))]
        if not available:  # Break cycles safely, preserving deterministic ordering.
            available = list(pending)
        available.sort(key=lambda s: (requested.index(s),
                                      0 if skill_priorities.get(s, "medium").casefold() == "high" else 1))
        for skill in available:
            ordered.append(skill)
            pending.remove(skill)
    objectives = {
        "beginner": "Learn the core ideas and complete a small guided exercise.",
        "intermediate": "Strengthen practical ability by building a focused project.",
        "advanced": "Study deeper methods and apply the skill in a realistic, well-documented project.",
    }
    resources = load_json(RESOURCES_PATH).get("resources", []) if include_resources else []
    steps = []
    for number, skill in enumerate(ordered, start=1):
        resource = next((r for r in resources if normalize_skill(r.get("skill", "")) == normalize_skill(skill)), None) if include_resources else None
        steps.append({"step": number, "skill": skill, "priority": skill_priorities.get(skill, "medium"),
                      "objective": objectives[level],
                      "practice_activity": f"Create a small portfolio exercise that uses {skill} and explain your choices.",
                      "resources": [resource] if resource else []})
    return {"experience_level": level.title(), "steps": steps,
            "note": "Learning pace varies; these steps are suggestions, not a promise of a particular outcome."}


def recommend_resources(skill_name: str, experience_level: str) -> dict[str, Any]:
    """Find catalog resources for a skill and label their fit to experience."""
    if not isinstance(skill_name, str) or not skill_name.strip():
        raise ValueError("skill_name must be a non-empty string.")
    if not isinstance(experience_level, str) or experience_level.strip().casefold() not in EXPERIENCE_LEVELS:
        raise ValueError("Experience level must be Beginner, Intermediate, or Advanced.")
    matches = [item for item in load_json(RESOURCES_PATH).get("resources", [])
               if normalize_skill(item.get("skill", "")) == normalize_skill(skill_name)]
    level = experience_level.strip().title()
    return {"skill": skill_name.strip(), "experience_level": level, "resources": matches,
            "message": "" if matches else "No catalog resource is available for this skill; no URL was generated."}
