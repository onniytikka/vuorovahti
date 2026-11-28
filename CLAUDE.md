# Vuorovahti

A browser demo for a recruitment pre-assignment: daily supervision for a home-cleaning company.
Main workflow: a cleaner calls in sick → their visits that day become uncovered → the app
suggests replacements → the supervisor reassigns with one click and gets a ready message for the
customer. Exception: nobody suitable → the visit is marked "Soita asiakkaalle" with the next free
slot. Deadline Thu 3.12.2026 23:59. Judged on usefulness, working, clarity and technical quality.
Deliverables: demo link, this repo with run instructions, the write-up in README ("Kuvaus").

# Working agreement
- Onni must be able to explain every line in an interview. Work in small steps; after each step
  explain briefly what changed and why, plus one alternative you didn't choose.
- Time is short: build the smallest version of the whole workflow first, polish afterwards.
- Every behaviour change gets a test. Tick the README roadmap checkbox when an item is done.
- Don't commit or push. Onni reviews the diff and commits himself.
- Standard library and existing dependencies first; ask before adding a new one.
- Fictional data only: no real people, addresses, companies or connections to real systems.

# Workflow for each roadmap item
`/next-step` (add `coach` to write the core rule himself) → `/check` → `/review` → `/quiz` →
Onni commits. Before submitting: `/writeup`. A hook runs `ruff check --fix` and `ruff format` on
every Python file Claude edits.

Definition of done: works in the day view, has tests (including the failure case), `ruff` and
`pytest` pass, UI text in Finnish, roadmap box ticked, and Onni can explain it.

# The plan (read it before every roadmap item)
@docs/PLAN.md

It holds the build order, the substitute rules (start window, travel table, key access, continuity
guard, ranking), the euro model, what the seed data must contain and the two-minute demo. When
code and the plan disagree, follow the plan or ask Onni; when the plan changes, update it too.

# Commands (Windows PowerShell, from the repo root)
- Activate venv: `.venv\Scripts\activate` · Install: `pip install -r requirements-dev.txt`
- Tests: `pytest` (one file: `pytest tests/test_seed.py -v`)
- Lint and format: `ruff check . --fix` then `ruff format .`
- Database only: `docker compose up -d db`, then `flask --app app init-db` and `flask --app app seed`
- Dev server: `flask --app app run --debug` (http://127.0.0.1:5000)
- Full stack: `docker compose up --build` (http://localhost:8000)

# Conventions
- UI text is Finnish; code, comments and tests are English.
- Routes in `app/web/routes.py` stay thin. Business rules (e.g. ranking replacements) live in
  `app/services/` as plain functions that take data and return results, so tests need no request.
- Server-rendered Jinja templates and plain HTML forms with POST → redirect → GET. No JS framework.
- Visit times are Helsinki wall-clock time (date + local time); no time-zone conversion. "Today"
  is `helsinki_today()`, never `date.today()`.
- Every change to a visit's cleaner or status should be logged (what, when, from whom to whom) so
  the supervisor can see what happened.

# Gotchas
- Tests use in-memory SQLite locally but real PostgreSQL in CI (`TEST_DATABASE_URL`); avoid
  PostgreSQL-only SQL.
- `flask seed` wipes all tables via `clear_demo_data()`, which reads them from the model metadata,
  so new models are covered automatically.
- Render hands out `postgres://` URLs; `config.database_url()` rewrites them for psycopg 3.
  Render's free database expires after 30 days.
