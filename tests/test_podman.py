"""Image and container steps, driven by a fake runner."""

from __future__ import annotations

from dataclasses import replace

import pytest
from conftest import FakeRunner

from a2ui_server.config import CONFIG_LABEL, PROJECT_ROOT
from a2ui_server.platforms import NetworkMode
from a2ui_server.podman import (
    IGNORED_FOLDERS,
    Container,
    Image,
    PodmanInstalled,
    config_hash,
    container_options,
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
    current = config_hash(settings, False)
    assert Container(FakeRunner(), settings).check().state is State.CHANGE
    assert Container(container_runner("running", current), settings).check().state is State.OK
    assert Container(container_runner("exited", current), settings).check().state is State.CHANGE
    assert Container(container_runner("running", "old"), settings).check().state is State.CHANGE


@pytest.mark.parametrize("label", ["", "<no value>"])
def test_someone_elses_container_is_never_replaced(settings, label):
    assert Container(container_runner("running", label), settings).check().state is State.FAIL


def test_a_stopped_current_container_is_started_not_replaced(settings):
    runner = container_runner("exited", config_hash(settings, False))
    Container(runner, settings).apply()
    assert runner.called("podman", "start", "a2ui")
    assert not runner.called("podman", "rm")


def test_an_outdated_container_is_replaced_and_old_images_removed(settings):
    runner = container_runner("running", "old")
    listed = f"localhost/a2ui-canvas:old\n{image_tag(settings)}\n"
    runner.responses[("podman", "images")] = CommandResult(0, listed)
    Container(runner, settings).apply()
    run = next(call for call in runner.calls if call[:2] == ["podman", "run"])
    assert f"{CONFIG_LABEL}={config_hash(settings, False)}" in run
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
    host = container_options(replace(settings, network=NetworkMode.HOST), False)
    assert "A2UI_HOST=127.0.0.1" in host
    published = container_options(replace(settings, network=NetworkMode.PUBLISHED, port=9000), False)
    assert "127.0.0.1:9000:9000" in published
    assert "host" not in published


def test_the_container_runs_as_the_owner_of_the_data_folder(settings):
    mac_or_linux = replace(settings, host_user="501:20")
    assert "keep-id:uid=1000,gid=1000" in container_options(mac_or_linux, rootless=True)
    rootful = container_options(mac_or_linux, rootless=False)
    assert rootful[rootful.index("--user") + 1] == "501:20"
    windows = container_options(replace(settings, host_user=None), rootless=False)
    assert not {"--user", "--userns"} & set(windows)


def test_the_data_folder_is_mounted_and_relabelled_only_where_asked(settings):
    assert f"{settings.data_dir}:/data" in container_options(settings, rootless=True)
    assert f"{settings.data_dir}:/data:Z" in container_options(replace(settings, relabel_data=True), rootless=True)
