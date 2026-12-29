"""Shared fixtures: a fake command runner and settings with a small app folder."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from a2ui_server.config import Settings
from a2ui_server.runner import CommandResult


class FakeRunner:
    """Answers commands by their longest matching prefix and records every call."""

    def __init__(self, responses: dict[tuple[str, ...], CommandResult] | None = None) -> None:
        self.responses = dict(responses or {})
        self.calls: list[list[str]] = []

    def run(self, args: Sequence[str], cwd: Path | None = None, timeout: float = 0) -> CommandResult:
        """Return the response registered for the longest prefix of `args`."""
        del cwd, timeout
        self.calls.append(list(args))
        for length in range(len(args), 0, -1):
            response = self.responses.get(tuple(args[:length]))
            if response is not None:
                return response
        return CommandResult(1, "", f"no fake response for {list(args)}")

    def called(self, *prefix: str) -> bool:
        """True if any call started with `prefix`."""
        return any(tuple(call[: len(prefix)]) == prefix for call in self.calls)


NO_MACHINES = {("podman", "machine", "list"): CommandResult(0, "[]")}


def machine_responses(running: bool = True, rootful: bool = True) -> dict[tuple[str, ...], CommandResult]:
    """Fake `podman machine list` and `inspect` answers for one machine called m1."""
    listed: list[dict[str, Any]] = [{"Name": "m1", "Running": running, "Default": True}]
    inspected = [{"Rootful": rootful, "SSHConfig": {"RemoteUsername": "user"}}]
    return {
        ("podman", "machine", "list"): CommandResult(0, json.dumps(listed)),
        ("podman", "machine", "inspect"): CommandResult(0, json.dumps(inspected)),
    }


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings whose app folder and launch agents live under tmp_path."""
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    (app_dir / "package.json").write_text("{}", encoding="utf-8")
    return Settings(app_dir=app_dir, data_dir=tmp_path / "home" / ".a2ui-server", launch_agents_dir=tmp_path / "agents")
