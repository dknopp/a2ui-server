# Patterns

Arguments for the `render` tool. Each example is complete and valid: copy one and change it.

## Dashboard

Stats across the top, charts in a Grid that wraps on narrow windows, then the detail table.

```json
{
  "surface_id": "service-health",
  "title": "Service health, last 7 days",
  "components": [
    {"id": "root", "component": "Column", "children": ["stats", "charts", "incidents"]},
    {"id": "stats", "component": "Grid", "minWidth": 180, "children": ["requests", "errors", "spend"]},
    {"id": "requests", "component": "Stat", "label": "Requests", "value": {"@path": "/totals/requests"}, "format": "compact", "delta": "+12% vs the week before", "tone": "good"},
    {"id": "errors", "component": "Stat", "label": "Error rate", "value": {"@path": "/totals/errorRate"}, "format": "percent"},
    {"id": "spend", "component": "Stat", "label": "Spend", "value": {"@path": "/totals/spend"}, "format": "usd"},
    {"id": "charts", "component": "Grid", "minWidth": 380, "children": ["traffic", "regions"]},
    {"id": "traffic", "component": "Chart", "kind": "line", "title": "Requests per day", "data": {"@path": "/days"}, "x": "day", "series": [{"key": "api", "label": "API"}, {"key": "web", "label": "Web"}]},
    {"id": "regions", "component": "Chart", "kind": "horizontalBar", "title": "Requests by region", "data": {"@path": "/regions"}, "x": "region", "series": [{"key": "requests", "label": "Requests"}]},
    {"id": "incidents", "component": "Table", "title": "Incidents", "columns": [{"key": "what", "label": "What"}, {"key": "minutes", "label": "Minutes"}, {"key": "date", "label": "Date", "format": "date"}], "rows": {"@path": "/incidents"}}
  ],
  "data": {
    "totals": {"requests": 482130, "errorRate": 0.0042, "spend": 1284.5},
    "days": [{"day": "Mon", "api": 41000, "web": 22000}, {"day": "Tue", "api": 45500, "web": 23100}],
    "regions": [{"region": "US East", "requests": 260000}, {"region": "EU West", "requests": 222130}],
    "incidents": [{"what": "Login timeouts", "minutes": 14, "date": "2026-03-02"}]
  }
}
```

Refresh it with `update`: `{"surface_id": "service-health", "data": [{"path": "/totals/requests", "value": 491200}]}`.

## Report

Prose with evidence next to it. Use Text for the narrative (Markdown headings, lists, bold), and Tabs to keep an appendix out of the way.

```json
{
  "surface_id": "dependency-report",
  "title": "Dependency review",
  "components": [
    {"id": "root", "component": "Column", "children": ["summary", "chart", "tabs"]},
    {"id": "summary", "component": "Text", "text": "**Two packages need attention.** Everything else is within one major version."},
    {"id": "chart", "component": "Chart", "kind": "bar", "title": "Packages by how far behind they are", "data": {"@path": "/age"}, "x": "behind", "series": [{"key": "count", "label": "Packages"}], "height": 220},
    {"id": "tabs", "component": "Tabs", "tabs": [{"title": "Needs attention", "child": "urgent"}, {"title": "Method", "child": "method"}]},
    {"id": "urgent", "component": "Table", "columns": [{"key": "name", "label": "Package"}, {"key": "from", "label": "Installed"}, {"key": "to", "label": "Latest"}, {"key": "why", "label": "Why it matters"}], "rows": {"@path": "/urgent"}},
    {"id": "method", "component": "Text", "text": "## Method\n\n- Read the lockfile\n- Compared each version with the registry"}
  ],
  "data": {
    "age": [{"behind": "Current", "count": 31}, {"behind": "Minor", "count": 12}, {"behind": "Major", "count": 2}],
    "urgent": [{"name": "example-http", "from": "1.4.0", "to": "3.0.1", "why": "Security fixes stopped at 2.x"}]
  }
}
```

## Form

Every input is bound to a path in `data`. The button's action arrives with all of `data`, so `context` is only for extras. The check disables the button until the name is filled in.

```json
{
  "surface_id": "new-project",
  "title": "New project",
  "components": [
    {"id": "root", "component": "Card", "child": "fields"},
    {"id": "fields", "component": "Column", "children": ["name", "language", "start", "tests", "buttons"]},
    {"id": "name", "component": "TextField", "label": "Name", "value": {"@path": "/project/name"}, "placeholder": "my-project"},
    {"id": "language", "component": "ChoicePicker", "label": "Language", "displayStyle": "chips", "options": [{"label": "Python", "value": "python"}, {"label": "TypeScript", "value": "typescript"}], "value": {"@path": "/project/language"}},
    {"id": "start", "component": "DateTimeInput", "label": "Start date", "enableDate": true, "value": {"@path": "/project/start"}},
    {"id": "tests", "component": "CheckBox", "label": "Set up tests", "value": {"@path": "/project/tests"}},
    {"id": "buttons", "component": "Row", "children": ["create", "cancel"]},
    {"id": "create", "component": "Button", "variant": "primary", "child": "create_label", "action": {"event": {"name": "create_project"}}, "@checks": [{"condition": {"@call": "required", "args": {"value": {"@path": "/project/name"}}}, "message": "Enter a name"}]},
    {"id": "create_label", "component": "Text", "text": "Create project"},
    {"id": "cancel", "component": "Button", "child": "cancel_label", "action": {"event": {"name": "cancel"}}},
    {"id": "cancel_label", "component": "Text", "text": "Cancel"}
  ],
  "data": {"project": {"name": "", "language": ["python"], "start": "", "tests": true}}
}
```

## Review queue

The user ticks rows, then picks what happens to them. `selected` holds the `rowKey` values of the ticked rows.

```json
{
  "surface_id": "stale-branches",
  "title": "Stale branches",
  "components": [
    {"id": "root", "component": "Column", "children": ["intro", "branches", "buttons"]},
    {"id": "intro", "component": "Text", "text": "Merged more than 30 days ago. Untick any you want to keep."},
    {"id": "branches", "component": "Table", "title": "Branches", "rowKey": "name", "columns": [{"key": "name", "label": "Branch"}, {"key": "merged", "label": "Merged", "format": "date"}, {"key": "author", "label": "Author"}], "rows": {"@path": "/branches"}, "selected": {"@path": "/selected"}},
    {"id": "buttons", "component": "Row", "children": ["delete", "keep"]},
    {"id": "delete", "component": "Button", "variant": "primary", "child": "delete_label", "action": {"event": {"name": "delete_branches", "context": {"branches": {"@path": "/selected"}}}}},
    {"id": "delete_label", "component": "Text", "text": "Delete ticked branches"},
    {"id": "keep", "component": "Button", "child": "keep_label", "action": {"event": {"name": "keep_all"}}},
    {"id": "keep_label", "component": "Text", "text": "Keep them all"}
  ],
  "data": {
    "branches": [{"name": "fix/login", "merged": "2026-01-10", "author": "Ada"}, {"name": "docs/api", "merged": "2026-01-22", "author": "Lin"}],
    "selected": ["fix/login", "docs/api"]
  }
}
```

## Task board

Work in any task system: Jira, GitHub or GitLab issues, a support queue, a to-do list. A `Board` shows each item as a card in the lane for its stage, colored by the lane.

- Start with these lanes, and rename, drop or add some to fit the system's own stages. "Needs review" means it needs the user: something to approve, merge or decide. "Blocked" is stuck until something changes; work that only waits its turn is "To do". Give the reason in the summary.
- Lead with a headline that says what needs the user, then the board.
- Keep `summary` to one short sentence: what it does, or what it waits for. Use `tag` for the one thing to notice, such as "Ready to merge", and link the ticket and pull request.
- **Move a card with a one-item `update`, not another `render`.** It costs a line instead of the whole board, and open pages show it right away. Send the headline in the same call if it changed. To add a card, set the index after the last one.
- A lane shows its first few cards and a count, so put the most urgent items first in `items`.
- An item whose `lane` matches no lane appears under "Other", so nothing gets lost.
- Say in the note when the data was read and what was left out.

```json
{
  "surface_id": "task-board",
  "title": "Tasks",
  "components": [
    {"id": "root", "component": "Column", "children": ["headline", "board", "note"]},
    {"id": "headline", "component": "Text", "text": {"@path": "/headline"}},
    {"id": "board", "component": "Board", "items": {"@path": "/items"}, "lanes": [
      {"key": "todo", "label": "To do"},
      {"key": "doing", "label": "In progress", "tone": "active"},
      {"key": "blocked", "label": "Blocked", "tone": "critical"},
      {"key": "review", "label": "Needs review", "tone": "warning"},
      {"key": "done", "label": "Done", "tone": "good", "folded": true}
    ]},
    {"id": "note", "component": "Text", "variant": "caption", "text": {"@path": "/note"}}
  ],
  "data": {
    "headline": "**2 tasks need your review and 1 is blocked on a decision.** 2 more are moving.",
    "items": [
      {"key": "WEB-41", "title": "Remember the last filter", "lane": "review", "tag": "Ready to merge", "summary": "Keeps the filter when you come back to the list.", "links": [{"label": "PR 128", "url": "https://git.example.com/web/pull/128"}, {"label": "Ticket", "url": "https://tickets.example.com/WEB-41"}]},
      {"key": "WEB-44", "title": "Fix the date format", "lane": "review", "tag": "Plan to approve", "summary": "One format everywhere. Nothing is built yet.", "links": [{"label": "Ticket", "url": "https://tickets.example.com/WEB-44"}]},
      {"key": "MOB-12", "title": "Offline mode", "lane": "blocked", "tag": "Needs an answer", "summary": "How long should offline data be kept?", "links": [{"label": "Ticket", "url": "https://tickets.example.com/MOB-12"}]},
      {"key": "WEB-46", "title": "Speed up search", "lane": "doing", "summary": "Adding an index. Ada started it today."},
      {"key": "MOB-15", "title": "Dark theme", "lane": "doing", "summary": "Screens are done, icons are left."},
      {"key": "MOB-17", "title": "Share a saved list", "lane": "todo", "summary": "Starts once MOB-12 is done."},
      {"key": "WEB-39", "title": "Move to the new login page", "lane": "done", "links": [{"label": "PR 121", "url": "https://git.example.com/web/pull/121"}]}
    ],
    "note": "Read from the ticket system on March 5, 2026 at 14:10. It doesn't refresh by itself. Tasks closed before March are left out."
  }
}
```

When WEB-41 is merged: `{"surface_id": "task-board", "data": [{"path": "/items/0/lane", "value": "done"}, {"path": "/items/0/tag", "value": null}, {"path": "/headline", "value": "**1 task needs your review and 1 is blocked on a decision.** 2 more are moving."}]}`.

## Work summary

What the user has been working on over a day, week or month. You curate it from whatever records exist: work logs, notes, commits, tickets, calendar, this conversation. It shows what you know of, not everything they did, so say where it came from.

- Group by project or area. Merge entries about the same thing, and write outcomes ("Cut page load to 1.8 s") rather than activity ("Worked on performance").
- Write the stand-up so the user can read it aloud to their team or manager: first person, full sentences, about 150 words. Say what each project is for and what changed, without ticket numbers or tool names. End with what is next and what they are waiting on, or that nothing is blocked. Rewrite it whenever the rest of the page changes.
- Give each main project a card saying where it stands, up to about six. Put the rest in the table.
- Count only what the records show. Never estimate hours, and don't present the counts as a measure of productivity.
- List as open only what the records leave open. Mark anything you inferred as "probably".
- In the note, name the sources, the dates covered and any gaps, such as days with no records. No record doesn't mean no work.
- Leave out a section that would be empty, and anything private the user wouldn't want on a screen.

```json
{
  "surface_id": "work-summary",
  "title": "What I've been working on",
  "components": [
    {"id": "root", "component": "Column", "children": ["headline", "stats", "standup", "projects_head", "projects", "activity", "done", "details", "note"]},
    {"id": "headline", "component": "Text", "text": {"@path": "/headline"}},
    {"id": "stats", "component": "Grid", "minWidth": 170, "children": ["finished", "areas", "decided", "open"]},
    {"id": "finished", "component": "Stat", "label": "Finished", "value": {"@path": "/totals/finished"}},
    {"id": "areas", "component": "Stat", "label": "Projects touched", "value": {"@path": "/totals/projects"}},
    {"id": "decided", "component": "Stat", "label": "Decisions made", "value": {"@path": "/totals/decisions"}},
    {"id": "open", "component": "Stat", "label": "Still open", "value": {"@path": "/totals/open"}},
    {"id": "standup", "component": "Card", "child": "standup_body"},
    {"id": "standup_body", "component": "Column", "children": ["standup_head", "standup_parts"]},
    {"id": "standup_head", "component": "Text", "text": "### Stand-up"},
    {"id": "standup_parts", "component": "Column", "children": {"componentId": "standup_part", "path": "/standup"}},
    {"id": "standup_part", "component": "Text", "text": {"@path": "text"}},
    {"id": "projects_head", "component": "Text", "text": "## Where things stand"},
    {"id": "projects", "component": "Grid", "minWidth": 300, "children": {"componentId": "project", "path": "/projects"}},
    {"id": "project", "component": "Card", "child": "project_body"},
    {"id": "project_body", "component": "Column", "children": ["project_state", "project_text", "project_next"]},
    {"id": "project_state", "component": "Badge", "text": {"@path": "state"}},
    {"id": "project_text", "component": "Text", "text": {"@call": "formatString", "args": {"value": "### ${name}\n\n${summary}"}}},
    {"id": "project_next", "component": "Text", "text": {"@call": "formatString", "args": {"value": "**Next:** ${next}"}}},
    {"id": "activity", "component": "Chart", "kind": "stackedBar", "title": "Things finished per day", "data": {"@path": "/days"}, "x": "day", "series": [{"key": "website", "label": "Website"}, {"key": "report", "label": "Client report"}, {"key": "hiring", "label": "Hiring"}], "height": 220},
    {"id": "done", "component": "Table", "title": "Finished", "columns": [{"key": "date", "label": "Date", "format": "date"}, {"key": "project", "label": "Project"}, {"key": "what", "label": "What"}], "rows": {"@path": "/finished"}},
    {"id": "details", "component": "Tabs", "tabs": [{"title": "Still open", "child": "open_table"}, {"title": "Decisions", "child": "decision_table"}, {"title": "Lessons", "child": "lessons"}]},
    {"id": "open_table", "component": "Table", "columns": [{"key": "project", "label": "Project"}, {"key": "kind", "label": "Kind"}, {"key": "what", "label": "What"}], "rows": {"@path": "/open"}},
    {"id": "decision_table", "component": "Table", "columns": [{"key": "date", "label": "Date", "format": "date"}, {"key": "project", "label": "Project"}, {"key": "what", "label": "Decision"}, {"key": "why", "label": "Why"}], "rows": {"@path": "/decisions"}},
    {"id": "lessons", "component": "Text", "text": {"@path": "/lessons"}},
    {"id": "note", "component": "Text", "variant": "caption", "text": {"@path": "/note"}}
  ],
  "data": {
    "headline": "**Mostly the website this week: it's on the new host and loads in under 2 seconds.** The client report is drafted but waiting on figures.",
    "totals": {"finished": 6, "projects": 3, "decisions": 2, "open": 4},
    "standup": [
      {"text": "Most of my week went into the website. It's on the new host now, and pages load in under two seconds instead of four. The contact form had stopped working after the move, so I fixed that too."},
      {"text": "I also drafted the findings for the client report, and started on hiring by writing the interview questions."},
      {"text": "**Next:** turn off the old host, and agree on who does the interviews."},
      {"text": "**Waiting on:** cost figures from finance. The report can't be finished without them."}
    ],
    "projects": [
      {"name": "Website", "state": "On track", "summary": "Moved to the new host, made faster, and the contact form works again.", "next": "Turn off the old host"},
      {"name": "Client report", "state": "Waiting on someone", "summary": "Findings are drafted. The cost section needs figures from finance.", "next": "Add the costs once they arrive"},
      {"name": "Hiring", "state": "Just started", "summary": "Interview questions are written.", "next": "Agree on who interviews"}
    ],
    "days": [{"day": "Mon", "website": 1, "report": 0, "hiring": 0}, {"day": "Tue", "website": 1, "report": 1, "hiring": 0}, {"day": "Wed", "website": 1, "report": 0, "hiring": 0}, {"day": "Thu", "website": 0, "report": 1, "hiring": 0}, {"day": "Fri", "website": 0, "report": 0, "hiring": 1}],
    "finished": [
      {"date": "2026-03-06", "project": "Hiring", "what": "Wrote the interview questions"},
      {"date": "2026-03-05", "project": "Client report", "what": "Drafted the findings"},
      {"date": "2026-03-04", "project": "Website", "what": "Fixed the contact form"},
      {"date": "2026-03-03", "project": "Website", "what": "Cut page load from 4.1 s to 1.8 s"},
      {"date": "2026-03-03", "project": "Client report", "what": "Cleaned up the survey data"},
      {"date": "2026-03-02", "project": "Website", "what": "Moved the site to the new host"}
    ],
    "open": [
      {"project": "Client report", "kind": "Blocked", "what": "Cost figures from finance"},
      {"project": "Website", "kind": "Next step", "what": "Turn off the old host"},
      {"project": "Hiring", "kind": "Next step", "what": "Agree on who interviews"},
      {"project": "Hiring", "kind": "Question", "what": "Is the role remote?"}
    ],
    "decisions": [
      {"date": "2026-03-02", "project": "Website", "what": "Keep the old host for two weeks", "why": "Easy to switch back"},
      {"date": "2026-03-05", "project": "Client report", "what": "Lead with costs", "why": "It's what the client asked about"}
    ],
    "lessons": "- Test the contact form after every move: it failed silently for two days.\n- Ask finance for figures a week ahead.",
    "note": "March 2 to 6, 2026, from work logs and commits. Meetings and anything not written down aren't included."
  }
}
```

## Repeating a layout per item

Tables cover most lists. For cards, give `children` a template instead of ids. Inside the template, a path without a leading slash is relative to the item.

```json
{
  "surface_id": "releases",
  "title": "Releases",
  "components": [
    {"id": "root", "component": "Grid", "minWidth": 280, "children": {"componentId": "release", "path": "/releases"}},
    {"id": "release", "component": "Card", "child": "release_body"},
    {"id": "release_body", "component": "Column", "children": ["release_name", "release_done"]},
    {"id": "release_name", "component": "Text", "text": {"@call": "formatString", "args": {"value": "**${name}**, due ${due}"}}},
    {"id": "release_done", "component": "Meter", "label": "Done", "value": {"@path": "done"}}
  ],
  "data": {"releases": [{"name": "2.4", "due": "March", "done": 80}, {"name": "2.5", "due": "April", "done": 15}]}
}
```
