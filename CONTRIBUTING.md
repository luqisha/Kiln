# Contributing

This file gives the steps for common changes, and the rule for which docs to update. Read [ARCHITECTURE.md](ARCHITECTURE.md) first for the map.

* Set-up and commands: [README.md](README.md).
* Coding standards, testing, and git workflow: [docs/ENGINEERING.md](docs/ENGINEERING.md). These rules apply to people and to agents.
* The spec and the milestone order: [docs/PLAN.md](docs/PLAN.md).

## Before you push

Run `make check`. It runs what the CI `lint` and `unit` jobs run. Run `make fix` to format the code and fix lint errors. Run `make test-docker` if your change touches the sandbox.

## Fake servers

Tests never call real GitHub or a real LLM provider. `fakes/` holds small FastAPI apps that act as these services:

| Fake | Endpoints | Run it on its own |
| --- | --- | --- |
| `fakes/github.py` | Installation token, collaborator permission, create pull request, issue comment | `uv run uvicorn --factory fakes.github:create_app --port 4010` |
| `fakes/litellm.py` | `/health/liveliness`, `/key/generate`, `/key/delete`, `/key/info` | `uv run uvicorn --factory fakes.litellm:create_app --port 4011` |

* In a unit test, pass a `FakeGitHub` or `FakeLiteLLM` object to `create_app()`. Send requests with `httpx.ASGITransport`. Then read the object to see what Kiln sent.
* In an integration test, run the fake with `uvicorn` on the agent network.
* The fakes reject unknown request fields. A typo in a request from Kiln fails the test.
* When Kiln calls a new endpoint, add the endpoint to the fake and add a test in `tests/unit/test_fake_*.py`.

## Docs move with the code

If a change makes a doc wrong, fix the doc in the same commit. The milestone review counts an out-of-date doc as a finding.

| When a change… | …update |
| --- | --- |
| adds or renames a module, an entry point, or a job flow step | `ARCHITECTURE.md` |
| adds, changes, or enforces a rule in the "Rules the code depends on" table | `ARCHITECTURE.md` |
| finishes a milestone step | The **Status** column in `ARCHITECTURE.md` |
| changes how a recipe in this file works | `CONTRIBUTING.md` |
| changes a coding, testing, or git rule | `docs/ENGINEERING.md` |
| changes a command or a rule that agents must follow | `AGENTS.md` |
| changes the set-up steps | `README.md` |
| adds a setting to `app/config.py` | `.env.example` |
| changes behavior that the spec describes | `docs/PLAN.md` |
| makes a decision that is costly to reverse | A new ADR in `docs/adr/` |
| works around a decision that only the owner can make, or the owner makes that decision | `docs/open-decisions.md` |
| leaves known work for later, or does an item from the backlog | `docs/backlog.md` |

## Recipes

### Add a setting

1. Add a field to `Settings` in `app/config.py`. Give it a type and limits. Give it a default only if the default is safe.
2. Type a secret as `SecretStr`. Do not give a secret a default. A missing secret must stop the startup.
3. Add a test for the default value and for one bad value.
4. Add the variable to `.env.example`, with no real value.

A fixed protocol value is not a setting. Put it in `app/constants.py`, with a name and a one-line reason.

### Add a failure reason

1. Add the value to `FailureReason` in `app/errors.py`. The value is the same as the name.
2. If a new error class needs it, add a `FactoryError` subclass with `default_reason` set to the new value.
3. Add the class to the parameter list in `tests/unit/test_errors.py`.

Do not rename or remove a value. The DB, the API, and old issue comments use it.

### Change the database

1. Change the model in `app/models.py`. Use `Mapped[]` and `mapped_column`. Use UUID ids and `timestamptz` times.
2. Give each table that a tenant owns a `tenant_id` column. Query it only through `tenant_scoped()`.
3. Run `uv run alembic revision --autogenerate -m "<short name>"`.
4. Read the generated file and fix it. Autogenerate does not find every change.
5. Make sure `downgrade()` reverses `upgrade()`. CI runs upgrade, downgrade, and upgrade again on a new Postgres.

Do not edit a migration that is on `main`. Add a new migration.

### Add an API endpoint

1. Add the request and response models to `app/schemas.py`. Set `extra="forbid"`.
2. Add the route to `app/main.py` as `async def`. The route parses the input, authenticates, calls one function, and returns a schema. Put no business logic and no SQL in the route.
3. For tenant data, get the tenant from `app/auth.py`. Filter every query with `tenant_scoped()`. Return 404 when the row belongs to a different tenant.
4. Write tests for the success path, a wrong tenant, and one bad input.

### Add a graph node

1. Write the node in `app/orchestrator/nodes.py`. It takes the state and returns a partial state update. Do not change `state` in place.
2. Get every client from the `JobContext`. Do not make a client in the node.
3. Add the node and its edges in `app/orchestrator/graph.py`. Put each routing decision in a pure function, for example `route_after_verify(state) -> str`.
4. Test the routing function with unit tests. Test the node with the `mock` agent and the fake `SandboxRunner`.
5. Do not put cleanup in a node. `run_job` does cleanup in `finally`.
6. Update the job flow in `ARCHITECTURE.md`.

### Add an agent

1. Add a class to `app/agents/adapter.py` that satisfies the agent `Protocol`.
2. Pass only the allow-listed env vars to the exec: the LiteLLM base URL and the per-job virtual key.
3. Pin the agent binary version in `docker/agent.Dockerfile`.
4. Add the provider name to the `.factory.yaml` schema in `app/schemas.py`.
5. Test the class with a fake runner. Make sure that no other env var gets to the exec.

### Add a Celery task

1. Add the task to `app/worker.py`. Use `acks_late=True`.
2. Make the task safe to run two times. Redis can deliver a task again after a crash. Use a conditional `UPDATE ... WHERE status = :expected` to claim the work.
3. Release each resource in `finally`. Label each Docker resource with `factory.job_id` so that the reaper can find it.
4. For a scheduled task, add it to the beat schedule in `app/worker.py`.

### Record a decision

Copy the format of `docs/adr/0001-record-stack-choices.md`: Status, Date, Context, Decision, Consequences. Give the file the next number. Write an ADR for a decision that is costly to reverse, that is not clear without context, or that is the result of a trade-off.

## Reviews

A change is ready when all of these are true:

1. `make check` passes.
2. The new behavior has a test. A bug fix has a regression test.
3. Each doc that the change made wrong is fixed.
4. Each new decision has an ADR.

At the end of each milestone, do the milestone review and add the tag in `docs/ENGINEERING.md` §8.

A reviewer reads the change against the PLAN.md milestone, the rules in [ARCHITECTURE.md](ARCHITECTURE.md#rules-the-code-depends-on), and the PR template checklist.
