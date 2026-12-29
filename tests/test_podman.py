"""Image and container steps, driven by a fake runner."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import FakeRunner

from a2ui_server import podman
from a2ui_server.config import CONFIG_LABEL, PROJECT_ROOT
from a2ui_server.platforms import NetworkMode
from a2ui_server.podman import (
    IGNORED_FOLDERS,
    Container,
    ContainerSpec,
    Image,
    PodmanInstalled,
    image_tag,
    source_hash,
)
from a2ui_server.runner import CommandError, CommandResult
from a2ui_server.steps import Mode, State, run_steps

INSPECT = ("podman", "container", "inspect")


def container_runner(state: str, label: str) -> FakeRunner:
    done = CommandResult(0)
    return FakeRunner(
        {
            ("podman", "info"): CommandResult(0, "false\n"),
            INSPECT: CommandResult(0, f"{state} {label}\n"),
            ("podman", "start"): done,
            ("podman", "rm"): done,
            ("podman", "run"): done,
        }
    )


def test_podman_missing_fails():
    assert PodmanInstalled(FakeRunner()).check().state is State.FAIL


def test_source_hash_follows_the_built_files_only(settings):
    before = source_hash(settings.app_dir)
    for folder in IGNORED_FOLDERS:
        (settings.app_dir / folder).mkdir()
        (settings.app_dir / folder / "file").write_text("x", encoding="utf-8")
    assert source_hash(settings.app_dir) == before
    (settings.app_dir / "package.json").write_text('{"a": 1}', encoding="utf-8")
    assert source_hash(settings.app_dir) != before


def test_ignored_folders_match_the_containerignore():
    ignored = (PROJECT_ROOT / "app" / ".containerignore").read_text(encoding="utf-8").split()
    assert set(ignored) == IGNORED_FOLDERS


def test_image_is_built_only_when_missing(settings):
    tag = image_tag(settings)
    assert Image(FakeRunner({("podman", "image", "exists", tag): CommandResult(0)}), settings).check().state is State.OK
    missing = FakeRunner({("podman", "build"): CommandResult(0)})
    assert Image(missing, settings).check().state is State.CHANGE
    Image(missing, settings).apply()
    assert missing.called("podman", "build", "--tag", tag)


def test_a_failed_build_shows_the_end_of_its_output(settings):
    runner = FakeRunner({("podman", "build"): CommandResult(1, "", "npm error network")})
    with pytest.raises(CommandError, match="npm error network"):
        Image(runner, settings).apply()


def test_container_states(settings):
    current = ContainerSpec(settings, rootless=False).fingerprint
    assert Container(FakeRunner(), settings).check().state is State.CHANGE
    assert Container(container_runner("running", current), settings).check().state is State.OK
    assert Container(container_runner("exited", current), settings).check().state is State.CHANGE
    assert Container(container_runner("running", "old"), settings).check().state is State.CHANGE


@pytest.mark.parametrize("label", ["", "<no value>"])
def test_someone_elses_container_is_never_replaced(settings, label):
    assert Container(container_runner("running", label), settings).check().state is State.FAIL


def test_a_stopped_current_container_is_started_not_replaced(settings):
    runner = container_runner("exited", ContainerSpec(settings, rootless=False).fingerprint)
    Container(runner, settings).apply()
    assert runner.called("podman", "start", "a2ui")
    assert not runner.called("podman", "rm")


def test_an_outdated_container_is_replaced_and_old_images_removed(settings):
    runner = container_runner("running", "old")
    listed = f"localhost/a2ui-canvas:old\n{image_tag(settings)}\n"
    runner.responses[("podman", "images")] = CommandResult(0, listed)
    Container(runner, settings).apply()
    run = next(call for call in runner.calls if call[:2] == ["podman", "run"])
    assert f"{CONFIG_LABEL}={ContainerSpec(settings, rootless=False).fingerprint}" in run
    assert run[-1] == image_tag(settings)
    assert runner.called("podman", "rmi", "localhost/a2ui-canvas:old")
    assert not runner.called("podman", "rmi", image_tag(settings))


def test_an_unreadable_podman_never_leads_to_replacing_the_container(settings):
    runner = container_runner("running", "old")
    runner.responses[("podman", "info")] = CommandResult(125, "", "cannot connect")
    [result] = run_steps([Container(runner, settings)], Mode.INSTALL, report=lambda _: None)
    assert result.status.state is State.FAIL
    assert "cannot connect" in result.status.detail
    assert not runner.called("podman", "rm")


def test_both_networks_stay_on_this_machine(settings):
    host = ContainerSpec(replace(settings, network=NetworkMode.HOST), rootless=False).options
    assert "A2UI_HOST=127.0.0.1" in host
    published = ContainerSpec(replace(settings, network=NetworkMode.PUBLISHED, port=9000), rootless=False).options
    assert "127.0.0.1:9000:9000" in published
    assert "host" not in published


def test_the_container_runs_as_the_owner_of_the_data_folder(settings):
    mac_or_linux = replace(settings, host_user="501:20")
    assert "keep-id:uid=1000,gid=1000" in ContainerSpec(mac_or_linux, rootless=True).options
    rootful = ContainerSpec(mac_or_linux, rootless=False).options
    assert rootful[rootful.index("--user") + 1] == "501:20"
    windows = ContainerSpec(replace(settings, host_user=None), rootless=False).options
    assert not {"--user", "--userns"} & set(windows)


def test_the_data_folder_is_mounted_and_relabelled_only_where_asked(settings):
    assert f"{settings.data_dir}:/data" in ContainerSpec(settings, rootless=True).options
    assert f"{settings.data_dir}:/data:Z" in ContainerSpec(replace(settings, relabel_data=True), rootless=True).options


def test_ignored_folders_are_never_listed(settings, monkeypatch):
    """node_modules holds tens of thousands of files, so listing it made every check slow."""
    listed = []
    original = os.scandir
    monkeypatch.setattr(os, "scandir", lambda path: listed.append(str(path)) or original(path))
    for folder in (*IGNORED_FOLDERS, "web"):
        (settings.app_dir / folder / "inner").mkdir(parents=True)
    source_hash(settings.app_dir)
    assert any("web" in path for path in listed)
    assert not [path for path in listed if IGNORED_FOLDERS & set(Path(path).relative_to(settings.app_dir).parts)]


def test_the_source_is_read_once_per_run(settings, monkeypatch):
    reads = []
    monkeypatch.setattr(podman, "source_hash", lambda folder: reads.append(folder) or "abc")
    assert image_tag(settings) == image_tag(settings)
    assert len(reads) == 1
