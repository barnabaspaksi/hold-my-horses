# ADR 0002: Learning graph

- Status: accepted
- Date: 2026-12-18

## Context
The user tells the coach what they want to learn. We want to show that as a graph:
one orb per topic, links between related topics, and topics studied often and
recently highlighted. The coach (chat) and the graph page are built by different
people, so they need a small, stable contract.

## Decision
- **Data:** tables `graph_topics`, `graph_links`, `graph_sessions` in the same SQLite
  file as the rest (`Settings.db_path`). SQL stays in `store.py` (`GraphStore`, separate
  from `Store` so the graph can notify listeners and be used from worker threads).
- **Strength:** each study session has a weight (1 ordinary, up to 5) that halves every
  14 days; strength is the sum, `level = 1 - e^(-strength/3)` maps it to 0..1. A status
  word (Not started, Building, Strong, Fading) goes with it so nothing relies on colour.
- **Contract with the coach:** four LLM tools in `coach.graph.tools`
  (`add_learning_topic`, `log_learning`, `link_topics`, `get_learning_graph`), addressed
  by topic name, and `handle(store, name, args)` which never raises on bad input.
- **Page:** `/graph`, server-rendered template + one vanilla JS file (own small force
  layout, SVG), no build step. Live updates by server-sent events from
  `/api/graph/events`, which also notice writes from other processes via SQLite's
  `data_version`.
- **Safety:** graph writes need the header `X-Coach: 1`, so other websites cannot change
  the graph through the local server (a custom header forces a CORS preflight, which we
  never allow). The graph page runs under a strict Content-Security-Policy.

## Consequences
- The coaching loop needs tool support in `LLMProvider` before the coach can add topics
  by itself (roadmap E1-07). Until then: the graph page and `coach graph ...` CLI.
- Names are the key for the coach; renaming a topic in the page changes what the coach
  must call it.
