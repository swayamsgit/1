#!/usr/bin/env bash
# Each test file sets its own temp database, so run them one at a time.
set -e; cd "$(dirname "$0")/.."
for t in tests/test_*.py; do echo "== $t"; python -m pytest -q "$t"; done
