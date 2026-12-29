"""The Podman machine: finding it, reading its state, and running commands inside it."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from a2ui_server.runner import CommandError, CommandResult, Runner


@dataclass(frozen=True)
class Machine:
    """One Podman machine, as `podman machine list` and `inspect` describe it."""

    name: str
    running: bool
    rootful: bool
    ssh_user: str

    @classmethod
    def from_json(cls, listed: dict[str, Any], inspected: dict[str, Any]) -> Machine:
        """Build from the machine's `machine list` and `machine inspect` entries."""
        return cls(
            name=listed["Name"],
            running=bool(listed.get("Running")),
            rootful=bool(inspected.get("Rootful", False)),
            ssh_user=str(inspected.get("SSHConfig", {}).get("RemoteUsername") or listed.get("RemoteUsername") or ""),
        )

    def ssh(self, *command: str) -> list[str]:
        """The command line that runs `command` inside the machine (as root when rootful)."""
        return ["podman", "machine", "ssh", self.name, *command]


def _pick(machines: list[dict[str, Any]]) -> dict[str, Any] | None:
    for candidates in (
        [entry for entry in machines if entry.get("Default")],
        [entry for entry in machines if entry.get("Running")],
        machines,
    ):
        if candidates:
            return candidates[0]
    return None


def _read_json(runner: Runner, command: list[str]) -> list[dict[str, Any]]:
    """The list a Podman command prints; CommandError, never a guess, if it can't be read."""
    action = " ".join(command[:3])
    printed = runner.run(command).require(action).stdout
    try:
        return json.loads(printed or "[]") or []  # Go prints an empty list as null
    except ValueError as error:
        raise CommandError(f"{action} printed something other than JSON:\n{printed[:200]}") from error


def find_machine(runner: Runner) -> Machine | None:
    """The machine to use: the default one, else the first running one, else the first; None if there is none."""
    chosen = _pick(_read_json(runner, ["podman", "machine", "list", "--format", "json"]))
    if chosen is None:
        return None
    inspected = _read_json(runner, ["podman", "machine", "inspect", chosen["Name"]])
    if not inspected:
        raise CommandError(f"podman machine inspect knows nothing about {chosen['Name']}")
    return Machine.from_json(chosen, inspected[0])


def remove_reserved_name_file(path: Path) -> None:
    """Delete a file with a Windows device name such as NUL, which only the \\\\?\\ prefix can reach."""
    target = f"\\\\?\\{path}" if os.name == "nt" else str(path)
    with contextlib.suppress(OSError):
        os.remove(target)  # noqa: PTH107 - pathlib cannot address device names


def run_in_machine(runner: Runner, command: Sequence[str]) -> CommandResult:
    """Run a `podman machine ssh` command from a throwaway folder.

    On Windows, `podman machine ssh` writes the machine's host key to a file named NUL in the
    current folder (its /dev/null stand-in); the folder and that file are removed afterwards.
    """
    with tempfile.TemporaryDirectory(prefix="a2ui-server-", ignore_cleanup_errors=True) as scratch:
        result = runner.run(command, cwd=Path(scratch))
        remove_reserved_name_file(Path(scratch) / "NUL")
    return result


def machine_sees(runner: Runner, machine: Machine, folder: Path) -> bool:
    """True if `folder` exists at the same path inside the machine, so it can be bind-mounted."""
    return run_in_machine(runner, machine.ssh("test", "-d", folder.as_posix())).ok
