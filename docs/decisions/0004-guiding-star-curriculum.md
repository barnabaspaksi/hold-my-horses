# ADR 0004: Guiding star as a zoomable curriculum

- Status: accepted
- Date: 2026-12-18

## Context

Near-term goals and the work plan say what to do this week. A longer aim, such
as FIRE, founding a company, or a role at Google, needs many steps and should
stay in the background. A later animation will move from the ideas the person
already has to that star. The animation is a UI task. The backend has to
prepare the path, the zoom levels, and the next unit of work.

## Decision

Store a curriculum tree in SQLite. The root is the guiding star. Under it sit
rough roadmap goals. Those goals are composed: they are larger than one sitting
of work. Zooming a composed node creates the next layer. A leaf is atomic, for
example understanding one concept or applying it once.

The next atomic unit is scored for two things at once: it belongs to the
current unfinished roadmap goal, and it overlaps recent files, notes, tasks, or
study picks. A later roadmap goal can be opened early when recent work already
touches it.

`GET /api/curriculum/path` returns the star, the current ideas, the steps still
ahead, the next atomic unit, and the edges a client can animate. No animation
is drawn here.

## Consequences

- Setting a star writes only the rough roadmap. Smaller units appear on zoom
  or when the path is prepared.
- The coach prompt includes the star on every turn once one is set.
- Templates cover FIRE, a SaaS company, and a role change. Any other star gets
  a generic four-goal roadmap.
