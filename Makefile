.PHONY: install lint typecheck test check format api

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

api:
	uv run uvicorn coachcrew.api:app --reload
