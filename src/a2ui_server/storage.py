"""Where surfaces are kept: a folder on this computer, mounted into the container."""

from __future__ import annotations

from pathlib import Path

from a2ui_server.config import Settings
from a2ui_server.machine import find_machine, machine_sees
from a2ui_server.runner import Runner
from a2ui_server.steps import Status, Step


def nearest_existing(folder: Path) -> Path:
    """`folder`, or its closest parent that exists."""
    return next(path for path in (folder, *folder.parents) if path.exists())


class SharedDataFolder(Step):
    """The data folder is visible inside the Podman machine (macOS shares only some folders with it)."""

    name = "Shared folder"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def check(self) -> Status:
        """FAIL, with the fix, if the machine can't see where the folder is or will be."""
        machine = find_machine(self.runner)
        if machine is None:
            return Status.fail("no Podman machine")
        folder = nearest_existing(self.settings.data_dir)
        if machine_sees(self.runner, machine, folder):
            return Status.ok(f"{folder} visible inside {machine.name}")
        return Status.fail(
            f"{folder} is not visible inside {machine.name}: choose a --data-dir under your home folder, or re-create "
            "the machine sharing that folder: podman machine init -v $HOME:$HOME -v <folder>:<folder>"
        )


class SurfacesFolder(Step):
    """The surfaces folder exists."""

    name = "Surfaces folder"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def check(self) -> Status:
        """CHANGE if the folder is missing."""
        folder = self.settings.surfaces_dir
        return Status.ok(str(folder)) if folder.is_dir() else Status.change(f"create {folder}")

    def apply(self) -> None:
        """Create it."""
        # Surfaces can hold anything the user was shown, so other accounts don't get to read them.
        self.settings.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.settings.surfaces_dir.mkdir()
