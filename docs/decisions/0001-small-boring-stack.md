# ADR 0001: Small, boring stack with plug-ins

- Status: accepted
- Date: 2026-12-18

## Context
One maintainer plus AI must run and extend the coach in house. First target is a
single user on one machine.

## Decision
Python 3.13 + uv, FastAPI, SQLite, server-rendered UI without a JS build step,
browser Web Speech for the first voice version. Every provider (LLM, STT, TTS,
context source) sits behind a Protocol and is chosen by name from config;
third-party plug-ins register through Python entry points. Jobs and visual
assets are folders of YAML and files, not code.

## Consequences
- Anyone can run it with `uv run coach serve`; tests run offline with `echo`.
- Browser speech quality varies by browser; server-side voice plug-ins (E5) fix
  that later without changing the coach loop.
- Moving to multi-user needs auth and Postgres (E9); the store is isolated in
  `store.py` to keep that change contained.
