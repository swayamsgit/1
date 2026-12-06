"""MCP server: lets another agent (e.g. Amber) hand Aurum a job or call a single specialist.
Run:  python -m aurum.mcp_server            (stdio)
      python -m aurum.mcp_server --http     (streamable HTTP on :8765)
All outputs are structured JSON with sources and confidence."""
import json, sys, time
from mcp.server.fastmcp import FastMCP
from . import agent, store, specialists

mcp = FastMCP("aurum", host="0.0.0.0", port=8765)

def _job_view(jid):
    j = store.get_job(jid)
    if not j: return {"error": f"no such job {jid}"}
    return {"job_id": jid, "status": j["status"], "goal": j["goal"], "steps": j["step_count"],
            "result": json.loads(j["result"]) if j["result"] else None,
            "pending_approvals": store.q("SELECT id, summary FROM approvals WHERE job_id=? AND status='pending'", (jid,))}

@mcp.tool()
def run_job(goal: str, wait_seconds: int = 60) -> dict:
    """Hand Aurum a construction job in plain English. Returns the job state; if it needs a human it returns pending_approvals.
    Irreversible actions (sending email) are never executed until approve_action is called."""
    jid = agent.start(goal, background=True)
    t0 = time.time()
    while time.time() - t0 < wait_seconds:
        if store.get_job(jid)["status"] not in ("queued", "running"): break
        time.sleep(1)
    return _job_view(jid)

@mcp.tool()
def get_job_status(job_id: str) -> dict:
    """Current status, result (summary, findings with sources and confidence, needs_human) and pending approvals."""
    return _job_view(job_id)

@mcp.tool()
def approve_action(approval_id: str, approve: bool, note: str = "") -> dict:
    """Approve or reject a queued irreversible action. The job resumes once all of its approvals are decided."""
    return agent.decide(approval_id, approve, note, background=True)

@mcp.tool()
def get_log(job_id: str = "", limit: int = 200) -> list:
    """Append-only audit log: every plan note, tool call, approval, and specialist call."""
    return store.read_audit(job_id or None, limit)

@mcp.tool()
def advance_time(days: int) -> dict:
    """Move simulated project time forward (vendor replies arrive over days)."""
    return {"project_date": store.advance(max(1, min(30, days))).isoformat()}

@mcp.tool()
def check_submittal_compliance(submittal_id: str) -> dict:
    """Specialist (standalone): check a submittal's supplier document against its spec. Structured findings, verbatim citations, confidence, needs_human."""
    return specialists.check_compliance(submittal_id)

@mcp.tool()
def level_bids(package_keyword: str) -> dict:
    """Specialist (standalone): level competing bids onto a common scope and flag hidden exclusions."""
    return specialists.level_bids(package_keyword)

@mcp.tool()
def rank_delivery_risk() -> dict:
    """Specialist (standalone, deterministic): rank open submittals by schedule float."""
    return specialists.delivery_risk(store.today())

if __name__ == "__main__":
    if "--http" in sys.argv: mcp.run(transport="streamable-http")
    else: mcp.run()
