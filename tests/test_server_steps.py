"""Waiting for the canvas, and reading its log."""

from __future__ import annotations

from dataclasses import replace

import pytest
from conftest import FakeRunner

from a2ui_server import server_steps
from a2ui_server.canvas import CanvasError
from a2ui_server.podman import ContainerLogs
from a2ui_server.runner import CommandResult
from a2ui_server.server_steps import ServerReady, ToolsWork
from a2ui_server.steps import State, StepError

LOGS = ("podman", "logs")


def test_waits_until_the_server_answers(settings, monkeypatch):
    answers = iter([False, False, True, True])
    monkeypatch.setattr(server_steps, "health_answers", lambda _: next(answers))
    monkeypatch.setattr(server_steps, "POLL_SECONDS", 0)
    step = ServerReady(FakeRunner(), settings)
    assert step.check().state is State.CHANGE
    step.apply()
    assert step.check().state is State.OK


def test_giving_up_names_the_port_and_shows_the_log(settings, monkeypatch):
    monkeypatch.setattr(server_steps, "health_answers", lambda _: False)
    runner = FakeRunner({LOGS: CommandResult(0, "address in use")})
    with pytest.raises(StepError, match=r"(?s)--port.*address in use"):
        ServerReady(runner, replace(settings, ready_timeout_seconds=0)).apply()


def test_tools(settings, monkeypatch):
    monkeypatch.setattr(server_steps, "list_tools", lambda _: ["render", "update"])
    assert "2 tools: render, update" in ToolsWork(settings).check().detail

    def refuse(_):
        raise CanvasError("refused")

    monkeypatch.setattr(server_steps, "list_tools", refuse)
    assert ToolsWork(settings).check().state is State.FAIL


@pytest.mark.parametrize(
    ("logs", "state"),
    [
        (CommandResult(0, "a2ui listening"), State.OK),
        (CommandResult(0, "a2ui listening\nskipped old.json: unknown component"), State.WARN),
        (CommandResult(125, "", "no such container"), State.WARN),
    ],
)
def test_log_errors(logs, state):
    assert ContainerLogs(FakeRunner({LOGS: logs})).check().state is state
