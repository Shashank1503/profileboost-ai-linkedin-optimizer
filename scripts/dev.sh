#!/usr/bin/env bash
# Start the local backend for development.
set -euo pipefail

cd "$(dirname "$0")/../backend"

if [ ! -d .venv ]; then
  echo "Creating virtualenv + installing deps..."
  python3 -m venv .venv
  # shellcheck disable=SC1091
  source .venv/bin/activate
  pip install -q --upgrade pip
  pip install -q -e ".[dev]"
else
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

[ -f .env ] || cp .env.example .env

echo "Starting backend on http://localhost:8000 (LLM provider from .env)"
exec uvicorn app.main:app --reload --port 8000
