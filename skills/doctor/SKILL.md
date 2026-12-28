---
description: Diagnose problems with the A2UI canvas - the container, its log, the MCP endpoint and its registration. Use when the A2UI page doesn't load, the a2ui tools are missing or fail, or the user runs /a2ui:doctor.
argument-hint: "[a2ui-server options, e.g. --port 8781]"
allowed-tools: Bash(uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server *), Bash(podman logs *), Bash(podman ps *)
---

a2ui-server has already run in `--doctor` mode: every normal check, then the server's log. It changes nothing, and it keeps going past a failure so later checks can explain it. Its output:

!`uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server --doctor $ARGUMENTS 2>&1 || true`


Explain the findings to the user, the most serious first:

1. For each `FAIL` and `warn`, say what it means and the likely cause, and give the fix as a command or a short step. Use what the output says. If the log has errors, you may read more with `podman logs --tail 200 a2ui` and `podman ps -a`.
2. For each `todo` step, say that `/a2ui:setup` would fix it.
3. If every step is `ok` but this session has no `a2ui` tools, the server was registered after Claude started: tell the user to restart Claude.

Change nothing yourself: don't edit config files, restart containers or run the installer. Wait for the user to choose a fix.
