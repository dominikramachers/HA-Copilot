"""Komprimierte Antworten eines MCP-Servers (z. B. Cloudflare) dürfen nicht doppelt entpackt werden."""
import asyncio
import gzip
import json

import httpx

from app.mcp_client import McpClient


def _handler(request: httpx.Request) -> httpx.Response:
    if request.method != "POST":
        return httpx.Response(200)
    message = json.loads(request.content)
    if "id" not in message:
        return httpx.Response(202)
    result = {"tools": [{"name": "search"}]} if message["method"] == "tools/list" else {"protocolVersion": "2025-06-18"}
    body = gzip.compress(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}).encode())
    headers = {"content-type": "application/json", "content-encoding": "gzip"}
    return httpx.Response(200, headers=headers, stream=httpx.ByteStream(body))


def test_compressed_answers_are_read_once():
    async def scenario():
        async with McpClient("https://mcp.example/mcp", transport=httpx.MockTransport(_handler)) as client:
            return await client.list_tools()

    assert asyncio.run(scenario()) == [{"name": "search"}]
