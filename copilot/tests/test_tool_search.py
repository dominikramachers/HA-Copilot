"""Große Werkzeuggruppen (Konnektoren; GitHub, Server, Bilder) werden erst bei Bedarf geladen, der Rest bleibt immer da."""
from app.backend import DEFER_CHARS, RARE_CHARS, ClaudeSdkBackend, deferred_tools
from app.ha_tools import ToolSpec
from app.taskcheck import StopGuard


async def _handler(args):
    return "ok"


def spec(name: str, extern: bool = False, chars: int = 10, rare: bool = False) -> ToolSpec:
    return ToolSpec(name, "x" * chars, {"type": "object"}, _handler, extern=extern, rare=rare)


def options(tmp_path, tools, web=False):
    return ClaudeSdkBackend("token", "claude-sonnet-5-6", tmp_path)._options("low", tools=tools, web=web)


def test_few_connector_tools_stay_loaded(tmp_path):
    tools = [spec("ha_search"), spec("conn1_a", extern=True, chars=500)]
    assert deferred_tools(tools) == {}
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


def test_unmarked_own_tools_are_never_deferred_even_when_large():
    assert deferred_tools([spec("ha_resources", chars=DEFER_CHARS * 2)]) == {}


def test_stop_guard_knows_deferred_names():
    guard = StopGuard(None, ["ha_search"], {"kb": ["github_tree"], "ko": ["conn1_a"]})
    assert guard.offered == {"mcp__ki__ha_search": "ha_search", "mcp__kb__github_tree": "github_tree", "mcp__ko__conn1_a": "conn1_a"}


def test_large_rare_group_is_loaded_on_demand_while_connectors_stay(tmp_path):
    tools = [spec("ha_search"), spec("github_tree", rare=True, chars=RARE_CHARS), spec("conn1_a", extern=True, chars=500)]
    opts = options(tmp_path, tools)
    assert list(opts.mcp_servers) == ["ki", "kb"] and opts.mcp_servers["ki"]["alwaysLoad"] is True
    assert opts.allowed_tools == ["mcp__ki__ha_search", "mcp__ki__conn1_a", "mcp__kb__github_tree", "ToolSearch"]
    assert opts.env["ENABLE_TOOL_SEARCH"] == "true"


def test_small_rare_group_stays_loaded(tmp_path):
    tools = [spec("ha_search"), spec("image_svg", rare=True, chars=1000)]
    assert deferred_tools(tools) == {}
    assert options(tmp_path, tools).env["ENABLE_TOOL_SEARCH"] == "false"


def test_rare_and_connector_tools_use_separate_servers(tmp_path):
    tools = [spec("ha_search"), spec("server_run", rare=True, chars=RARE_CHARS), spec("conn1_a", extern=True, chars=DEFER_CHARS)]
    assert {k: [t.name for t in v] for k, v in deferred_tools(tools).items()} == {"kb": ["server_run"], "ko": ["conn1_a"]}
    assert list(options(tmp_path, tools).mcp_servers) == ["ki", "kb", "ko"]


def test_github_server_and_image_tools_are_marked():
    from unittest.mock import MagicMock

    from app.github_tools import GithubToolbox
    from app.images import ImageToolbox
    from app.server_tools import ServerToolbox

    nothing = MagicMock()
    github = GithubToolbox(nothing, "write", policy=nothing, confirm_writes=True, force_confirm=lambda: False, ask=nothing, record=nothing,
                           chat_allowed=lambda repo="": False, allow_chat=lambda repo="": None, next_id=lambda: 1)
    server = ServerToolbox(nothing, nothing, record=nothing, next_id=lambda: 1, ask=nothing)
    reading_only = ServerToolbox(nothing, nothing, record=nothing, next_id=lambda: 1, ask=None)
    images = ImageToolbox(nothing, "p", "c", nothing, record=nothing, next_id=lambda: 1, keep_days=1, limit_month=1, ask=None, tainted=lambda: False)
    for box in (github, server, reading_only, images):
        specs = box.specs()
        assert specs and all(s.rare and not s.extern for s in specs)
