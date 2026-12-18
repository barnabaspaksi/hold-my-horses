# Goal planning

Concise plan for the work loop. Code lives under `src/coach/work/`. The coach
reads this picture on every turn; the UI shows it beside the conversation.

## Why this loop

A person wearing many hats cannot cheaply see what changed, which tasks are
still open, and what to do next. Seniors used to do that by watching the work.
The coach does it from the local repository and the notes vault, at a single
developer volume (about 100 changed files a week).

## What it reads

- **Projects** under `COACH_WORKSPACE` (default: the current folder). A folder
  of git repos is treated as several projects; a single repo is one project.
- **Obsidian notes** under `COACH_NOTES` (comma-separated vault paths). If that
  is empty, the coach looks for folders that contain `.obsidian` a few levels
  under the home folder and Documents. If none are found, it reads the demo
  vault in `src/coach/demo/vault`.
- File dates: git commit time when the file is tracked, otherwise the
  filesystem modified time. Note frontmatter `updated` or `date` can move the
  touch time forward.

No MCP server is required. The vault and the repos are local files, which keeps
the data in house and lets tests run offline. An MCP adapter can be added later
as another context source if a machine exposes notes only that way.

## Refresh

`coach plan` and the UI refresh do the same thing:

1. Walk projects and vaults. Skip `.git`, `.obsidian`, dependency folders, and
   `data/`.
2. Re-read a file only when its size or modified time changed. Unchanged files
   reuse the stored title, summary, links, and tasks.
3. Extract open work: markdown checkboxes (`[ ]`, `[~]`, `[!]`), and `TODO` /
   `FIXME` lines in code. Obsidian `[[links]]` become graph edges.
4. Compact. The index keeps one short record per file. The coaching prompt gets
   a digest capped near 2,000 characters: projects, the newest changes, open
   tasks, the recommended next step, quiet high-potential areas, and one next
   concept. Area counts cover the rest when a week exceeds the file budget.
5. Store the digest in SQLite. A later turn reuses it until a watched file
   changes or the digest is older than `COACH_PLAN_MAX_AGE_MINUTES` (default 15).

A full re-read of a few thousand small files is acceptable. The incremental
path is what keeps a normal week cheap.

## Next step

Rank, then keep three actions. The first is the recommendation:

1. A task already marked in progress, newest touch first.
2. An open task in a file touched inside the recent window (default 7 days),
   preferring tasks whose words match an active goal.
3. An open task sitting in a high-potential area.
4. If there is no active goal, propose a goal from the job pack, scored against
   recent work, and offer that as the step.

The next concept is one focus area from the job pack: the area that open tasks
or goals point at, and that recent files barely mention. If every area is
already in the recent work, pick the one mentioned least.

## Potential and recent, on the graph

The graph is the map beside the chat: projects, areas, recent files, open
tasks, goals, and note links. It stays small (about 70 nodes) by keeping recent
files, open tasks, goals, and the areas those belong to.

- **Recent** (amber glow): touched inside the recent window.
- **High potential** (teal ring): an area whose score is at least 2. Open tasks
  count more when the area has been quiet. An active goal that matches a quiet
  area adds weight. A well-linked note that neighbors have left behind adds a
  little. Recent motion alone does not make an area high potential.

A node can be both: work is moving, and something important is still open.

## Model reading

DeepSeek is the coach for every discussion. After the local digest is built,
the same model reads that digest and writes three lines: what the person is
working on, up to three topics worth discovering next, and why. Those lines go
back into the coaching prompt and onto the page. The offline `echo` provider
skips this step, so tests stay local. If the model call fails, the local plan
is still shown.

## What to study

The next concept is a topic. A study pick is a file or note:

- a file that changed recently and still has an open task
- a file where the next concept or an active goal already shows up
- a quiet note that other notes point at

Each pick says why, and what to look for. The coach reads those picks on the
next turn and uses them to shape the conversation. A file is named only as an
example of a concept. `coach study` prints them.

## Memory between sessions

The last 12 messages stay verbatim. Older turns fold into a local summary and
a few facts, so a later session still knows the goal and the last decision.
`coach memory` prints what was kept.

## Check-ins and decisions

Each active goal is due for a check-in after `COACH_CHECKIN_DAYS` (default 7),
counted from the last check-in or from the day the goal was created. The coach
asks in the chat, and a check-in can be saved from the progress strip, the goal
card, or a line that starts with `check-in:`. The chat shows the coaching-day
streak, the check-in streak, goals done, the check-in count, the average
self-rating, and whether the last two ratings went up, down, or stayed steady.

A decision said in the chat, and each check-in, is written as a markdown note
at the root of the passed folder: the first `folder:` or `vault:` in
`COACH_CONTEXT_SOURCES`, otherwise the `COACH_NOTES` vault. If the coach is
reading the demo vault, those notes go in `COACH_DATA_DIR/notes` so the sample
files stay unchanged. Notes stay inside the folder that receives them. See
[decisions/0008-vault-notes.md](decisions/0008-vault-notes.md).

## What the person sees

One page: the graph, the coaching conversation, and the goals panel. The panel
lists goals, accepts a new goal or a check-in, and shows the recommended next
step with its date. The work line also names the first study pick. Clicking a
node offers to ask the coach about that file, task, or goal.

Why a second session matters: [ADOPTION.md](ADOPTION.md).
