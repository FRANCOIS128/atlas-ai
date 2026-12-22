.PHONY: setup serve lint test
setup:
	uv sync --locked

serve:
	uv run --locked python -m atlas.main

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

test:
	uv run --locked pytest -q
