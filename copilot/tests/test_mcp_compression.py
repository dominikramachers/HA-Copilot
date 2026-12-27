"""Komprimierte Antworten eines MCP- oder Anmeldeservers (z. B. Cloudflare) dürfen nicht doppelt entpackt werden."""
import asyncio
import gzip
import json

import httpx

from app.connector_oauth import OAuthHelper, ServerAuth
from app.mcp_client import McpClient


def _gzipped(status: int, data: dict) -> httpx.Response:
    headers = {"content-type": "application/json", "content-encoding": "gzip"}
    return httpx.Response(status, headers=headers, stream=httpx.ByteStream(gzip.compress(json.dumps(data).encode())))


def _handler(request: httpx.Request) -> httpx.Response:
    if request.method != "POST":
        return httpx.Response(200)
    message = json.loads(request.content)
    if "id" not in message:
        return httpx.Response(202)
    result = {"tools": [{"name": "search"}]} if message["method"] == "tools/list" else {"protocolVersion": "2025-06-18"}
    return _gzipped(200, {"jsonrpc": "2.0", "id": message["id"], "result": result})


def test_compressed_answers_are_read_once():
    async def scenario():
        async with McpClient("https://mcp.example/mcp", transport=httpx.MockTransport(_handler)) as client:
            return await client.list_tools()

    assert asyncio.run(scenario()) == [{"name": "search"}]


def test_compressed_oauth_answers_are_read_once():
    async def guard(url: str) -> str:
        return url

    transport = httpx.MockTransport(lambda request: _gzipped(201, {"client_id": "abc"}))
    auth = ServerAuth("https://auth.example/authorize", "https://auth.example/token", "https://auth.example/register")
    helper = OAuthHelper(guard, transport=transport)
    result = asyncio.run(helper.register(auth, "https://ha.example/callback", "HA Copilot"))

    assert result == {"client_id": "abc", "client_secret": ""}
