"""Call the server's tools over streamable HTTP, as a given user.

Same setup as the SDK's own tests (tests/test_north_mcp_server.py in
north-mcp-python-sdk): http_app() run under asgi_lifespan and called through
httpx.ASGITransport. Nothing listens on a port.

With NAIVE=1 the tests run against naive_server.py instead of server.py.
"""

import base64
import json
import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
import jwt
from asgi_lifespan import LifespanManager

from permission_aware_search import naive_server, server

NAIVE = os.environ.get("NAIVE") == "1"
build_server = naive_server.build_server if NAIVE else server.build_server

ACCEPT = {"Accept": "application/json, text/event-stream"}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "tests", "version": "0"},
    },
}


def id_token(email: str | None) -> str:
    """An ID token as North would send it. Open-auth mode does not check
    the signature, so any key works here (test_auth.py covers signed ones)."""
    claims = {"email": email} if email else {}
    return jwt.encode(claims, key="open-auth-mode-does-not-check-this-key")


def auth_headers(token: str, style: str) -> dict[str, str]:
    """The two header styles NorthMCPServer accepts."""
    if style == "x-north-id-token":
        return {"X-North-ID-Token": token}
    payload = json.dumps({"user_id_token": token, "connector_access_tokens": {}})
    return {"Authorization": "Bearer " + base64.b64encode(payload.encode()).decode()}


@asynccontextmanager
async def serve(trusted_issuers: list[str] | None = None):
    app = build_server(trusted_issuers).http_app(transport="streamable-http")
    async with LifespanManager(app) as manager:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=manager.app),
            base_url="https://mcptest.com",
        ) as http:
            yield http


def rpc_result(response: httpx.Response) -> dict[str, Any]:
    """Streamable HTTP answers with a single SSE message event."""
    data = [line[5:] for line in response.text.splitlines() if line.startswith("data:")]
    return json.loads(data[-1])["result"]


class Session:
    """One MCP session for one caller."""

    def __init__(self, http: httpx.AsyncClient, headers: dict[str, str], user: str | None):
        self.http = http
        self.headers = {**ACCEPT, **headers}
        self.user = user

    async def post(self, body: dict[str, Any]) -> httpx.Response:
        return await self.http.post("/mcp", headers=self.headers, json=body)

    async def open(self) -> "Session":
        response = await self.post(INITIALIZE)
        assert response.status_code == 200, response.text
        self.headers["mcp-session-id"] = response.headers["mcp-session-id"]
        await self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self

    async def rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        response = await self.post({"jsonrpc": "2.0", "id": 2, "method": method, "params": params})
        assert response.status_code == 200, response.text
        return rpc_result(response)

    async def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        if NAIVE and self.user and "user" not in arguments:
            # The naive server expects the client to say who the user is.
            arguments["user"] = self.user
        return await self.rpc("tools/call", {"name": tool, "arguments": arguments})

    async def search_ids(self, query: str, **arguments: Any) -> list[str]:
        """Ids of the documents a search returns; [] if the call errored."""
        result = await self.call("search_documents", query=query, **arguments)
        if result.get("isError"):
            return []
        return [doc["id"] for doc in result["structuredContent"]["result"]]
