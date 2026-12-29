# a2ui-server

Runs a local [A2UI](https://a2ui.org) page in Podman and connects Claude to it, so Claude can answer
with a dashboard, a report, a form or a review queue when that beats text. What you click or type
goes back to Claude.

A2UI is Google's open protocol for agent-made interfaces. Claude sends a JSON description of
components, never code, and the page draws it with React.

It's a Claude Code plugin (it also works in the Claude desktop app's Code tab) plus a command-line
installer, `a2ui-server`.

## Install

You need [Podman](https://podman.io) and [uv](https://docs.astral.sh/uv/):

| Platform | Setup |
|---|---|
| Windows | Podman Desktop, then `podman machine init --rootful --now` |
| macOS | `brew install podman uv` (or Podman Desktop), then `podman machine init --now` |
| Linux | Podman from your distribution; no machine needed |

Then add the plugin:

```
claude plugin marketplace add dknopp/a2ui-server
claude plugin install a2ui@a2ui-server
```

Start Claude, run `/a2ui:setup`, and restart Claude once it finishes. The page is at
<http://127.0.0.1:8780>.

| Skill | What it does |
|---|---|
| `/a2ui:show [what]` | Shows something on the page. Claude also uses it by itself when a UI fits better than text. |
| `/a2ui:setup [options]` | Checks, then installs or updates. Runs only when you type it. |
| `/a2ui:check [options]` | Reports what is in place and what would change. |
| `/a2ui:doctor [options]` | Checks everything, reads the server's log, and explains what is wrong. |

**Use Claude Sonnet 5.5 or newer.** Claude picks a page layout from the `show` skill, and in our tests Sonnet 5.5 and 5.6
did that every time. Haiku 5.5 sometimes skips the layout and makes a plainer page; running `/a2ui:show` yourself helps.

### Without the plugin

```
git clone https://github.com/dknopp/a2ui-server.git
cd a2ui-server
uv run a2ui-server            # install or update; changes only what is missing or different
uv run a2ui-server --check    # report what would change; change nothing
uv run a2ui-server --doctor   # --check plus the server's log; change nothing
```

`--data-dir` (or the `A2UI_SERVER_HOME` environment variable) keeps the surfaces somewhere else; to move
them, move the folder first. `--port` changes the port, `--network` how the container is reached, and `--skip-claude` leaves
Claude Code's configuration alone. Pass the same options every time: they aren't saved.
`--check` and `--doctor` exit with 0 if everything is in place, 1 if something would change, and 2
on a failure.

### Claude Desktop chat

Chats in the desktop app start local MCP servers as commands. Add this to
`claude_desktop_config.json` (Settings, Developer, Edit Config) and restart the app. It runs a small
bridge inside the container. If you changed the port, it follows.

```json
{
  "mcpServers": {
    "a2ui": {
      "command": "podman",
      "args": ["exec", "-i", "a2ui", "node", "server/stdio.ts"]
    }
  }
}
```

If the app can't find `podman`, use its full path. Chats get the tools but not the plugin's skills;
the tools carry their own instructions.

## What it sets up

1. **Podman:** installed and, on Windows and macOS, its machine is running.
2. **Image:** `localhost/a2ui-canvas:<hash of app/>`, built on your machine from [app](app). A changed
   source gives a new tag, so an update rebuilds it and removes the old one.
3. **Container:** `a2ui`, with a read-only file system, no capabilities, and one
   folder of yours mounted for the surfaces. It is recreated only when the image or its options change, and never if you have
   another container of that name.
4. **Surfaces folder:** `~/.a2ui-server/surfaces`, one JSON file per surface, outside the container and
   the Podman machine, so rebuilding or deleting either keeps them. On macOS the folder has to be one the
   machine shares, as your home folder is.
5. **Restart at boot:** `podman-restart.service` starts the container again. On macOS a launchd agent also
   starts the machine at login.
6. **Claude Code:** the MCP server `a2ui`, at user scope.

To remove it:

```
claude mcp remove a2ui --scope user
podman rm --force a2ui
```

Then delete `~/.a2ui-server` if you don't want the surfaces any more.

## Using the page

![The canvas: a searchable list of surfaces on the left, two of them pinned, and a "What I've been working on" page with totals, a stand-up and a card per project](docs/canvas.png)

The list on the left holds every surface Claude has made for you. The page beside it updates as Claude works.

### Opening it

`/a2ui:show` opens the page in your default browser. If a browser already has the canvas open, it switches to that
tab instead, looking in the default browser first (Windows: Chrome, Edge, Firefox, Brave, Vivaldi, Opera; macOS:
Chrome, Safari, Edge, Brave, Vivaldi, after you allow it once). Linux has no common way to switch tabs, so there it
always opens a new one.

### Finding, pinning and naming surfaces

The box above the surface list searches by name. Point at a surface in the list to pin, rename or delete it.
Renaming changes only the name: the link and the file stay the same. Your name stays when Claude renders
the surface again; ask Claude to rename it if you want it to.

Pinned surfaces stay at the top. Every Claude session that connects is told which surfaces are pinned and asked to
refresh the ones its work affects, such as a "What I've been working on" page. A session learns this when it starts,
so pins made later reach it only when it lists the surfaces.

Drag the sidebar's edge to resize it (double-click resets it), or hide it with the button at its top. Each browser
remembers its own layout.

## How it works

```
Claude ── MCP (/mcp) ──> server ── A2UI messages (/api/events) ──> page
       <─ wait_for_action ─┘    <── clicks and form data (/api/actions) ──┘
```

One Node process serves the page, the event stream and the MCP endpoint. Every surface goes through
A2UI's own message processor, in strict mode, before it is shown, so a mistake comes back to Claude
as an error instead of reaching you as a blank page.

The catalog is A2UI's basic one plus seven components it lacks: `Grid`, `Stat`, `Chart`, `Table`,
`Badge`, `Meter` and `Board`.

| Tool | What it does |
|---|---|
| `components` | How to write components, and the catalog |
| `render` | Creates or replaces a surface |
| `update` | Changes components or data in place; what you have typed stays |
| `wait_for_action` | Returns what you did, waiting if you haven't acted yet |
| `list_surfaces`, `read_surface`, `delete_surface` | Manage what is on the page |

## Security

- The server listens only on this machine. It refuses requests whose `Host` or `Origin` isn't its own
  address, so other websites can't reach it through your browser.
- There is no login: any program running as you, or another user of this computer, can read and
  change the surfaces. They are stored unencrypted, so don't put secrets on them.
- The page's content security policy blocks loading or sending anything elsewhere, including remote
  images. A link opens only when you click it.
- `npm audit` reports GHSA-mrhx-c7xc-m3w5 in zod 3, a memory-exhaustion bug. `@a2ui/web_core` 0.19.1
  requires zod 3. Only local callers can reach it, and request bodies are limited to 8 MB. Update when
  A2UI moves to zod 4.

## Why it is set up this way

- **No compose:** there is one container, so `podman run` is enough, and macOS and Linux users don't
  need a compose provider.
- **Host networking on Windows, a published port on macOS:** Podman's rootful WSL
  machine doesn't forward published ports to Windows, and the macOS machine forwards only those.
- **MCP registration in the installer, not the plugin:** a plugin's `.mcp.json` would fix the port.

## Development

```
uv sync && uv run pytest -q && uv run pre-commit run --all-files
cd app && npm ci && npm run typecheck && npm test && npm run build && npm start
```

`npm start` serves the page on port 8780 unless `A2UI_PORT` is set.

| Path | What |
|---|---|
| `src/a2ui_server/` | the installer: `cli.py` (steps and options), `podman.py` (image, container), `server_steps.py` (is it answering?), `storage.py` (surfaces folder), `claude.py` (MCP registration), `machine.py` and `launch_agent.py` (the Podman machine), `browser.py` (opening the page) |
| `app/shared/` | component schemas and the page's protocol, used by both sides |
| `app/server/` | `surfaces.ts` (validation), `store.ts` (state, files), `mcp.ts` (tools), `http.ts`, `stdio.ts` |
| `app/web/` | the React page |
| `skills/show/references/patterns.md` | examples Claude copies; `npm test` checks each one renders |

## License

[MIT](LICENSE). Use it for anything, commercial or not.

If it saves you some time and you'd like to say thanks, buy me a beer or a coffee: find me at
[dknopp on GitHub](https://github.com/dknopp). Entirely optional.

A2UI itself and the other libraries it uses keep their own licenses.
