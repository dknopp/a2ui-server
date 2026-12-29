"""The step loop: when it applies, skips and stops."""

from __future__ import annotations

import pytest

from a2ui_server.runner import CommandError
from a2ui_server.steps import Mode, ServerStep, State, Status, Step, StepError, run_steps


class Scripted(Step):
    """Reports each given status in turn, repeating the last; an exception is raised instead."""

    def __init__(self, *statuses: Status | Exception, apply_error: Exception | None = None) -> None:
        self.name = "step"
        self.statuses = list(statuses)
        self.apply_error = apply_error
        self.applied = False

    def check(self) -> Status:
        """The next status."""
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if isinstance(status, Exception):
            raise status
        return status

    def apply(self) -> None:
        """Record it, or fail as told."""
        self.applied = True
        if self.apply_error:
            raise self.apply_error


class AsksServer(ServerStep):
    """A server step that works."""

    name = "server"

    def check(self) -> Status:
        """Always fine."""
        return Status.ok("answers")


OK, CHANGE, FAIL = Status.ok("fine"), Status.change("needs work"), Status.fail("broken")


def states(steps: list[Step], mode: Mode) -> list[State]:
    reported: list = []
    results = run_steps(steps, mode, reported.append)
    assert reported == results
    return [result.status.state for result in results]


def test_installing_applies_a_change_and_checks_again():
    step = Scripted(CHANGE, OK)
    [result] = run_steps([step], Mode.INSTALL, lambda _: None)
    assert (step.applied, result.changed, result.status) == (True, True, OK)


def test_a_change_that_did_not_take_is_a_failure():
    [result] = run_steps([Scripted(CHANGE, CHANGE)], Mode.INSTALL, lambda _: None)
    assert result.status.state is State.FAIL
    assert "needs work" in result.status.detail


def test_check_mode_changes_nothing_and_skips_what_would_describe_the_old_setup():
    step = Scripted(CHANGE)
    assert states([AsksServer(), step, AsksServer()], Mode.CHECK) == [State.OK, State.CHANGE, State.SKIP]
    assert not step.applied


def test_only_doctor_goes_on_after_a_failure():
    assert states([Scripted(FAIL), Scripted(OK)], Mode.INSTALL) == [State.FAIL]
    assert states([Scripted(FAIL), Scripted(OK)], Mode.CHECK) == [State.FAIL]
    assert states([Scripted(FAIL), Scripted(OK)], Mode.DOCTOR) == [State.FAIL, State.OK]


@pytest.mark.parametrize("error", [StepError("no luck"), CommandError("no luck"), OSError("no luck")])
def test_errors_become_failures_wherever_they_happen(error):
    unreadable = Scripted(error)
    not_applied = Scripted(CHANGE, apply_error=error)
    unreadable_afterwards = Scripted(CHANGE, error)
    for step in (unreadable, not_applied, unreadable_afterwards):
        [result] = run_steps([step], Mode.INSTALL, lambda _: None)
        assert (result.status, result.changed) == (Status.fail("no luck"), False)
