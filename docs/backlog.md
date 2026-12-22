# Backlog

This file lists work that the team left unfinished on purpose. It does not list the PLAN.md §8 milestones. `ARCHITECTURE.md` shows their status.

Add a row when a change leaves known work for later. Remove the row in the commit that does the work.

| Item | Why it waits | Source |
| --- | --- | --- |
| CI `db` job: `pytest -m db`, then Alembic upgrade, check, downgrade, and upgrade | No models or migrations yet | PLAN.md Step 1, `ENGINEERING.md` §6 |
| CI `images` job: build the images and scan them with `trivy` | No `Dockerfile` yet | PLAN.md Step 1, `ENGINEERING.md` §6 |
| CI `integration` job: `pytest -m docker` | No sandbox code yet | PLAN.md Step 2, `ENGINEERING.md` §6 |
| Nightly end-to-end smoke run and gVisor integration run | Needs the full stack and a self-hosted runner | `ENGINEERING.md` §6 |
| Generate `CHANGELOG.md` from Conventional Commits | No release yet | `ENGINEERING.md` §7 |
