"""Show a surface in the user's own browser, in the tab that already has the canvas if there is one."""

from __future__ import annotations

import ctypes
import re
import webbrowser
from collections.abc import Callable
from pathlib import Path

from a2ui_server.canvas import request_show
from a2ui_server.platforms import OperatingSystem
from a2ui_server.runner import Runner

SURFACE_URL = re.compile(r"(http://127\.0\.0\.1:\d{1,5})/#/([a-z0-9-]+)")
FOCUS_TIMEOUT = 20
ASSOCIATED_EXECUTABLE = 2  # ASSOCSTR_EXECUTABLE


class NotASurfaceError(ValueError):
    """The address is not one the canvas gave out."""


def default_browser() -> str:
    """The program name of the Windows default browser, such as msedge; empty if unknown."""
    size = ctypes.c_ulong(1024)
    path = ctypes.create_unicode_buffer(size.value)
    ctypes.windll.shlwapi.AssocQueryStringW(0, ASSOCIATED_EXECUTABLE, "http", "open", path, ctypes.byref(size))
    return Path(path.value).stem.lower()


def focus_command(system: OperatingSystem, page_url: str, preferred: str) -> list[str] | None:
    """The command that switches to the canvas tab; None where no browser offers a way (Linux)."""
    folder = Path(__file__).parent
    if system is OperatingSystem.WINDOWS:
        options = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass"]
        return ["powershell", *options, "-File", str(folder / "focus_tab.ps1"), page_url, preferred]
    if system is OperatingSystem.MACOS:
        return ["osascript", "-l", "JavaScript", str(folder / "focus_tab.js"), page_url]
    return None


def show_surface(
    url: str,
    system: OperatingSystem,
    runner: Runner,
    open_url: Callable[[str], bool] = webbrowser.open,
    show: Callable[[str, str], None] = request_show,
) -> str:
    """Bring the surface at `url` in front of the user; returns what was done."""
    match = SURFACE_URL.fullmatch(url)
    if match is None:
        raise NotASurfaceError(f"not a canvas address: {url} (expected http://127.0.0.1:<port>/#/<surface-id>)")
    page_url, surface_id = match.groups()
    show(page_url, surface_id)  # also fails early if the canvas is down or has no such surface
    preferred = default_browser() if system is OperatingSystem.WINDOWS else ""
    command = focus_command(system, page_url, preferred)
    browser = runner.run(command, timeout=FOCUS_TIMEOUT).stdout.strip() if command else ""
    if browser:
        return f"Switched to the open canvas tab in {browser}."
    if open_url(url):
        return "Opened the canvas in the default browser."
    return f"No browser could be opened. Open {url} yourself."
