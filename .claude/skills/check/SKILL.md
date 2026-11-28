---
name: check
description: Run lint, formatting check and tests, and summarise the result.
disable-model-invocation: true
---

Run, in order: `ruff check .`, `ruff format --check .`, `pytest -q`.
Report one line per step (pass/fail). For failures, show the shortest useful error and propose a
fix, but don't apply it unless Onni says so.
