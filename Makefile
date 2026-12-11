.PHONY: install lint typecheck test check format

install:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy

test:
	uv run pytest -q

check: lint typecheck test

format:
	uv run ruff format .
