# Guiding star curriculum

A guiding star is a long aim: FIRE, founding a SaaS company, a role at Google.
It stays in the background of coaching. The weekly plan still follows recent
work. The curriculum connects the two.

## Layers

| Layer | Kind | Atomic? | Meaning |
|---|---|---|---|
| Guiding star | `star` | no | The long aim |
| Roadmap goal | `roadmap` | no | A rough milestone, still larger than a week of tasks |
| Step | `step` | no | A piece of a roadmap goal, still larger than one action |
| Unit | `atomic` | yes | One concept to understand, one place to find it, or one application |

`atomic` is the flag a client should trust. Composed nodes can be zoomed.
`GET /api/curriculum/nodes/{id}` returns the node and its children, and creates
the children the first time a composed node is opened.

## Path for a later animation

`POST /api/curriculum/star` with `title` and optional `why` replaces the tree
with the star and a rough roadmap. `GET /api/curriculum/path` returns:

- `ideas`: current goals, study picks, recent files, open tasks, and the next concept
- `steps_ahead`: the unfinished roadmap, from the current goal to the star
- `next_atomic`: the unit to do next
- `edges`: idea-to-step links, then the chain toward the star

The next unit is the first unfinished atomic task of the current roadmap goal,
in path order. After that unit is done, the path names the following unit, then
the next goal, until the star is reached. Recent work still appears as links on
matching nodes. `coach star "FIRE"` sets the same tree from the terminal.

## Personalized layers and done from the chat (ADR 0007)

With a real model, `RoadmapWriter` (`personalize.py`) writes the roadmap when the star is
set, and a stretch's steps with their units the first time it is opened. It sees the star,
the path above, other stretches, what is done, and `Coach.roadmap_context()`. Without a
model, or when the answer does not parse, fixed titles are used that read on their own.
Marking a stretch or step done (for example "I know this") marks everything below it done.
After each chat turn, `understanding.py` marks items done that the person clearly showed.

## What this does not do

The page animation, the zoom gesture, and the visual layout are left to the UI.
This backend only prepares the nodes, the flags, and the path.

On the chat goal map, a click on a goal or task asks `GET /api/map/focus`.
That call opens the matching curriculum node and returns the unfinished mini
steps still needed to reach it, plus the extra circles to draw around the goal.
