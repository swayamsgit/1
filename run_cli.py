#!/usr/bin/env python3
"""CLI: python run_cli.py "goal text" [--auto-approve]

Drives a job to completion: approves gated actions when --auto-approve is given,
and keeps the agent going until the job is done. The same code path is used for
recording (ONE_RECORD=1) and offline replay (ONE_PROVIDER=offline), so prompts
match byte for byte."""
import sys, json
from one import agent, store

NOTE = "Continue where you left off; do not repeat completed actions."

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    auto = "--auto-approve" in sys.argv
    if not args: print(__doc__); return
    job = agent.start(" ".join(args), background=False)
    while True:
        j = store.get_job(job)
        print(f"[{j['status']}] steps={j['step_count']}", flush=True)
        if j["status"] in ("done", "failed", "paused_error"): break
        if j["status"] == "awaiting_approval":
            if not auto: break
            for a in store.q("SELECT * FROM approvals WHERE job_id=? AND status='pending'", (job,)):
                print("  approving:", a["summary"], flush=True); agent.decide(a["id"], True, background=False)
        agent.resume(job, background=False, note=NOTE)
    print(json.dumps(json.loads(j["result"] or "{}"), indent=1))

if __name__ == "__main__": main()
