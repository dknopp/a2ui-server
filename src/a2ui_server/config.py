"""Installer settings and the names of what it creates."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from a2ui_server.platforms import NetworkMode

# The checkout or installed plugin folder; app/ in it is what the image is built from.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_PORT = 8780
CONTAINER = "a2ui"
OLD_VOLUME = "a2ui_data"  # where the first installs kept surfaces
IMAGE_NAME = "localhost/a2ui-canvas"
CONFIG_LABEL = "a2ui-server.config"
MCP_SERVER_NAME = "a2ui"


def default_data_dir() -> Path:
    """Where surfaces are kept: $A2UI_SERVER_HOME, else ~/.a2ui-server."""
    configured = os.environ.get("A2UI_SERVER_HOME")
    return Path(configured).expanduser() if configured else Path.home() / ".a2ui-server"


def host_user() -> str | None:
    """This user as uid:gid; None on Windows, whose files have no such owner."""
    return f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else None


@dataclass(frozen=True)
class Settings:
    """Everything the steps need to know about the target setup."""

    port: int = DEFAULT_PORT
    network: NetworkMode = NetworkMode.HOST
    data_dir: Path = field(default_factory=default_data_dir)
    host_user: str | None = field(default_factory=host_user)
    relabel_data: bool = False  # give the data folder an SELinux label the container may use
    app_dir: Path = PROJECT_ROOT / "app"
    launch_agents_dir: Path = Path.home() / "Library" / "LaunchAgents"
    ready_timeout_seconds: float = 60.0

    @property
    def surfaces_dir(self) -> Path:
        """One JSON file per surface."""
        return self.data_dir / "surfaces"

    @property
    def page_url(self) -> str:
        """The page the user opens."""
        return f"http://127.0.0.1:{self.port}"

    @property
    def mcp_url(self) -> str:
        """The streamable-HTTP MCP endpoint."""
        return f"{self.page_url}/mcp"
