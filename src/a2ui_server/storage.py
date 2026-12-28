"""Where surfaces are kept: a folder on this computer, mounted into the container."""

from __future__ import annotations

import shutil
from pathlib import Path

from a2ui_server.config import CONTAINER, OLD_VOLUME, Settings
from a2ui_server.machine import find_machine, machine_sees
from a2ui_server.podman import image_tag, inspect_container
from a2ui_server.runner import Runner
from a2ui_server.steps import Status, StepError

COPY_CONTAINER = "a2ui-copy-surfaces"


def nearest_existing(folder: Path) -> Path:
    """`folder`, or its closest parent that exists."""
    return next(path for path in (folder, *folder.parents) if path.exists())


class SharedDataFolder:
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

    def apply(self) -> None:
        """Nothing to apply; the machine's shares are fixed when it is created."""


class SurfacesFolder:
    """The surfaces folder exists; when first created, it takes over what the old volume held.

    The copy happens only while the folder is missing, so surfaces deleted later never come back.
    """

    name = "Surfaces folder"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def _old_volume_exists(self) -> bool:
        return self.runner.run(["podman", "volume", "exists", OLD_VOLUME]).ok

    def check(self) -> Status:
        """CHANGE if the folder is missing."""
        folder = self.settings.surfaces_dir
        if folder.is_dir():
            return Status.ok(str(folder))
        if self._old_volume_exists():
            return Status.change(f"create {folder} and copy the surfaces from the volume {OLD_VOLUME} (which is kept)")
        return Status.change(f"create {folder}")

    def apply(self) -> None:
        """Create the folder, filled from the old volume if there is one."""
        # Surfaces can hold anything the user was shown, so other accounts don't get to read them.
        self.settings.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self._old_volume_exists():
            self._copy_from_volume()
        else:
            self.settings.surfaces_dir.mkdir()

    def _copy_from_volume(self) -> None:
        """Copy next to the final folder, then rename, so a failed copy is never mistaken for a finished one."""
        partial = self.settings.data_dir / "surfaces.partial"
        if partial.exists():
            shutil.rmtree(partial)
        partial.mkdir()
        current = inspect_container(self.runner)
        was_running = current is not None and current.is_ours and current.status == "running"
        if was_running:
            # Nothing may be saved to the volume after the copy.
            self._run("podman", "stop", CONTAINER)
        try:
            # A container that never starts is enough for `podman cp` to reach the volume, on every platform.
            self.runner.run(["podman", "rm", "--force", COPY_CONTAINER])
            volume = f"{OLD_VOLUME}:/data"
            self._run("podman", "create", "--name", COPY_CONTAINER, "--volume", volume, image_tag(self.settings))
            self._run("podman", "cp", f"{COPY_CONTAINER}:/data/surfaces/.", str(partial))
            partial.rename(self.settings.surfaces_dir)
        except (StepError, OSError) as error:
            if was_running:
                self.runner.run(["podman", "start", CONTAINER])
            raise StepError(f"could not copy the surfaces out of the volume {OLD_VOLUME}: {error}") from error
        finally:
            self.runner.run(["podman", "rm", "--force", COPY_CONTAINER])

    def _run(self, *command: str) -> None:
        result = self.runner.run(command)
        if not result.ok:
            raise StepError(f"{' '.join(command[:2])} failed:\n{result.summary()}")
