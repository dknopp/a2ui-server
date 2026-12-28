"""Steps for Podman itself, the image and the container."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path

from a2ui_server.canvas import CanvasError, health_answers, list_tools
from a2ui_server.config import CONFIG_LABEL, CONTAINER, IMAGE_NAME, Settings
from a2ui_server.platforms import NetworkMode
from a2ui_server.runner import CommandResult, Runner
from a2ui_server.steps import Status, StepError

POLL_SECONDS = 0.5
BUILD_TIMEOUT_SECONDS = 1800
# Same list as app/.containerignore: these never reach the image.
IGNORED_FOLDERS = frozenset({"node_modules", "dist", "data", "tests"})


def source_hash(app_dir: Path) -> str:
    """A short hash of the files the image is built from, so a changed source gives a new image tag."""
    digest = hashlib.sha256()
    files = [path for path in app_dir.rglob("*") if path.is_file()]
    for path in sorted(files, key=lambda file: file.relative_to(app_dir).as_posix()):
        relative = path.relative_to(app_dir)
        if relative.parts[0] in IGNORED_FOLDERS:
            continue
        digest.update(relative.as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:12]


def image_tag(settings: Settings) -> str:
    """The full name of the image for the current source."""
    return f"{IMAGE_NAME}:{source_hash(settings.app_dir)}"


def is_rootless(runner: Runner) -> bool:
    """True if Podman runs containers as an ordinary user, here or in its machine."""
    result = runner.run(["podman", "info", "--format", "{{.Host.Security.Rootless}}"])
    if not result.ok:
        # A guess would give the container the wrong user.
        raise StepError(f"podman info failed:\n{result.summary()}")
    return result.stdout.strip() == "true"


def user_options(settings: Settings, rootless: bool) -> list[str]:
    """Run the process as the user who owns the data folder, so it can write there and the files stay theirs."""
    if settings.host_user is None:
        return []  # Windows folders are writable for every user inside the machine
    if rootless:
        return ["--userns", "keep-id:uid=1000,gid=1000"]  # 1000 is the image's own user
    return ["--user", settings.host_user]


def container_options(settings: Settings, rootless: bool) -> list[str]:
    """The `podman run` options that decide how the container behaves."""
    if settings.network is NetworkMode.HOST:
        network = ["--network", "host", "--env", "A2UI_HOST=127.0.0.1"]
    else:
        # 0.0.0.0 inside the container's own network; only the published 127.0.0.1 port reaches it.
        network = ["--publish", f"127.0.0.1:{settings.port}:{settings.port}", "--env", "A2UI_HOST=0.0.0.0"]
    return [
        *network,
        "--env",
        f"A2UI_PORT={settings.port}",
        *user_options(settings, rootless),
        "--volume",
        f"{settings.data_dir}:/data{':Z' if settings.relabel_data else ''}",
        "--restart",
        "always",
        "--read-only",
        "--cap-drop",
        "all",
        "--security-opt",
        "no-new-privileges",
    ]


def config_hash(settings: Settings, rootless: bool) -> str:
    """Identifies the image and options a container was started with."""
    return hashlib.sha256(
        "\0".join([image_tag(settings), *container_options(settings, rootless)]).encode()
    ).hexdigest()[:16]


@dataclass(frozen=True)
class ContainerState:
    """The canvas container as Podman reports it."""

    status: str
    config: str  # the hash a2ui-server labelled it with; empty for a container it did not create

    @property
    def is_ours(self) -> bool:
        """True if a2ui-server created it."""
        return bool(self.config)


def inspect_container(runner: Runner) -> ContainerState | None:
    """The container named a2ui, or None if there is none."""
    template = f'{{{{.State.Status}}}} {{{{index .Config.Labels "{CONFIG_LABEL}"}}}}'
    result = runner.run(["podman", "container", "inspect", "--format", template, CONTAINER])
    if not result.ok:
        return None
    status, _, label = result.stdout.strip().partition(" ")
    return ContainerState(status, label.strip().removeprefix("<no value>"))


class PodmanInstalled:
    """Podman is on PATH."""

    name = "Podman"

    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def check(self) -> Status:
        """FAIL if Podman is missing."""
        version = self.runner.run(["podman", "--version"])
        if not version.ok:
            return Status.fail("podman not found: install Podman (Podman Desktop on Windows or macOS) and run again")
        return Status.ok(version.stdout.strip())

    def apply(self) -> None:
        """Nothing to apply; check() fails instead."""


class Image:
    """The image for the current source exists."""

    name = "Image"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def check(self) -> Status:
        """CHANGE if the image has not been built from this source."""
        tag = image_tag(self.settings)
        if self.runner.run(["podman", "image", "exists", tag]).ok:
            return Status.ok(tag)
        return Status.change(f"build {tag} (downloads a Node.js base image and npm packages the first time)")

    def apply(self) -> None:
        """Build it."""
        result = self.runner.run(
            ["podman", "build", "--tag", image_tag(self.settings), str(self.settings.app_dir)],
            timeout=BUILD_TIMEOUT_SECONDS,
        )
        if not result.ok:
            raise StepError(f"podman build failed:\n{result.summary(15)}")


class Container:
    """The container runs the current image with the current options."""

    name = "Container"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def check(self) -> Status:
        """CHANGE if it is missing, stopped or outdated; FAIL if the name belongs to someone else's container."""
        current = inspect_container(self.runner)
        if current is None:
            return Status.change(f"create the container {CONTAINER}")
        if not current.is_ours:
            return Status.fail(
                f"a container named {CONTAINER} exists that a2ui-server did not create; rename or remove it"
            )
        if current.config != config_hash(self.settings, is_rootless(self.runner)):
            return Status.change(f"recreate {CONTAINER} with the new image or options (surfaces are kept)")
        if current.status != "running":
            return Status.change(f"start {CONTAINER} (it is {current.status})")
        return Status.ok(f"{CONTAINER} running, up to date")

    def apply(self) -> None:
        """Start the container if it is current; otherwise replace it. Surfaces live outside it."""
        rootless = is_rootless(self.runner)
        wanted = config_hash(self.settings, rootless)
        current = inspect_container(self.runner)
        if current is not None and current.config == wanted:
            self._require(self.runner.run(["podman", "start", CONTAINER]), "podman start")
            return
        if current is not None:
            self._require(self.runner.run(["podman", "rm", "--force", CONTAINER]), "podman rm")
        options = container_options(self.settings, rootless)
        command = ["podman", "run", "--detach", "--name", CONTAINER, "--label", f"{CONFIG_LABEL}={wanted}", *options]
        self._require(self.runner.run([*command, image_tag(self.settings)]), "podman run")
        self._remove_old_images()

    def _remove_old_images(self) -> None:
        """Images of earlier versions; one still in use by another container stays, since rmi refuses it."""
        listed = self.runner.run(
            ["podman", "images", "--filter", f"reference={IMAGE_NAME}", "--format", "{{.Repository}}:{{.Tag}}"]
        )
        current = image_tag(self.settings)
        for tag in listed.stdout.split() if listed.ok else []:
            if tag.startswith(f"{IMAGE_NAME}:") and tag != current:
                self.runner.run(["podman", "rmi", tag])

    @staticmethod
    def _require(result: CommandResult, action: str) -> None:
        if not result.ok:
            raise StepError(f"{action} failed:\n{result.summary()}")


class ServerReady:
    """The canvas answers on its port."""

    name = "Server ready"
    needs_running_server = True

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def check(self) -> Status:
        """CHANGE (wait) while it does not answer."""
        if health_answers(self.settings.page_url):
            return Status.ok(f"{self.settings.page_url} answering")
        return Status.change(f"wait: {self.settings.page_url} is not answering")

    def apply(self) -> None:
        """Poll until it answers or the timeout passes."""
        deadline = time.monotonic() + self.settings.ready_timeout_seconds
        while time.monotonic() < deadline:
            if health_answers(self.settings.page_url):
                return
            time.sleep(POLL_SECONDS)
        logs = self.runner.run(["podman", "logs", "--tail", "10", CONTAINER])
        raise StepError(
            f"no answer after {self.settings.ready_timeout_seconds:.0f} s. If the port is taken, choose another "
            f"with --port. The container's log ends with:\n{logs.summary(10)}"
        )


class ToolsWork:
    """The MCP endpoint lists its tools, as Claude will ask it to."""

    name = "MCP tools"
    needs_running_server = True

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def check(self) -> Status:
        """FAIL if the endpoint errors."""
        try:
            tools = list_tools(self.settings.mcp_url)
        except CanvasError as error:
            return Status.fail(f"MCP request failed: {error}")
        return Status.ok(f"{len(tools)} tools: {', '.join(tools)}")

    def apply(self) -> None:
        """Nothing to apply."""


class ContainerLogs:
    """Diagnostic: error lines in the container's recent log."""

    name = "Server log errors"

    def __init__(self, runner: Runner) -> None:
        self.runner = runner

    def check(self) -> Status:
        """WARN with the last error lines, if any."""
        logs = self.runner.run(["podman", "logs", "--tail", "200", CONTAINER])
        if not logs.ok:
            return Status.warn(f"could not read the log: {logs.summary(2)}")
        errors = [line for line in logs.output().splitlines() if "error" in line.lower() or line.startswith("skipped ")]
        if errors:
            return Status.warn(f"{len(errors)} error line(s) in the last 200:\n" + "\n".join(errors[-8:]))
        return Status.ok("none in the last 200 lines")

    def apply(self) -> None:
        """Nothing to apply."""
