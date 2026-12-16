"""Integration-check placeholders: live checks require credentials and MCP/npm."""

import os

import pytest

from config import api_key_status

@pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"), reason="Live agent integration requires GEMINI_API_KEY and an active MCP server."
)
def test_live_agent_requires_explicit_manual_run():
    pytest.skip("Run `python main.py` to verify the live model and Filesystem MCP end to end.")


def test_api_key_status_does_not_expose_value(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    assert api_key_status() == "placeholder"
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-example-secret")
    assert api_key_status() == "configured"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert api_key_status() == "missing"


def test_agent_and_custom_tool_schemas_build():
    pytest.importorskip("agents")
    from agent import build_agent, create_filesystem_server

    from config import GEMINI_API_BASE_URL, GEMINI_MODEL
    from unittest.mock import patch

    with patch.dict(os.environ, {"GEMINI_API_KEY": "test-only-key"}):
        mcp_server = create_filesystem_server()
        agent = build_agent(filesystem_server=mcp_server, max_retries=0)
    assert agent.model.model == GEMINI_MODEL
    assert agent.model._client.base_url.host == "generativelanguage.googleapis.com"
    assert agent.model._client.max_retries == 0
    assert GEMINI_API_BASE_URL.endswith("/v1beta/openai/")
    assert {tool.name for tool in agent.tools} == {
        "analyze_skills_tool", "calculate_match_tool",
        "generate_roadmap_tool", "recommend_resources_tool", "search_career_knowledge",
    }
    for tool in agent.tools:
        assert tool.is_enabled is True
        assert tool.strict_json_schema is True
        assert tool.params_json_schema["additionalProperties"] is False
        assert set(tool.params_json_schema["required"]) == set(tool.params_json_schema["properties"])
    assert mcp_server.tool_filter == {"allowed_tool_names": ["read_text_file"]}
    assert mcp_server.cache_tools_list is True
    from agent import INSTRUCTIONS
    assert "exact document title" in INSTRUCTIONS
    assert "do not cite links from previous turns" in INSTRUCTIONS
    assert "future planned steps" in INSTRUCTIONS
    assert "Never describe a planned prerequisite as met or completed" in INSTRUCTIONS


def test_diagnostic_redacts_gemini_credentials(monkeypatch):
    from main import _sanitize_error_text

    monkeypatch.setenv("GEMINI_API_KEY", "sample-private-token")
    output = _sanitize_error_text("Authorization: Bearer sample-private-token")
    assert "sample-private-token" not in output
    assert "[REDACTED]" in output
