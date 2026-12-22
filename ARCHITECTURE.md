# Architecture

This file is the map of the codebase. It shows the parts of the system, how a job moves through them, and the rules that keep the system safe. Each rule names what enforces it.

* For how to make a change, read [CONTRIBUTING.md](CONTRIBUTING.md).
* For the full spec, read [docs/PLAN.md](docs/PLAN.md).
* For the reasons behind a decision, read [docs/adr/](docs/adr/).

## The shape

```mermaid
flowchart LR
  gh[GitHub] -- webhook --> api["api<br/>FastAPI"]
  api --> pg[(Postgres<br/>jobs, logs)]
  api -- enqueue --> redis[(Redis)]
  redis --> worker["worker<br/>Celery + LangGraph"]
  beat["beat<br/>reaper"] --> redis
  worker <--> pg
  worker -- clone, push, PR --> gh
  worker -- socket proxy --> docker["Docker<br/>gVisor sandbox"]
  worker -- create, revoke key --> litellm[LiteLLM proxy]
  docker -- per-job virtual key --> litellm
  litellm --> llm[LLM provider]
```

* **One image, three roles.** `api` receives webhooks and serves the jobs API. `worker` runs jobs. `beat` schedules the reaper.
* **The worker holds the credentials.** It holds the GitHub App private key and the LiteLLM master key. It talks to Docker only through `docker-socket-proxy`.
* **The sandbox holds one secret.** It gets only a per-job LiteLLM virtual key. The key has a budget cap and an expiry time. The `finally` block in `run_job` revokes it.

## Components

The **Step** column gives the PLAN.md §8 milestone that builds the component.

| Module | Purpose | Step | Status |
| --- | --- | --- | --- |
| `app/constants.py` | Fixed protocol values | 0 | Built |
| `app/errors.py` | `FactoryError` hierarchy and `FailureReason` | 0 | Built |
| `app/log.py` | `structlog` set-up, secret redaction, `truncate_tail` | 0 | Built |
| `app/config.py` | `Settings`. This is the only module that reads env vars. | 1 | Not started |
| `app/models.py`, `app/database.py`, `alembic/` | Tables, sessions, migrations | 1 | Not started |
| `app/sandbox/` | Container lifecycle, networks, image build, reaper | 2, 6 | Not started |
| `app/agents/adapter.py` | Agent CLIs: `claude-code`, `opencode`, `custom`, `mock` | 3 | Not started |
| `app/llm/proxy.py` | Create and revoke LiteLLM virtual keys | 3 | Not started |
| `app/orchestrator/` | LangGraph state, nodes, graph | 4 | Not started |
| `app/worker.py` | Celery app, `run_job` wrapper, beat schedule | 4 | Not started |
| `app/github/` | App auth, webhook checks, host-side git operations | 5 | Not started |
| `app/main.py`, `app/auth.py` | Webhook endpoint, jobs API, tenant API keys | 5, 6 | Not started |

### Layers

Imports point inward only. `lint-imports` checks this rule with the contract in `pyproject.toml`.

```text
main | worker
  -> orchestrator
    -> sandbox | github | llm | agents
      -> auth
        -> database
          -> schemas | models
            -> config | log
              -> errors | constants
```

* An orchestrator node gets every client from the injected `JobContext`. A node never makes its own clients.
* Each adapter (`sandbox`, `github`, `llm`, `agents`) has a `Protocol`. A production class and a fake class both satisfy it. Tests use the `Protocol`.

## Job flow

1. GitHub sends `issues.labeled` to `POST /webhooks/github`.
2. The api does the five webhook checks in PLAN.md §7 in order. Then it inserts a `QUEUED` job row, enqueues `run_job`, and returns 202.
3. The worker claims the job with `UPDATE ... WHERE status = 'QUEUED'`. If the update changes 0 rows, the delivery is a duplicate and the worker stops.
4. `run_job` runs the LangGraph graph inside `try/finally`:

   ```text
   init_sandbox -> [generate_plan] -> execute_code -> verify_code
   verify_code --pass--> create_pr
   verify_code --fail, attempt < max--> execute_code
   verify_code --fail, attempt >= max--> fail
   ```

5. The `finally` block removes the container and the networks, revokes the LLM key, and removes the host work directory. It does this also when a node raises an exception.
6. Every 5 minutes, the reaper removes resources with a `factory.job_id` label whose job is not `RUNNING`. It also marks jobs that are past their timeout as `FAILED` with `WORKER_LOST`.

### Sandbox network phases

| Phase | Network | Secrets in the container |
| --- | --- | --- |
| `setup_commands` | Setup network with internet access | None |
| Plan, code, verify | `internal` agent network. It can reach only LiteLLM. | Per-job virtual key, in the exec env only |
| Patch out, push, PR | Not applicable. The worker does this on the host. | Not applicable |

## Rules the code depends on

Each rule names what enforces it. A rule with **review** in the last column has no automatic check. Add a check for it when possible.

| Rule | Why | Enforced by |
| --- | --- | --- |
| No GitHub token enters the sandbox. The clone has no remote. The exec env has only allow-listed keys. | The sandbox runs LLM-chosen code. Treat it as hostile (PLAN.md §1). | Planned: integration test in Step 2 and Step 5 |
| The sandbox has no host mounts. Code moves only with `put_archive` and `get_archive`. | A mount gives hostile code access to the host. | Planned: integration test in Step 2 (`Mounts` is empty) |
| Each container has the PLAN.md §7 limits: gVisor, dropped capabilities, pids, memory, `no-new-privileges`, non-root user. | These limits reduce what hostile code can do. | Planned: integration test in Step 2 (`HostConfig` check) |
| The agent network can reach LiteLLM and nothing else. | This prevents data exfiltration while the key is in the container. | Planned: integration test in Step 2 |
| `run_job` releases every resource in `finally`. | A leaked key or container costs money and is a risk. | Planned: Step 4 test (a node raises, then all resources are gone). The reaper is the second defense. |
| The webhook checks the signature over the raw body before it parses JSON or reads the DB. | Unsigned input must not reach the parser or the DB. | Planned: unit test in Step 5. 100% branch coverage on `app/github/webhooks.py`. |
| A tenant API key cannot read the job of a different tenant. The API returns 404, not 403. | Tenant isolation. A 403 tells the caller that the job exists. | Planned: test in Step 6. `tenant_scoped()` helper. |
| `.factory.yaml` cannot raise limits above the tenant maximum. | The repository is untrusted input. | Planned: unit and `hypothesis` tests in Step 1 or Step 4 |
| `.factory.yaml` and `.github/**` are always protected paths. | A repository must not loosen its own rules. | `ALWAYS_PROTECTED_PATHS` in `app/constants.py`. Planned: test in Step 4. |
| Known per-job secrets never appear in `job_logs` or in log output. | Kiln stores the logs and shows them to users. | `tests/unit/test_redaction.py`, `tests/unit/test_logging.py`, 100% branch coverage on `app/log.py` in CI |
| Only `app/config.py` reads env vars. | One place holds all settings and their validation. | Ruff `TID251` (`banned-api` in `pyproject.toml`) |
| Imports point inward. | This keeps the layers testable with fakes. | `lint-imports` in CI |
| Only `app/sandbox/` imports `docker`. Only `app/github/git_ops.py` imports `subprocess`. | One module applies the container limits. Only the code that holds the GitHub token starts processes. | `tests/unit/test_import_boundaries.py` |
| Errors are `FactoryError` subclasses and carry a `FailureReason`. Never rename a `FailureReason` value. | The DB, the API, and the issue comments store the value. | `tests/unit/test_errors.py`. Renames: review. |
| No secret, token, or issue body in an exception message. | Exception messages go to logs and to issue comments. | Redaction of log output. The rest: review. |
| State changes use a conditional `UPDATE ... WHERE status = :expected`. | Redis can deliver a job two times. | Planned: test in Step 4. The rest: review. |
| No unit or integration test calls real GitHub or a real LLM provider. | Tests must be fast and repeatable, and must not spend money. | `pytest-socket` blocks the network in unit tests. Fakes in `fakes/`. |
| No secrets in git. | Secrets in history stay public after you remove them. | `gitleaks` in pre-commit and in CI |
| Commit messages and PR titles follow Conventional Commits. | Squash-merge makes the PR title the commit on `main`. | `commit-msg` hook. `pr-title` workflow. |

When a planned check becomes real, replace the **Planned** text with the name of the test or tool.
