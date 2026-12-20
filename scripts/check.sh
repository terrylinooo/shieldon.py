#!/usr/bin/env bash
# The single gate. Runs every check and exits non-zero if any fails.
#
#   scripts/check.sh                  # the default interpreter
#   UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
set -euo pipefail

cd "$(dirname "$0")/.."

# One virtualenv per matrix interpreter, so switching UV_PYTHON locally does
# not rebuild the shared .venv on every run (harmless in CI, where
# setup-uv sets UV_PYTHON and each job has its own checkout).
if [[ -n "${UV_PYTHON:-}" && -z "${UV_PROJECT_ENVIRONMENT:-}" ]]; then
    export UV_PROJECT_ENVIRONMENT=".venv-${UV_PYTHON}"
fi

run() {
    printf '\n==> %s\n' "$*"
    "$@"
}

run uv sync --locked --quiet
run uv run --locked ruff format --check .
run uv run --locked ruff check .
run uv run --locked mypy
run uv run --locked pytest -q tests/test_architecture.py tests/test_porting.py
run uv run --locked pytest -q --cov --cov-report=term-missing --cov-fail-under=100

printf '\nAll gates passed.\n'
