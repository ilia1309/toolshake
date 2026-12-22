"""A small MCP server with chatty JSON results, for trying the proxy."""

import json
from pathlib import Path

from mcp.server import MCPServer

PAYLOADS = Path(__file__).parent.parent / "benchmarks" / "payloads"
server = MCPServer("demo")


@server.tool()
def list_issues(repo: str) -> dict:
    """List issues of a repository."""
    return json.loads((PAYLOADS / "list_issues-5.json").read_text("utf-8"))


@server.tool()
def ping() -> str:
    """Return plain text, which the proxy must not touch."""
    return "pong"


@server.tool()
def fail() -> dict:
    """Always fails."""
    raise ValueError("backend down")


if __name__ == "__main__":
    server.run()
