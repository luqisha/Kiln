# Kiln

This file is the brief for coding agents (Claude Code, Codex, Cursor, and others). `CLAUDE.md` imports it. The rules apply to people and agents.

Read before writing code:

* `docs/PLAN.md`: the spec. Build milestones in the order of §8. The threat model in §1 and the rules in §7 are hard requirements.
* `docs/ENGINEERING.md`: coding standards, clean code rules, testing strategy, git workflow. Follow it.
* `ARCHITECTURE.md`: component map, job flow, and the rules table with what enforces each rule. Read it before you add a module.
* `CONTRIBUTING.md`: recipes for common changes, and the table of docs to update with each kind of change. Follow it.
* `docs/open-decisions.md` and `docs/backlog.md`: questions for the owner, and work left for later. Report the open rows when asked for status.

## Commands

```bash
uv run ruff format .
uv run ruff check --fix .
uv run mypy app tests fakes
uv run lint-imports
uv run pytest -m "not docker and not db"   # fast unit tests
uv run pytest -m docker                    # integration, needs Docker
```

`make check` runs the lint and unit steps above as CI does. `make fix` formats and fixes. Run `make check` (plus `make test-docker` for sandbox changes) before saying a change is done. Docs that a change makes wrong are fixed in the same commit (`CONTRIBUTING.md`). Add deps with `uv add` / `uv add --dev`, never by editing `uv.lock`.

## Rules that are easy to miss

* Write all long prose (docs, ADRs, runbooks, milestone logs, PR descriptions, issue comments, reports, long explanations) in ASD-STE100 Simplified Technical English. Apply the `asd-ste100` skill before you write or revise it. Code, identifiers, and quoted errors stay exact. See `docs/ENGINEERING.md` §7.
* Commit messages and PR titles follow Conventional Commits (`type(scope)!: subject`; types in `docs/ENGINEERING.md` §5). Hooks and CI reject other formats.
* Env vars are read only in `app/config.py`. Fixed values go in `app/constants.py`.
* Raise subclasses of `app.errors.FactoryError`; each carries a `FailureReason`.
* Log with `structlog`. Wrap job code in `app.log.job_secrets(...)` so per-job secrets are redacted; store command output with `app.log.redact` and `truncate_tail`.
* Imports point inward only (contract in `pyproject.toml`, checked by `lint-imports`).
* A milestone is done only after a review by a fresh agent and a tag `mN` (`docs/ENGINEERING.md` §8).
* Every PLAN.md §7 rule needs a test that fails if the rule breaks. Bug fixes need a regression test.
* Package dir is `app/`; the PLAN.md tree's root `software-factory/` is this repo (`kiln`).
