"""Viele Konnektor-Werkzeuge werden erst bei Bedarf geladen, die eigenen Werkzeuge bleiben immer da."""
from app.backend import DEFER_CHARS, ClaudeSdkBackend, deferred_tools
from app.ha_tools import ToolSpec
from app.taskcheck import StopGuard


async def _handler(args):
    return "ok"


def spec(name: str, extern: bool = False, chars: int = 10) -> ToolSpec:
    return ToolSpec(name, "x" * chars, {"type": "object"}, _handler, extern=extern)


def options(tmp_path, tools, web=False):
    return ClaudeSdkBackend("token", "claude-sonnet-5-5", tmp_path)._options("low", tools=tools, web=web)


def test_few_connector_tools_stay_loaded(tmp_path):
    tools = [spec("ha_search"), spec("conn1_a", extern=True, chars=500)]
    assert deferred_tools(tools) == []
    opts = options(tmp_path, tools)
    assert list(opts.mcp_servers) == ["ki"] and opts.tools == []
    assert opts.allowed_tools == ["mcp__ki__ha_search", "mcp__ki__conn1_a"]
    assert opts.env["ENABLE_TOOL_SEARCH"] == "false"


def test_many_connector_tools_are_loaded_on_demand(tmp_path):
    tools = [spec("ha_search")] + [spec(f"conn1_{i}", extern=True, chars=DEFER_CHARS // 10) for i in range(11)]
    opts = options(tmp_path, tools, web=True)
    assert opts.mcp_servers["ki"]["alwaysLoad"] is True and "alwaysLoad" not in opts.mcp_servers["ko"]
    assert opts.tools == ["WebSearch", "ToolSearch"]
    assert opts.allowed_tools == ["mcp__ki__ha_search"] + [f"mcp__ko__conn1_{i}" for i in range(11)] + ["WebSearch", "ToolSearch"]
    assert opts.env["ENABLE_TOOL_SEARCH"] == "true"


def test_own_tools_are_never_deferred_even_when_large():
    assert deferred_tools([spec("ha_resources", chars=DEFER_CHARS * 2)]) == []


def test_stop_guard_knows_deferred_names():
    guard = StopGuard(None, ["ha_search"], ["conn1_a"])
    assert guard.offered == {"mcp__ki__ha_search": "ha_search", "mcp__ko__conn1_a": "conn1_a"}
