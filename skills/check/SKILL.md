---
description: Check the A2UI canvas setup (Podman, image, container, MCP registration) without changing anything. Use when the user asks whether the A2UI canvas or a2ui-server is set up, running or up to date, or runs /a2ui:check.
argument-hint: "[a2ui-server options, e.g. --port 8781]"
allowed-tools: Bash(uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server *)
---

a2ui-server has already checked the setup in `--check` mode, which changes nothing. Its output:

!`uv run --quiet --project "${CLAUDE_PLUGIN_ROOT}" a2ui-server --check $ARGUMENTS 2>&1 || true`


Summarize it for the user in a few lines:

- Say whether everything is in place, and give the page's address if it is running.
- List each `todo` step and what installing would change. Each `skip` step is checked only after those changes, so say that rather than treating it as a problem.
- Explain each `warn` and `FAIL` in plain words, with the fix the output gives.

Don't run anything else. If something would change, suggest `/a2ui:setup`. If a step failed or the cause isn't clear, suggest `/a2ui:doctor`.
