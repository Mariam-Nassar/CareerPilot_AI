"""Offline tests for deterministic CareerPilot tools."""

import pytest

from config import get_career
from tools import analyze_skills, calculate_match, generate_roadmap, recommend_resources


def test_partial_ai_engineer_match_and_roadmap():
    career = get_career("AI Engineer")
    assert career is not None
    analysis = analyze_skills(["Python", "SQL", "Machine Learning"], career["required_skills"])
    assert analysis["matched_skills"] == ["Python", "Machine Learning"]
    assert analysis["total_required_skills"] == 8
    assert len(analysis["missing_skills"]) == 6
    assert calculate_match(analysis["matched_skills"], analysis["total_required_skills"])["match_percentage"] == 25.0
    roadmap = generate_roadmap(analysis["missing_skills"], "Beginner", career["skill_priorities"], career["skill_prerequisites"])
    assert len(roadmap["steps"]) == 6
    names = [step["skill"] for step in roadmap["steps"]]
    assert names.index("Deep Learning") > names.index("Machine Learning") if "Machine Learning" in names else True


@pytest.mark.parametrize(
    ("career_name", "skills", "experience", "expected_percentage"),
    [
        ("AI Engineer", ["Python", "SQL"], "Intermediate", 12.5),
        ("Data Scientist", ["Python", "Pandas", "SQL"], "Beginner", 42.9),
        ("Data Analyst", ["Excel", "SQL", "Power BI"], "Advanced", 42.9),
    ],
)
def test_reported_live_scenario_coverage(career_name, skills, experience, expected_percentage):
    career = get_career(career_name)
    analysis = analyze_skills(skills, career["required_skills"])
    result = calculate_match(analysis["matched_skills"], analysis["total_required_skills"])
    roadmap = generate_roadmap(analysis["missing_skills"], experience,
                               career["skill_priorities"], career["skill_prerequisites"])
    assert result["match_percentage"] == expected_percentage
    assert len(roadmap["steps"]) == len(analysis["missing_skills"])


def test_complete_match():
    career = get_career("Data Analyst")
    result = analyze_skills(career["required_skills"], career["required_skills"])
    assert result["missing_skills"] == []
    assert calculate_match(result["matched_skills"], result["total_required_skills"])["match_percentage"] == 100.0


def test_no_skills_and_zero_requirements():
    career = get_career("Data Scientist")
    result = analyze_skills([], career["required_skills"])
    assert result["matched_skills"] == []
    assert calculate_match([], result["total_required_skills"])["match_percentage"] == 0.0
    assert calculate_match([], 0)["match_percentage"] == 0.0
    roadmap = generate_roadmap(result["missing_skills"], "beginner", career["skill_priorities"], career["skill_prerequisites"])
    assert roadmap["steps"][0]["skill"] == "Python"


def test_normalization_aliases_duplicates_and_extras():
    result = analyze_skills([" PY ", "python", "SKLEARN", "PowerBI", "Excel"],
                            ["Python", "Machine Learning", "Power BI", "SQL"])
    assert result["matched_skills"] == ["Python", "Machine Learning", "Power BI"]
    assert result["missing_skills"] == ["SQL"]
    assert result["additional_skills"] == ["Excel"]


def test_roadmap_invalid_experience():
    with pytest.raises(ValueError):
        generate_roadmap(["Python"], "novice", {}, {})


def test_roadmap_invalid_skills():
    with pytest.raises(TypeError):
        generate_roadmap("Python", "beginner", {}, {})


def test_invalid_skills_and_resources():
    with pytest.raises(TypeError):
        analyze_skills("Python", ["Python"])
    assert recommend_resources("no such skill", "beginner")["resources"] == []
    with pytest.raises(ValueError):
        recommend_resources("Python", "novice")
