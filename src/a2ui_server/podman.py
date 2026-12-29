"""Steps for Podman itself, the image and the container."""

from __future__ import annotations

import functools
import hashlib
from dataclasses import dataclass
from pathlib import Path

from a2ui_server.config import CONFIG_LABEL, CONTAINER, IMAGE_NAME, Settings
from a2ui_server.platforms import NetworkMode
from a2ui_server.runner import Runner
from a2ui_server.steps import Status, Step

BUILD_TIMEOUT_SECONDS = 1800
# Same list as app/.containerignore: these never reach the image.
IGNORED_FOLDERS = frozenset({"node_modules", "dist", "data", "tests"})


def source_hash(app_dir: Path) -> str:
    """A short hash of the files the image is built from, so a changed source gives a new image tag."""
    digest = hashlib.sha256()
    # Skipped before listing: node_modules alone holds tens of thousands of files.
    entries = [entry for entry in app_dir.iterdir() if entry.name not in IGNORED_FOLDERS]
    files = [path for entry in entries for path in (entry, *entry.rglob("*")) if path.is_file()]
    for path in sorted(files, key=lambda file: file.relative_to(app_dir).as_posix()):
        digest.update(path.relative_to(app_dir).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:12]


@functools.cache
def image_tag(settings: Settings) -> str:
    """The full name of the image for the source as it was when this run first asked."""
    return f"{IMAGE_NAME}:{source_hash(settings.app_dir)}"


def is_rootless(runner: Runner) -> bool:
    """True if Podman runs containers as an ordinary user, here or in its machine."""
    # Never guess here: a wrong answer would give the container the wrong user.
    result = runner.run(["podman", "info", "--format", "{{.Host.Security.Rootless}}"]).require("podman info")
    return result.stdout.strip() == "true"


@dataclass(frozen=True)
class ContainerSpec:
    """How the canvas container should be run."""

    settings: Settings
    rootless: bool  # Podman runs containers as an ordinary user

    @property
    def user_options(self) -> list[str]:
        """Run the process as the user who owns the data folder, so it can write there and the files stay theirs."""
        if self.settings.host_user is None:
            return []  # Windows folders are writable for every user inside the machine
        if self.rootless:
            return ["--userns", "keep-id:uid=1000,gid=1000"]  # 1000 is the image's own user
        return ["--user", self.settings.host_user]

    @property
    def network_options(self) -> list[str]:
        """Reachable from this computer only, on either kind of network."""
        if self.settings.network is NetworkMode.HOST:
            return ["--network", "host", "--env", "A2UI_HOST=127.0.0.1"]
        # 0.0.0.0 inside the container's own network; only the published 127.0.0.1 port reaches it.
        port = self.settings.port
        return ["--publish", f"127.0.0.1:{port}:{port}", "--env", "A2UI_HOST=0.0.0.0"]

    @property
    def options(self) -> list[str]:
        """The `podman run` options that decide how the container behaves."""
        return [
            *self.network_options,
            "--env",
            f"A2UI_PORT={self.settings.port}",
            *self.user_options,
            "--volume",
            f"{self.settings.data_dir}:/data{':Z' if self.settings.relabel_data else ''}",
            "--restart",
            "always",
            "--read-only",
            "--cap-drop",
            "all",
            "--security-opt",
            "no-new-privileges",
        ]

    @property
    def fingerprint(self) -> str:
        """Identifies the image and options; the container is labelled with it."""
        return hashlib.sha256("\0".join([image_tag(self.settings), *self.options]).encode()).hexdigest()[:16]

    @property
    def run_command(self) -> list[str]:
        """The command that creates and starts the container."""
        label = f"{CONFIG_LABEL}={self.fingerprint}"
        command = ["podman", "run", "--detach", "--name", CONTAINER, "--label", label]
        return [*command, *self.options, image_tag(self.settings)]


@dataclass(frozen=True)
class ContainerState:
    """The canvas container as Podman reports it."""

    status: str
    fingerprint: str  # what a2ui-server labelled it with; empty for a container it did not create

    @property
    def is_ours(self) -> bool:
        """True if a2ui-server created it."""
        return bool(self.fingerprint)

    @property
    def is_running(self) -> bool:
        """True if it is up, not stopped or paused."""
        return self.status == "running"


def inspect_container(runner: Runner) -> ContainerState | None:
    """The container named a2ui, or None if there is none."""
    template = f'{{{{.State.Status}}}} {{{{index .Config.Labels "{CONFIG_LABEL}"}}}}'
    result = runner.run(["podman", "container", "inspect", "--format", template, CONTAINER])
    if not result.ok:
        return None
    status, _, label = result.stdout.strip().partition(" ")
    return ContainerState(status, label.strip().removeprefix("<no value>"))


class PodmanInstalled(Step):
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


class Image(Step):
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
        self.runner.run(
            ["podman", "build", "--tag", image_tag(self.settings), str(self.settings.app_dir)],
            timeout=BUILD_TIMEOUT_SECONDS,
        ).require("podman build", lines=15)


class Container(Step):
    """The container runs the current image with the current options."""

    name = "Container"

    def __init__(self, runner: Runner, settings: Settings) -> None:
        self.runner = runner
        self.settings = settings

    def _wanted(self) -> ContainerSpec:
        return ContainerSpec(self.settings, is_rootless(self.runner))

    def check(self) -> Status:
        """CHANGE if it is missing, stopped or outdated; FAIL if the name belongs to someone else's container."""
        current = inspect_container(self.runner)
        if current is None:
            return Status.change(f"create the container {CONTAINER}")
        if not current.is_ours:
            return Status.fail(
                f"a container named {CONTAINER} exists that a2ui-server did not create; rename or remove it"
            )
        if current.fingerprint != self._wanted().fingerprint:
            return Status.change(f"recreate {CONTAINER} with the new image or options (surfaces are kept)")
        if not current.is_running:
            return Status.change(f"start {CONTAINER} (it is {current.status})")
        return Status.ok(f"{CONTAINER} running, up to date")

    def apply(self) -> None:
        """Start the container if it is current; otherwise replace it. Surfaces live outside it."""
        wanted = self._wanted()
        current = inspect_container(self.runner)
        if current is not None and current.fingerprint == wanted.fingerprint:
            self.runner.run(["podman", "start", CONTAINER]).require("podman start")
            return
        if current is not None:
            self.runner.run(["podman", "rm", "--force", CONTAINER]).require("podman rm")
        self.runner.run(wanted.run_command).require("podman run")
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


class ContainerLogs(Step):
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
