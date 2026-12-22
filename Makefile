# Developer commands. CI runs `make lint` and `make test`, so `make check` matches CI.

.PHONY: check fix lint test test-docker

check: lint test

fix:
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy app tests fakes
	uv run lint-imports

test:
	uv run pytest -m "not docker and not db" -n auto --cov --cov-report=term-missing
	uv run coverage report --include="app/log.py" --fail-under=100

test-docker:
	uv run pytest -m docker
