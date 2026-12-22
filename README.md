# Kiln

Self-hosted software factory. A GitHub issue labeled `factory` becomes a job: Kiln starts an isolated Docker sandbox, runs an AI coding agent (Claude Code, OpenCode, or custom), verifies the result with the repository's own tests, and opens a pull request.

* Spec: [`docs/PLAN.md`](docs/PLAN.md)
* Map of the code and its rules: [`ARCHITECTURE.md`](ARCHITECTURE.md)
* Steps for common changes: [`CONTRIBUTING.md`](CONTRIBUTING.md)
* How we write code: [`docs/ENGINEERING.md`](docs/ENGINEERING.md)
* Decisions: [`docs/adr/`](docs/adr/)

## Development

Requires [uv](https://docs.astral.sh/uv/) and Docker.

```bash
uv sync                          # install Python 3.14 deps from uv.lock
uv run pre-commit install        # format, lint, type, secret, commit-message checks

make check                       # everything the CI lint and unit jobs run
make fix                         # format and auto-fix lint
make test-docker                 # integration tests (needs Docker)
```
