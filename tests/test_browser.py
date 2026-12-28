"""Showing a surface: reuse the open tab, otherwise open the default browser."""

from __future__ import annotations

import sys

import pytest
from conftest import FakeRunner

from a2ui_server import browser
from a2ui_server.browser import NotASurfaceError, focus_command, show_surface
from a2ui_server.platforms import OperatingSystem
from a2ui_server.runner import CommandResult, SubprocessRunner

URL = "http://127.0.0.1:8780/#/ops"


@pytest.fixture(name="opened")
def fixture_opened(monkeypatch):
    monkeypatch.setattr(browser, "default_browser", lambda: "msedge")
    return []


def show(system, runner, opened, url=URL):
    def open_url(address):
        opened.append(address)
        return True

    return show_surface(url, system, runner, open_url, lambda *_: None)


@pytest.mark.parametrize(
    ("system", "program"), [(OperatingSystem.WINDOWS, "powershell"), (OperatingSystem.MACOS, "osascript")]
)
def test_an_open_tab_is_reused_and_otherwise_one_is_opened(system, program, opened):
    found = FakeRunner({(program,): CommandResult(0, "chrome\n")})
    assert "chrome" in show(system, found, opened)
    assert not opened
    show(system, FakeRunner({(program,): CommandResult(0, "\n")}), opened)
    show(system, FakeRunner(), opened)  # the script itself failed
    assert opened == [URL, URL]


def test_linux_opens_the_default_browser(opened):
    runner = FakeRunner()
    show(OperatingSystem.LINUX, runner, opened)
    assert opened == [URL]
    assert not runner.calls


@pytest.mark.parametrize(
    "url", ["https://example.com/#/ops", "http://127.0.0.1:8780/", "http://127.0.0.1:8780/#/a b", "file:///etc/passwd"]
)
def test_only_canvas_addresses_are_opened(url, opened):
    with pytest.raises(NotASurfaceError):
        show(OperatingSystem.LINUX, FakeRunner(), opened, url)
    assert not opened


def test_the_scripts_exist():
    for system in (OperatingSystem.WINDOWS, OperatingSystem.MACOS):
        command = focus_command(system, "http://127.0.0.1:8780", "")
        assert any(browser.Path(part).is_file() for part in command)


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_the_windows_script_parses_and_the_default_browser_is_found():
    script = browser.Path(browser.__file__).parent / "focus_tab.ps1"
    parse = (
        "$problems = $null; [void][Management.Automation.Language.Parser]::ParseFile("
        f"'{script}', [ref]$null, [ref]$problems); $problems.Count"
    )
    assert SubprocessRunner().run(["powershell", "-NoProfile", "-Command", parse]).stdout.strip() == "0"
    assert browser.default_browser()
