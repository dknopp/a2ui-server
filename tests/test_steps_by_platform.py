"""Which steps run where, the machine and restart steps, and the Claude registration."""

from __future__ import annotations

import plistlib
from dataclasses import replace

import pytest
from conftest import NO_MACHINES, FakeRunner, machine_responses

from a2ui_server.claude import McpRegistration, registered_url
from a2ui_server.cli import EXIT_CHANGES_PENDING, EXIT_FAILED, EXIT_OK, build_steps, parse_args, summarize
from a2ui_server.launch_agent import EQUIVALENT_LABEL, LoginAgent, agent_plist
from a2ui_server.machine_steps import MachineRunning, RestartService
from a2ui_server.platforms import NetworkMode, profile_for
from a2ui_server.runner import CommandResult
from a2ui_server.steps import Mode, State, Status, StepResult

SSH = ("podman", "machine", "ssh", "m1")
MACHINE_STEP = "Podman machine"
LOGIN_STEP = "Machine starts at login"
CLAUDE_STEP = "Claude Code MCP server"


@pytest.mark.parametrize(
    ("platform", "network", "machine", "login"),
    [("win32", "host", True, False), ("darwin", "published", True, True), ("linux", "host", False, False)],
)
def test_steps_and_network_per_platform(settings, platform, network, machine, login):
    profile = profile_for(platform)
    names = [step.name for step in build_steps(settings, FakeRunner(), profile, Mode.INSTALL)]
    assert parse_args([], profile).network == network
    assert (MACHINE_STEP in names, LOGIN_STEP in names) == (machine, login)
    assert ("Shared folder" in names) == (platform == "darwin")
    assert (
        names.index("Image")
        < names.index("Surfaces folder")
        < names.index("Container")
        < names.index("Server ready")
        < names.index(CLAUDE_STEP)
    )


def test_skip_claude_and_doctor(settings):
    steps = build_steps(settings, FakeRunner(), profile_for("linux"), Mode.DOCTOR, skip_claude=True)
    names = [step.name for step in steps]
    assert CLAUDE_STEP not in names
    assert names[-1] == "Server log errors"


def test_machine_step(settings):
    assert MachineRunning(FakeRunner(NO_MACHINES), settings).check().state is State.FAIL
    assert MachineRunning(FakeRunner(machine_responses(running=False)), settings).check().state is State.CHANGE
    rootless = FakeRunner(machine_responses(rootful=False))
    assert MachineRunning(rootless, settings).check().state is State.WARN
    published = replace(settings, network=NetworkMode.PUBLISHED)
    assert MachineRunning(rootless, published).check().state is State.OK


def test_restart_service_in_a_rootful_machine():
    enabled = (*SSH, "systemctl", "is-enabled")
    runner = FakeRunner({**machine_responses(), enabled: CommandResult(0, "enabled\n")})
    assert RestartService(runner, profile_for("win32")).check().state is State.OK


def test_restart_service_on_linux_needs_lingering():
    enabled = {("systemctl", "--user", "is-enabled"): CommandResult(0, "enabled\n")}
    linger = ("loginctl", "show-user")
    without = FakeRunner({**enabled, linger: CommandResult(0, "Linger=no\n")})
    assert RestartService(without, profile_for("linux")).check().state is State.CHANGE
    with_linger = FakeRunner({**enabled, linger: CommandResult(0, "Linger=yes\n")})
    assert RestartService(with_linger, profile_for("linux")).check().state is State.OK


def test_login_agent_is_not_installed_twice(settings, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: "/opt/homebrew/bin/podman")
    step = LoginAgent(FakeRunner(machine_responses()), settings, 501)
    assert step.check().state is State.CHANGE
    settings.launch_agents_dir.mkdir()
    other = settings.launch_agents_dir / f"{EQUIVALENT_LABEL}.plist"
    other.write_bytes(agent_plist("/opt/homebrew/bin/podman", "another-machine"))
    assert step.check().state is State.CHANGE
    agent = plistlib.loads(agent_plist("/opt/homebrew/bin/podman", "m1")) | {"Label": EQUIVALENT_LABEL}
    other.write_bytes(plistlib.dumps(agent))
    assert step.check().state is State.OK


def test_registration(settings):
    get = ("claude", "mcp", "get", "a2ui")
    assert McpRegistration(FakeRunner({get: CommandResult(127)}), settings).check().state is State.WARN
    assert McpRegistration(FakeRunner(), settings).check().state is State.CHANGE
    registered = FakeRunner({get: CommandResult(0, f"a2ui:\n  URL: {settings.mcp_url}\n")})
    assert McpRegistration(registered, settings).check().state is State.OK


def test_a_failed_lookup_is_not_read_as_a_registration():
    line = "  URL: http://127.0.0.1:8780/mcp\n"
    assert registered_url(CommandResult(0, line)) == "http://127.0.0.1:8780/mcp"
    assert registered_url(CommandResult(1, line)) is None


def test_enabling_lingering_on_a_linux_host_needs_no_sudo():
    runner = FakeRunner({("systemctl",): CommandResult(0), ("loginctl",): CommandResult(0)})
    RestartService(runner, profile_for("linux")).apply()
    assert runner.calls[-1] == ["loginctl", "enable-linger"]


def test_registration_replaces_an_old_address(settings):
    done = CommandResult(0)
    runner = FakeRunner(
        {
            ("claude", "mcp", "get"): CommandResult(0, "  URL: http://127.0.0.1:1/mcp\n"),
            ("claude", "mcp", "remove"): done,
            ("claude", "mcp", "add"): done,
        }
    )
    McpRegistration(runner, settings).apply()
    assert [call[2] for call in runner.calls] == ["get", "remove", "add"]
    assert runner.calls[-1][-1] == settings.mcp_url


def test_exit_codes():
    def results(status: Status) -> list[StepResult]:
        return [StepResult("step", status)]

    assert summarize(results(Status.ok("")), Mode.CHECK) == EXIT_OK
    assert summarize(results(Status.change("")), Mode.CHECK) == EXIT_CHANGES_PENDING
    assert summarize(results(Status.fail("")), Mode.INSTALL) == EXIT_FAILED


def test_starting_the_machine(settings):
    start = ("podman", "machine", "start", "m1")
    runner = FakeRunner({**machine_responses(running=False), start: CommandResult(0)})
    MachineRunning(runner, settings).apply()
    assert runner.called(*start)


@pytest.mark.parametrize("rootful", [True, False])
def test_enabling_the_restart_service(rootful):
    runner = FakeRunner({**machine_responses(rootful=rootful), SSH: CommandResult(0)})
    RestartService(runner, profile_for("darwin")).apply()
    commands = [call[4:] for call in runner.calls if call[:4] == list(SSH)]
    enable = ["enable", "podman-restart.service"]
    if rootful:
        assert commands == [["systemctl", *enable]]
    else:
        assert commands == [["systemctl", "--user", *enable], ["sudo", "loginctl", "enable-linger", "user"]]


def test_installing_the_login_agent(settings, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: "/opt/homebrew/bin/podman")
    runner = FakeRunner({**machine_responses(), ("launchctl", "bootstrap"): CommandResult(0)})
    step = LoginAgent(runner, settings, 501)
    step.apply()
    assert step.check().state is State.OK
    assert runner.calls[-3][:2] == ["launchctl", "bootstrap"]
    monkeypatch.setattr("shutil.which", lambda _: None)
    assert step.check().state is State.FAIL
