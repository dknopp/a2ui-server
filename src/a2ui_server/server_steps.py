"""Steps that ask the running canvas whether it works."""

from __future__ import annotations

import time

from a2ui_server.canvas import CanvasError, health_answers, list_tools
from a2ui_server.config import CONTAINER, Settings
from a2ui_server.runner import Runner
from a2ui_server.steps import ServerStep, Status, StepError

POLL_SECONDS = 0.5


class ServerReady(ServerStep):
    """The canvas answers on its port."""

    name = "Server ready"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def check(self) -> Status:
        """CHANGE (wait) while it does not answer."""
        if health_answers(self.settings.page_url):
            return Status.ok(f"{self.settings.page_url} answering")
        return Status.change(f"wait: {self.settings.page_url} is not answering")

    def apply(self) -> None:
        """Poll until it answers or the timeout passes."""
        deadline = time.monotonic() + self.settings.ready_timeout_seconds
        while time.monotonic() < deadline:
            if health_answers(self.settings.page_url):
                return
            time.sleep(POLL_SECONDS)
        logs = self.runner.run(["podman", "logs", "--tail", "10", CONTAINER])
        raise StepError(
            f"no answer after {self.settings.ready_timeout_seconds:.0f} s. If the port is taken, choose another "
            f"with --port. The container's log ends with:\n{logs.summary(10)}"
        )


class ToolsWork(ServerStep):
    """The MCP endpoint lists its tools, as Claude will ask it to."""

    name = "MCP tools"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def check(self) -> Status:
        """FAIL if the endpoint errors."""
        try:
            tools = list_tools(self.settings.mcp_url)
        except CanvasError as error:
            return Status.fail(f"MCP request failed: {error}")
        return Status.ok(f"{len(tools)} tools: {', '.join(tools)}")
