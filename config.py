"""Application configuration and local knowledge-base loading."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CAREERS_PATH = DATA_DIR / "careers.json"
RESOURCES_PATH = DATA_DIR / "resources.json"
SUPPORTED_EXPERIENCE_LEVELS = ("beginner", "intermediate", "advanced")
load_dotenv(BASE_DIR / ".env")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
CAREERPILOT_DB_PATH = os.getenv("CAREERPILOT_DB_PATH", "data/careerpilot_memory.sqlite3")
CAREERPILOT_HISTORY_LIMIT = int(os.getenv("CAREERPILOT_HISTORY_LIMIT", "8"))
CAREERPILOT_WORKFLOW_MAX_RETRIES = int(os.getenv("CAREERPILOT_WORKFLOW_MAX_RETRIES", "2"))
CAREERPILOT_WORKFLOW_BACKOFF_SECONDS = float(os.getenv("CAREERPILOT_WORKFLOW_BACKOFF_SECONDS", "0.2"))
if CAREERPILOT_WORKFLOW_MAX_RETRIES < 0 or CAREERPILOT_WORKFLOW_BACKOFF_SECONDS < 0:
    raise ValueError("Workflow retry settings must be non-negative.")


def api_key_status() -> str:
    """Return a safe, non-secret status for the configured API key."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return "missing"
    if key.casefold() in {"your_api_key_here", "your_gemini_api_key_here", "replace_me", "your-gemini-api-key"}:
        return "placeholder"
    return "configured"


def load_json(path: Path) -> dict[str, Any]:
    """Load a JSON object and provide a useful error for invalid data."""
    try:
        with path.open(encoding="utf-8") as file:
            value = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not load knowledge file {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Knowledge file {path.name} must contain a JSON object.")
    return value


def get_career(title: str) -> dict[str, Any] | None:
    """Find a supported career by case-insensitive title."""
    normalized = " ".join(title.strip().casefold().split())
    for career in load_json(CAREERS_PATH).get("careers", []):
        if career.get("title", "").casefold() == normalized:
            return career
    return None
