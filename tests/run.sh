#!/usr/bin/env bash
# Build the test image (mirrors the add-on runtime) and run the e2e suite inside
# it. The repo is mounted read-write so golden files can be regenerated with:
#
#     REGEN_EXPECTED=1 tests/run.sh
#
# Any extra args are passed through to pytest, e.g.:  tests/run.sh -k custom -v
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="ha-jinja2config-test"

docker build -f "$REPO_ROOT/tests/Dockerfile" -t "$IMAGE" "$REPO_ROOT"

docker run --rm \
  -v "$REPO_ROOT":/app \
  -e "REGEN_EXPECTED=${REGEN_EXPECTED:-}" \
  "$IMAGE" \
  pytest /app/tests -v "$@"
