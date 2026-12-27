import json
import sys
from pathlib import Path
from app.core.paths import PortablePaths
from app.mcp.registry import MCPRegistry
from app.mcp.client import MCPError, is_error, result_text
from app.skills.loader import load_skills, skills_for_role

FAKE = Path(__file__).parent / "fixtures" / "fake_mcp_server.py"


def _paths(tmp_path):
    p = PortablePaths(tmp_path / "Studio")
    p.ensure_structure()
    return p


def _write_config(p, servers):
    (p.config / "mcp_servers.json").write_text(json.dumps({"version": 1, "servers": servers}), encoding="utf-8")


def test_default_config_is_created_and_has_no_secrets(tmp_path):
    p = _paths(tmp_path)
    reg = MCPRegistry(p, workspace=str(tmp_path))
    assert (p.config / "mcp_servers.json").exists()
    assert {"context7", "filesystem", "playwright"} <= set(reg.specs)
    assert reg.specs["playwright"].enabled is False
    text = (p.config / "mcp_servers.json").read_text(encoding="utf-8").lower()
    assert "api_key" not in text.replace("context7_api_key", "") and "token\":" not in text


def test_fake_server_starts_and_calls(tmp_path):
    p = _paths(tmp_path)
    _write_config(p, {"fake": {"enabled": True, "command": sys.executable,
                               "args": [str(FAKE)], "description": "t"}})
    reg = MCPRegistry(p, workspace=str(tmp_path))
    statuses = reg.start_enabled()
    assert statuses[0].state == "running" and "echo" in statuses[0].tools
    assert reg.find_tool("add") == ["fake"]
    result = reg.call("fake", "add", {"a": 2, "b": 40})
    assert not is_error(result) and result_text(result) == "42"
    reg.stop_all()
    assert reg.status["fake"].state == "stopped"


def test_failed_server_is_reported_and_others_still_run(tmp_path):
    p = _paths(tmp_path)
    _write_config(p, {
        "broken": {"enabled": True, "command": sys.executable, "args": ["-c", "import sys; sys.exit(3)"]},
        "fake": {"enabled": True, "command": sys.executable, "args": [str(FAKE)]},
    })
    reg = MCPRegistry(p, workspace=str(tmp_path))
    reg.start_enabled()
    assert reg.status["broken"].state == "failed"
    assert reg.status["fake"].state == "running"
    reg.stop_all()


def test_missing_command_and_missing_env_are_explained(tmp_path):
    p = _paths(tmp_path)
    _write_config(p, {
        "nocmd": {"enabled": True, "command": "no-such-binary-xyz", "args": []},
        "needkey": {"enabled": True, "command": sys.executable, "args": [str(FAKE)],
                    "required_env": ["SONU_TEST_MISSING_KEY_XYZ"]},
    })
    reg = MCPRegistry(p, workspace=str(tmp_path))
    reg.start_enabled()
    assert reg.status["nocmd"].state == "missing-node"
    assert reg.status["needkey"].state == "missing-env"
    assert "SONU_TEST_MISSING_KEY_XYZ" in reg.status["needkey"].detail


def test_workspace_placeholder_and_disabled_servers_not_started(tmp_path):
    p = _paths(tmp_path)
    _write_config(p, {
        "off": {"enabled": False, "command": sys.executable, "args": [str(FAKE)]},
        "ws": {"enabled": True, "command": sys.executable, "args": ["-c", "print(1)", "{workspace}"]},
    })
    reg = MCPRegistry(p, workspace=str(tmp_path))
    assert reg._resolved_args(reg.specs["ws"])[-1] == str(tmp_path)
    reg.start_enabled()
    assert reg.status["off"].state == "stopped"


def test_call_on_stopped_server_raises(tmp_path):
    p = _paths(tmp_path)
    reg = MCPRegistry(p, workspace=str(tmp_path))
    try:
        reg.call("context7", "query-docs", {})
    except MCPError:
        pass
    else:
        raise AssertionError("expected MCPError")


def test_skills_load_and_match_roles():
    skills = load_skills()
    assert len(skills) >= 6
    assert all(s.body for s in skills)
    assert any(s.name == "safe-editing" for s in skills_for_role("developer"))
    assert any(s.name == "testing" for s in skills_for_role("testing"))
