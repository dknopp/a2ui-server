"""Steps for the Podman machine VM (Windows, macOS) and the restart service on every platform."""

from __future__ import annotations

from a2ui_server.config import Settings
from a2ui_server.machine import Machine, find_machine, run_in_machine
from a2ui_server.platforms import NetworkMode, PlatformProfile
from a2ui_server.runner import CommandResult, Runner
from a2ui_server.steps import Status, Step, StepError

RESTART_SERVICE = "podman-restart.service"
NO_MACHINE = "no Podman machine: run `podman machine init --now` (add --rootful on Windows), then run again"


def _require_machine(runner: Runner) -> Machine:
    machine = find_machine(runner)
    if machine is None:
        raise StepError(NO_MACHINE)
    return machine


def _is_user_service(machine: Machine | None) -> bool:
    """True where containers belong to a user (Linux hosts, rootless machines) rather than to the system."""
    return machine is None or not machine.rootful


def _machine_user(machine: Machine | None) -> list[str]:
    """The user argument for loginctl: the machine's login user; nothing on a Linux host, where it means "me"."""
    return [machine.ssh_user] if machine and machine.ssh_user else []


class MachineRunning(Step):
    """The Podman machine exists and is running; host networking also wants it rootful."""

    name = "Podman machine"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def check(self) -> Status:
        """CHANGE if the machine is stopped; FAIL if there is none."""
        machine = find_machine(self.runner)
        if machine is None:
            return Status.fail(NO_MACHINE)
        if not machine.running:
            return Status.change(f"start {machine.name}")
        mode = "rootful" if machine.rootful else "rootless"
        if not machine.rootful and self.settings.network is NetworkMode.HOST:
            return Status.warn(f"{machine.name} is running rootless; host networking was tested rootful")
        return Status.ok(f"{machine.name} running ({mode})")

    def apply(self) -> None:
        """Start the machine."""
        machine = _require_machine(self.runner)
        self.runner.run(["podman", "machine", "start", machine.name], timeout=300).require("podman machine start")


class RestartService(Step):
    """podman-restart.service is enabled, so restart=always containers come back after a reboot.

    Rootful machines use the system service. Rootless machines (macOS) and Linux hosts use the
    user's service, which also needs lingering so it starts without a login session.
    """

    name = "Restart at boot"

    def __init__(self, runner: Runner, profile: PlatformProfile) -> None:
        self.runner = runner
        self.profile = profile

    def _target(self) -> Machine | None:
        return _require_machine(self.runner) if self.profile.uses_machine else None

    def _run(self, machine: Machine | None, command: list[str]) -> CommandResult:
        if machine is None:
            return self.runner.run(command)
        return run_in_machine(self.runner, machine.ssh(*command))

    @staticmethod
    def _systemctl(machine: Machine | None, *args: str) -> list[str]:
        return ["systemctl", *(["--user"] if _is_user_service(machine) else []), *args]

    def _lingers(self, machine: Machine | None) -> bool:
        shown = self._run(machine, ["loginctl", "show-user", *_machine_user(machine), "--property=Linger"])
        return shown.stdout.strip() == "Linger=yes"

    def check(self) -> Status:
        """CHANGE if the service, or lingering where it is needed, is not enabled."""
        machine = self._target()
        enabled = self._run(machine, self._systemctl(machine, "is-enabled", RESTART_SERVICE))
        if enabled.stdout.strip() != "enabled":
            return Status.change(f"enable {RESTART_SERVICE}")
        if _is_user_service(machine) and not self._lingers(machine):
            return Status.change("enable lingering, so the user service starts at boot without a login")
        where = f"in {machine.name}" if machine else "for this user"
        scope = " (user service, lingering)" if _is_user_service(machine) else ""
        return Status.ok(f"{RESTART_SERVICE} enabled {where}{scope}")

    def apply(self) -> None:
        """Enable the service and, for a user service, lingering."""
        machine = self._target()
        commands = [self._systemctl(machine, "enable", RESTART_SERVICE)]
        if _is_user_service(machine):
            user = _machine_user(machine)
            commands.append([*(["sudo"] if user else []), "loginctl", "enable-linger", *user])
        for command in commands:
            self._run(machine, command).require(" ".join(command))
