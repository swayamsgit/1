#!/usr/bin/env bash
# One command from a clean clone: virtualenv, install, tests, the recorded job offline, then the web console.
# usage: bash scripts/demo.sh            (add --no-console to stop after the job)
set -e; cd "$(dirname "$0")/.."
python3 -m venv .venv >/dev/null 2>&1 || true
. .venv/bin/activate
pip install -q -r requirements.txt
echo "== tests (offline)"; bash scripts/run_tests.sh 2>&1 | grep -E "passed|failed"
echo "== recorded job, offline replay (about 1 second, no key, no network)"
ONE_PROVIDER=offline ONE_DB=/tmp/one_demo.db ONE_LOG=/tmp/one_demo.jsonl python run_cli.py "Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk." --auto-approve | grep -E "^\[done\]"
[ "$1" = "--no-console" ] && exit 0
echo "== console at http://localhost:8000  (click 'Chase late submittals', Run job, then Approve; extras at /console)"
ONE_PROVIDER=offline exec uvicorn one.web:app --port 8000
