"""Filesystem MCP configuration helpers."""

from config import DATA_DIR


def filesystem_server_args() -> list[str]:
    """Return portable Windows npx arguments restricted to the data directory."""
    return ["/c", "npx", "-y", "@modelcontextprotocol/server-filesystem", "--read-only", str(DATA_DIR)]
