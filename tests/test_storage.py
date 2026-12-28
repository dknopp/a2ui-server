"""The surfaces folder: creation, the one-time copy from the old volume, and visibility in the machine."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from conftest import FakeRunner, machine_responses

from a2ui_server.runner import CommandResult
from a2ui_server.steps import State, StepError
from a2ui_server.storage import COPY_CONTAINER, SharedDataFolder, SurfacesFolder

DONE = CommandResult(0)


class VolumeRunner(FakeRunner):
    """A Podman with the old volume and a running container; `podman cp` writes one surface."""

    def __init__(self, copies: bool = True) -> None:
        super().__init__(
            {
                ("podman", "volume", "exists"): DONE,
                ("podman", "container", "inspect"): CommandResult(0, "running abc\n"),
                ("podman", "stop"): DONE,
                ("podman", "start"): DONE,
                ("podman", "rm"): DONE,
                ("podman", "create"): DONE,
            }
        )
        self.copies = copies

    def run(self, args: Sequence[str], cwd: Path | None = None, timeout: float | None = None) -> CommandResult:
        """Copy a surface for `podman cp`; otherwise answer as usual."""
        result = super().run(args, cwd, timeout)
        if args[1] == "cp":
            (Path(args[-1]) / "ops.json").write_text("{}", encoding="utf-8")
            return DONE if self.copies else CommandResult(1, "", "disk full")
        return result


def test_without_an_old_volume_an_empty_folder_is_created(settings):
    step = SurfacesFolder(FakeRunner(), settings)
    assert step.check().state is State.CHANGE
    step.apply()
    assert step.check().state is State.OK
    assert not list(settings.surfaces_dir.iterdir())


def test_surfaces_are_copied_while_the_container_is_stopped_and_the_volume_stays(settings):
    runner = VolumeRunner()
    SurfacesFolder(runner, settings).apply()
    assert [file.name for file in settings.surfaces_dir.iterdir()] == ["ops.json"]
    actions = [call[1] for call in runner.calls]
    assert actions.index("stop") < actions.index("cp")
    assert runner.calls[-1] == ["podman", "rm", "--force", COPY_CONTAINER]
    assert not runner.called("podman", "volume", "rm")


def test_an_existing_folder_is_never_filled_again(settings):
    settings.surfaces_dir.mkdir(parents=True)
    assert SurfacesFolder(VolumeRunner(), settings).check().state is State.OK


def test_a_failed_copy_is_not_taken_for_a_finished_one(settings):
    runner = VolumeRunner(copies=False)
    with pytest.raises(StepError, match="disk full"):
        SurfacesFolder(runner, settings).apply()
    assert SurfacesFolder(runner, settings).check().state is State.CHANGE
    assert runner.called("podman", "start", "a2ui")
    runner.copies = True
    SurfacesFolder(runner, settings).apply()
    assert SurfacesFolder(runner, settings).check().state is State.OK


def test_someone_elses_container_is_not_stopped(settings):
    runner = VolumeRunner()
    runner.responses[("podman", "container", "inspect")] = CommandResult(0, "running <no value>\n")
    SurfacesFolder(runner, settings).apply()
    assert not runner.called("podman", "stop")


def test_folder_outside_the_machines_shares_fails(settings):
    hidden = FakeRunner(machine_responses())
    assert SharedDataFolder(hidden, settings).check().state is State.FAIL
    visible = FakeRunner({**machine_responses(), ("podman", "machine", "ssh", "m1", "test", "-d"): DONE})
    assert SharedDataFolder(visible, settings).check().state is State.OK
    assert not settings.data_dir.exists()
