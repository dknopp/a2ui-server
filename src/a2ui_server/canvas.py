"""Talking to the running canvas over HTTP (standard library only)."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request

# No connection, or something on the port that doesn't speak HTTP.
UNREACHABLE = (OSError, http.client.HTTPException)


class CanvasError(Exception):
    """The canvas could not be reached or returned something unexpected."""


def health_answers(page_url: str, timeout: float = 3.0) -> bool:
    """True if the canvas, and not some other program on the port, answers its health check."""
    try:
        with urllib.request.urlopen(f"{page_url}/api/health", timeout=timeout) as response:
            return json.loads(response.read()) == {"status": "ok"}
    except (*UNREACHABLE, ValueError):
        return False


def _message(body: str) -> dict:
    """The JSON-RPC message in a plain JSON or a server-sent-events body."""
    for line in body.splitlines():
        if line.startswith("data:"):
            return json.loads(line.removeprefix("data:"))
    return json.loads(body)


def list_tools(mcp_url: str, timeout: float = 10.0) -> list[str]:
    """The names of the MCP tools. The server is stateless, so no session has to be opened first."""
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    request = urllib.request.Request(mcp_url, payload, headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            message = _message(response.read().decode("utf-8"))
        return [tool["name"] for tool in message["result"]["tools"]]
    except (*UNREACHABLE, ValueError, KeyError, TypeError) as error:
        raise CanvasError(str(error)) from error


def request_show(page_url: str, surface_id: str, timeout: float = 5.0) -> None:
    """Ask every open canvas page to go to this surface."""
    request = urllib.request.Request(f"{page_url}/api/surfaces/{surface_id}/show", method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout):
            pass
    except urllib.error.HTTPError as error:
        raise CanvasError(f"the canvas has no surface {surface_id} (HTTP {error.code})") from error
    except UNREACHABLE as error:
        raise CanvasError(f"the canvas does not answer at {page_url}: {error}") from error
