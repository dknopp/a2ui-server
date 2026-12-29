"""The Claude Code plugin files: manifests and skills."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parents[1]
SKILLS = REPOSITORY / "skills"
INJECTED_COMMAND = re.compile(r"!`([^`]+)`")
INSTALLER = 'uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server'


def manifest(name: str) -> dict:
    return json.loads((REPOSITORY / ".claude-plugin" / name).read_text(encoding="utf-8"))


def project() -> dict:
    return tomllib.loads((REPOSITORY / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def frontmatter(skill: str) -> tuple[dict[str, str], str]:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    _, header, body = text.split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in header.strip().splitlines())
    return fields, body


def test_versions_and_licenses_agree():
    package = json.loads((REPOSITORY / "app" / "package.json").read_text(encoding="utf-8"))
    plugin = manifest("plugin.json")
    assert plugin["version"] == project()["version"] == package["version"]
    assert plugin["license"] == project()["license"] == package["license"] == "PolyForm-Noncommercial-1.0.0"
    assert f"version: '{plugin['version']}'" in (REPOSITORY / "app/server/mcp.ts").read_text(encoding="utf-8")


def test_marketplace_lists_this_plugin():
    entries = manifest("marketplace.json")["plugins"]
    assert [(entry["name"], entry["source"]) for entry in entries] == [(manifest("plugin.json")["name"], "./")]


@pytest.mark.parametrize(("skill", "mode"), [("setup", "--check"), ("check", "--check"), ("doctor", "--doctor")])
def test_injected_commands_only_report(skill, mode):
    fields, body = frontmatter(skill)
    assert INSTALLER in fields["allowed-tools"]
    commands = INJECTED_COMMAND.findall(body)
    assert commands
    assert all(command.startswith(f"{INSTALLER} {mode} ") for command in commands)


def test_only_setup_is_kept_from_the_model():
    hidden = [skill.name for skill in SKILLS.iterdir() if "disable-model-invocation" in frontmatter(skill.name)[0]]
    assert hidden == ["setup"]


def test_show_may_use_every_tool_but_delete():
    source = (REPOSITORY / "app/server/mcp.ts").read_text(encoding="utf-8")
    tools = set(re.findall(r"registerTool\(\s*'(\w+)'", source))
    listed = [tool.strip() for tool in frontmatter("show")[0]["allowed-tools"].split(",")]
    assert f"Bash({INSTALLER} --open *)" in listed
    allowed = {tool.removeprefix("mcp__a2ui__") for tool in listed if tool.startswith("mcp__")}
    assert allowed == tools - {"delete_surface"}
