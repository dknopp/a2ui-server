"""The step that registers the canvas with Claude Code."""

from __future__ import annotations

from a2ui_server.config import MCP_SERVER_NAME, Settings
from a2ui_server.runner import COMMAND_NOT_FOUND, Runner
from a2ui_server.steps import Status, StepError

CLI_TIMEOUT_SECONDS = 60


def registered_url(output: str) -> str | None:
    """The URL line of `claude mcp get`, if any."""
    for line in output.splitlines():
        key, _, value = line.strip().partition(":")
        if key.strip().lower() == "url":
            return value.strip()
    return None


class McpRegistration:
    """Claude Code lists the server, at user scope, under the configured URL."""

    name = "Claude Code MCP server"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def _add_command(self) -> list[str]:
        scope = ["--transport", "http", "--scope", "user"]
        return ["claude", "mcp", "add", *scope, MCP_SERVER_NAME, self.settings.mcp_url]

    def _current_url(self) -> tuple[bool, str | None]:
        """(claude CLI found, registered URL or None)."""
        result = self.runner.run(["claude", "mcp", "get", MCP_SERVER_NAME], timeout=CLI_TIMEOUT_SECONDS)
        if result.returncode == COMMAND_NOT_FOUND:
            return False, None
        return True, registered_url(result.stdout) if result.ok else None

    def check(self) -> Status:
        """WARN without the claude CLI; CHANGE if missing or pointing elsewhere."""
        found, url = self._current_url()
        if not found:
            return Status.warn(f"claude CLI not found; add the server yourself: {' '.join(self._add_command())}")
        if url == self.settings.mcp_url:
            return Status.ok(f"{MCP_SERVER_NAME} -> {url}")
        if url:
            return Status.change(f"re-register {MCP_SERVER_NAME} from {url} to {self.settings.mcp_url}")
        return Status.change(f"register {MCP_SERVER_NAME} at {self.settings.mcp_url} (user scope)")

    def apply(self) -> None:
        """Remove any user-scope entry, then add the server."""
        _, url = self._current_url()
        if url:
            remove = ["claude", "mcp", "remove", MCP_SERVER_NAME, "--scope", "user"]
            self.runner.run(remove, timeout=CLI_TIMEOUT_SECONDS)
        result = self.runner.run(self._add_command(), timeout=CLI_TIMEOUT_SECONDS)
        if not result.ok:
            raise StepError(f"claude mcp add failed: {result.output()}")
