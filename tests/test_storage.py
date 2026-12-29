"""The surfaces folder, and whether the Podman machine can see it."""

from __future__ import annotations

from conftest import NO_MACHINES, FakeRunner, machine_responses

from a2ui_server.runner import CommandResult
from a2ui_server.steps import Mode, State, run_steps
from a2ui_server.storage import SharedDataFolder, SurfacesFolder


def test_the_folder_is_created_once_and_kept(settings):
    step = SurfacesFolder(settings)
    assert step.check().state is State.CHANGE
    step.apply()
    (settings.surfaces_dir / "ops.json").write_text("{}", encoding="utf-8")
    assert step.check().state is State.OK
    assert [file.name for file in settings.surfaces_dir.iterdir()] == ["ops.json"]


def test_folder_outside_the_machines_shares_fails(settings):
    assert SharedDataFolder(FakeRunner(NO_MACHINES), settings).check().state is State.FAIL
    hidden = FakeRunner(machine_responses())
    assert SharedDataFolder(hidden, settings).check().state is State.FAIL
    seen = {("podman", "machine", "ssh", "m1", "test", "-d"): CommandResult(0)}
    assert SharedDataFolder(FakeRunner({**machine_responses(), **seen}), settings).check().state is State.OK
    assert not settings.data_dir.exists()


def test_an_unusable_folder_is_a_failed_step_not_a_crash(settings):
    settings.data_dir.parent.mkdir()
    settings.data_dir.write_text("a file, not a folder", encoding="utf-8")
    [result] = run_steps([SurfacesFolder(settings)], Mode.INSTALL, lambda _: None)
    assert result.status.state is State.FAIL
    assert settings.data_dir.name in result.status.detail
