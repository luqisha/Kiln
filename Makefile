# Developer commands. `make check` runs what the CI lint and unit jobs run.
# Keep the check target in sync with .github/workflows/ci.yml.

.PHONY: check fix lint test test-docker

check: lint test

fix:
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy app tests
	uv run lint-imports

test:
	uv run pytest -m "not docker and not db" -n auto --cov --cov-report=term-missing
	uv run coverage report --include="app/log.py" --fail-under=100

test-docker:
	uv run pytest -m docker
