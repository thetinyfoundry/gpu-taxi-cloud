#!/usr/bin/env sh
# GPU Taxi Cloud installer for macOS and Linux.
set -eu
cd "$(dirname "$0")"
if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required. Install it from https://docs.astral.sh/uv/ and run this script again."
  exit 1
fi
command -v ssh >/dev/null 2>&1 || echo "OpenSSH client is missing: install it with your package manager."
# --frozen: exactly the versions in uv.lock, each one checked with its SHA-256
uv sync --no-dev --frozen
echo "Done. Start the app with: $(pwd)/.venv/bin/python -X utf8 taxi.py"
[ "${1:-}" = "--no-launch" ] || ./.venv/bin/python -X utf8 taxi.py
