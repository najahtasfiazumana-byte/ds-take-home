set shell := ["bash", "-euo", "pipefail", "-c"]

default: setup

# Install the dependencies on your machine (add your own with `uv add`).
setup:
    uv sync --locked

# Start the viewer at http://localhost:${APP_PORT:-8000}, and wait until it's up.
up:
    docker compose up -d --wait
    @echo "Viewer: http://localhost:${APP_PORT:-8000}"

# Stop the viewer.
down:
    docker compose down -v

# Check the viewer's code (app/) with Ruff and Pyrefly.
lint:
    uv run ruff check
    uv run ruff format --check
    uv run pyrefly check

# ---------------------------------------------------------------- the summary system

# Show the facts, red flags and rating Python computes for companies: just show SYN-000545 SYN-000451
show *ids:
    uv run python -m summariser.show {{ids}}

# Write summaries for a version (v0 v1 v2 v3). Extra options: --limit 5, --provider gemini, --out name
summarise version="v2" *args:
    uv run python -m summariser.generate --version {{version}} {{args}}

# Quick try-out: v2 on 3 companies
try:
    uv run python -m summariser.generate --version v2 --limit 3 --out try-v2

# Score every file in summaries/ and write results/RESULTS.md
evaluate *args:
    uv run python -m summariser.evaluate {{args}}

# "What if" tests: change one thing in a clean company and check the summary reacts
whatif *versions="v1 v2 v3":
    uv run python -m summariser.whatif --versions {{versions}}

# Ask the same thing 3 times on 8 companies and see if the answer stays the same
consistency *versions="v1 v2":
    uv run python -m summariser.consistency --versions {{versions}}

# Unit tests for the red-flag rules and the checks
test:
    uv run pytest -q
