"""Finding the Podman machine: only a list that says so means there is none."""

from __future__ import annotations

import json

import pytest
from conftest import FakeRunner, machine_responses

from a2ui_server.machine import find_machine
from a2ui_server.runner import CommandError, CommandResult

LIST = ("podman", "machine", "list")
INSPECT = ("podman", "machine", "inspect")


@pytest.mark.parametrize("empty", ["[]", "null", ""])
def test_an_empty_list_means_no_machine(empty):
    assert find_machine(FakeRunner({LIST: CommandResult(0, empty)})) is None


def test_a_machine_that_cannot_be_inspected_is_an_error():
    with pytest.raises(CommandError, match="m1"):
        find_machine(FakeRunner({**machine_responses(), INSPECT: CommandResult(0, "[]")}))


@pytest.mark.parametrize("command", [LIST, INSPECT])
@pytest.mark.parametrize(
    ("answer", "message"),
    [(CommandResult(125, "", "config is corrupt"), "config is corrupt"), (CommandResult(0, "?"), "?")],
)
def test_an_unreadable_answer_is_reported_not_guessed(command, answer, message):
    with pytest.raises(CommandError) as caught:
        find_machine(FakeRunner({**machine_responses(), command: answer}))
    assert " ".join(command) in str(caught.value)
    assert message in str(caught.value)


def test_the_default_machine_wins_then_a_running_one():
    listed = [{"Name": "first"}, {"Name": "up", "Running": True}, {"Name": "chosen", "Default": True}]
    runner = FakeRunner(machine_responses())
    for expected in ("chosen", "up"):
        runner.responses[LIST] = CommandResult(0, json.dumps(listed))
        assert find_machine(runner).name == expected
        listed.pop()
