"""The surfaces folder, and whether the Podman machine can see it."""

from __future__ import annotations

from conftest import FakeRunner, machine_responses

from a2ui_server.runner import CommandResult
from a2ui_server.steps import State
from a2ui_server.storage import SharedDataFolder, SurfacesFolder


def test_the_folder_is_created_once_and_kept(settings):
    step = SurfacesFolder(settings)
    assert step.check().state is State.CHANGE
    step.apply()
    (settings.surfaces_dir / "ops.json").write_text("{}", encoding="utf-8")
    assert step.check().state is State.OK
    assert [file.name for file in settings.surfaces_dir.iterdir()] == ["ops.json"]


def test_folder_outside_the_machines_shares_fails(settings):
    assert SharedDataFolder(FakeRunner(), settings).check().state is State.FAIL
    hidden = FakeRunner(machine_responses())
    assert SharedDataFolder(hidden, settings).check().state is State.FAIL
    seen = {("podman", "machine", "ssh", "m1", "test", "-d"): CommandResult(0)}
    assert SharedDataFolder(FakeRunner({**machine_responses(), **seen}), settings).check().state is State.OK
    assert not settings.data_dir.exists()
