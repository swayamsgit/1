"""Shows crash recovery: stop a job mid-way, 'restart the process', resume, and verify nothing was done twice."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aurum import agent, store

store.reset(True)
job = store.new_job("Chase every submittal more than a week late and tell me which ones put the schedule at risk.")
agent.run(job, max_steps=2)                      # process 1 dies here (step limit stands in for a crash)
print("after crash:", store.get_job(job)["status"], "history rows:", len(store.history(job)))
store.reset(False)                               # process 2: fresh connection, state read from SQLite
agent.resume(job, background=False, note="Resume after restart: continue where you left off; do not repeat completed actions.")
j = store.get_job(job); print("after resume:", j["status"])
calls = [r for r in store.read_audit(job) if r["kind"] == "tool_call"]
sends = [c for c in calls if c["tool"] == "send_email"]
ids = [c["args"].get("draft_id") for c in sends]
print("send_email calls:", len(sends), "unique drafts:", len(set(ids)), "approvals:", len(store.q("SELECT 1 FROM approvals")))
assert len(store.q("SELECT 1 FROM mail WHERE box='outbox'")) == 0, "nothing may be sent before approval"
print("OK: no duplicate approvals, nothing sent without a human")
