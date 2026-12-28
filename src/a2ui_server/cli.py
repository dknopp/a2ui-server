"""Command line: `a2ui-server` installs or updates the setup; `--check` and `--doctor` only report."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from a2ui_server.browser import NotASurfaceError, show_surface
from a2ui_server.canvas import CanvasError
from a2ui_server.claude import McpRegistration
from a2ui_server.config import DEFAULT_PORT, Settings, default_data_dir
from a2ui_server.launch_agent import LoginAgent
from a2ui_server.machine_steps import MachineRunning, RestartService
from a2ui_server.platforms import NetworkMode, PlatformProfile, profile_for
from a2ui_server.podman import Container, ContainerLogs, Image, PodmanInstalled
from a2ui_server.runner import Runner, SubprocessRunner
from a2ui_server.server_steps import ServerReady, ToolsWork
from a2ui_server.steps import Mode, State, Step, StepResult, run_steps
from a2ui_server.storage import SharedDataFolder, SurfacesFolder

EXIT_OK = 0
EXIT_CHANGES_PENDING = 1
EXIT_FAILED = 2

LABELS = {State.OK: " ok ", State.CHANGE: "todo", State.WARN: "warn", State.FAIL: "FAIL", State.SKIP: "skip"}


def parse_args(argv: list[str] | None, profile: PlatformProfile) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(
        prog="a2ui-server",
        description="Run a local A2UI canvas on Podman and connect Claude Code to it. "
        "Safe to run again: it changes only what is missing or different.",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="report what would change; change nothing")
    modes.add_argument("--doctor", action="store_true", help="--check plus the server's log; change nothing")
    modes.add_argument(
        "--open", metavar="URL", help="show this surface in the browser, in the open canvas tab if there is one"
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"page and MCP port (default: {DEFAULT_PORT})")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=default_data_dir(),
        help="folder that keeps the surfaces (default: $A2UI_SERVER_HOME or ~/.a2ui-server)",
    )
    parser.add_argument(
        "--network",
        choices=[mode.value for mode in NetworkMode],
        default=profile.default_network.value,
        help="host: the container uses the (VM's) host network; published: its port is published on 127.0.0.1 "
        f"(default here: {profile.default_network.value})",
    )
    parser.add_argument("--skip-claude", action="store_true", help="leave Claude Code's configuration alone")
    return parser.parse_args(argv)


def mode_from_args(args: argparse.Namespace) -> Mode:
    """The run mode chosen on the command line."""
    if args.doctor:
        return Mode.DOCTOR
    return Mode.CHECK if args.check else Mode.INSTALL


def build_steps(  # noqa: PLR0913 - the composition root wires every dependency here
    settings: Settings,
    runner: Runner,
    profile: PlatformProfile,
    mode: Mode,
    *,
    skip_claude: bool = False,
    user_id: int = 0,
) -> list[Step]:
    """The steps in dependency order, for this platform and mode."""
    steps: list[Step] = [PodmanInstalled(runner)]
    if profile.uses_machine:
        steps.append(MachineRunning(runner, settings))
    if profile.checks_shared_folder:
        steps.append(SharedDataFolder(runner, settings))
    steps += [
        Image(runner, settings),
        SurfacesFolder(settings),
        Container(runner, settings),
        ServerReady(runner, settings),
        ToolsWork(settings),
        RestartService(runner, profile),
    ]
    if profile.needs_login_agent:
        steps.append(LoginAgent(runner, settings, user_id))
    if not skip_claude:
        steps.append(McpRegistration(runner, settings))
    if mode is Mode.DOCTOR:
        steps.append(ContainerLogs(runner))
    return steps


def print_result(result: StepResult) -> None:
    """One line per step, with the detail indented under it if it spans lines."""
    label = "done" if result.changed else LABELS[result.status.state]
    first, *rest = result.status.detail.splitlines() or [""]
    print(f"[{label}] {result.name}: {first}", flush=True)
    for line in rest:
        print(f"       {line}")


def summarize(results: list[StepResult], mode: Mode) -> int:
    """Print the closing line and return the exit code."""
    states = [result.status.state for result in results]
    warnings = states.count(State.WARN)
    note = f" {warnings} warning(s) above." if warnings else ""
    if State.FAIL in states:
        if mode.stops_on_failure:
            print("\nStopped at the failed step; fix it and run again.")
        else:
            print(f"\n{states.count(State.FAIL)} step(s) failed.{note}")
        return EXIT_FAILED
    pending = states.count(State.CHANGE)
    if not mode.applies_changes and pending:
        print(f"\n{pending} step(s) would change. Run without --{mode.value} to apply.{note}")
        return EXIT_CHANGES_PENDING
    if mode.applies_changes:
        changed = sum(result.changed for result in results)
        print(f"\nAll set ({changed} change(s) made).{note}")
    else:
        print(f"\nEverything is in place.{note}")
    return EXIT_OK


def open_surface(url: str, profile: PlatformProfile) -> int:
    """Show one surface in the user's browser."""
    try:
        print(show_surface(url, profile.system, SubprocessRunner()))
    except (NotASurfaceError, CanvasError) as error:
        print(f"Could not show it: {error}")
        return EXIT_FAILED
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """Run the installer."""
    profile = profile_for(sys.platform)
    args = parse_args(argv, profile)
    if args.open:
        return open_surface(args.open, profile)
    settings = Settings(
        port=args.port,
        network=NetworkMode(args.network),
        data_dir=args.data_dir.expanduser().resolve(),
        relabel_data=profile.relabels_data,
    )
    mode = mode_from_args(args)
    user_id = os.getuid() if hasattr(os, "getuid") else 0
    steps = build_steps(settings, SubprocessRunner(), profile, mode, skip_claude=args.skip_claude, user_id=user_id)
    print(f"a2ui-server {mode.value} ({profile.system.value}, {settings.network.value} network)\n")
    results = run_steps(steps, mode, report=print_result)
    return summarize(results, mode)
