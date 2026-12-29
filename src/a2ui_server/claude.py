"""The step that registers the canvas with Claude Code."""

from __future__ import annotations

from a2ui_server.config import MCP_SERVER_NAME, Settings
from a2ui_server.runner import COMMAND_NOT_FOUND, CommandResult, Runner
from a2ui_server.steps import Status, Step

CLI_TIMEOUT_SECONDS = 60


def registered_url(answer: CommandResult) -> str | None:
    """The URL in the answer of `claude mcp get`; None if the server isn't registered."""
    for line in answer.stdout.splitlines() if answer.ok else []:
        key, _, value = line.strip().partition(":")
        if key.strip().lower() == "url":
            return value.strip()
    return None


class McpRegistration(Step):
    """Claude Code lists the server, at user scope, under the configured URL."""

    name = "Claude Code MCP server"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def _add_command(self) -> list[str]:
        scope = ["--transport", "http", "--scope", "user"]
        return ["claude", "mcp", "add", *scope, MCP_SERVER_NAME, self.settings.mcp_url]

    def _get(self) -> CommandResult:
        return self.runner.run(["claude", "mcp", "get", MCP_SERVER_NAME], timeout=CLI_TIMEOUT_SECONDS)

    def check(self) -> Status:
        """WARN without the claude CLI; CHANGE if missing or pointing elsewhere."""
        answer = self._get()
        if answer.returncode == COMMAND_NOT_FOUND:
            return Status.warn(f"claude CLI not found; add the server yourself: {' '.join(self._add_command())}")
        url = registered_url(answer)
        if url == self.settings.mcp_url:
            return Status.ok(f"{MCP_SERVER_NAME} -> {url}")
        if url:
            return Status.change(f"re-register {MCP_SERVER_NAME} from {url} to {self.settings.mcp_url}")
        return Status.change(f"register {MCP_SERVER_NAME} at {self.settings.mcp_url} (user scope)")

    def apply(self) -> None:
        """Remove any user-scope entry, then add the server."""
        if registered_url(self._get()):
            remove = ["claude", "mcp", "remove", MCP_SERVER_NAME, "--scope", "user"]
            self.runner.run(remove, timeout=CLI_TIMEOUT_SECONDS)
        self.runner.run(self._add_command(), timeout=CLI_TIMEOUT_SECONDS).require("claude mcp add")
