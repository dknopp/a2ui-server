---
description: Install or update the A2UI canvas (Podman image and container, MCP registration) by running the a2ui-server installer.
argument-hint: "[a2ui-server options, e.g. --port 8781]"
disable-model-invocation: true
allowed-tools: Bash(uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server *)
---

Set up the local A2UI canvas with a2ui-server. The options the user gave: `$ARGUMENTS`

## Step 1: what would change

a2ui-server has already checked the setup with those options in `--check` mode, which changes nothing:

!`uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server --check $ARGUMENTS 2>&1 || true`


If the last line says everything is in place, tell the user so, give them the page's address, and stop.

If a step failed, explain the failure and its fix, then stop.

## Step 2: confirm disruptive changes

Say in plain words what will change. Ask the user to confirm first only if:

- **Podman machine** would be started: other containers set to restart will start with it.
- **Claude Code MCP server** would be re-registered from another address: something else may be using the name `a2ui`.

Recreating the container needs no confirmation: the page is gone for a few seconds, and its surfaces are kept.

## Step 3: install

Run the installer with the Bash tool, with the same options and a 10-minute timeout. The first run builds the image, which can take a few minutes.

```
uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server $ARGUMENTS
```

## Step 4: report

- Summarize what changed (`done` lines) and any `warn` lines, with their fixes. Give the page's address.
- If a step failed, explain it and suggest `/a2ui:doctor`.
- If the **Claude Code MCP server** step changed, tell the user to restart Claude: MCP servers are only picked up at startup.
