.PHONY: setup test lint format

setup:
	uv sync --locked

test:
	uv run pytest

lint:
	uv run ruff check .

format:
	uv run ruff format --check .
