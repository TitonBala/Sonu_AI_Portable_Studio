import sys
from pathlib import Path
import pytest
from app.mcp.client import MCPClient, MCPError

FAKE = Path(__file__).parent / "fixtures" / "fake_mcp_server.py"


def _client(**kw):
    return MCPClient("fake", sys.executable, [str(FAKE)], request_timeout=20, **kw)


def test_initialize_list_and_call_tools():
    c = _client()
    c.start()
    try:
        assert c.server_info["name"] == "fake"
        names = [t["name"] for t in c.list_tools()]
        assert names == ["echo", "add"]
        assert c.call_tool("echo", {"text": "hi"})["content"][0]["text"] == "hi"
        assert c.call_tool("add", {"a": 2, "b": 3})["content"][0]["text"] == "5"
        with pytest.raises(MCPError):
            c.call_tool("missing", {})
    finally:
        c.close()
    assert not c.running


def test_server_error_is_reported():
    c = _client()
    c.start()
    try:
        c.list_tools()
        c.tools.append({"name": "ghost"})  # bypass local check to reach the server error path
        with pytest.raises(MCPError, match="no tool"):
            c.call_tool("ghost", {})
    finally:
        c.close()


def test_missing_command_fails_clearly():
    c = MCPClient("nope", "definitely-not-a-real-binary-xyz", [], request_timeout=5)
    with pytest.raises(Exception):
        c.start()
