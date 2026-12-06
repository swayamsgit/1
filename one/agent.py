"""The 1 agent loop: plan -> act -> observe, with approval gate, resumable state and a full audit log."""
import json, threading, traceback
from . import store, llm, tools, config
from .tools import REGISTRY, ToolError

SYSTEM = """You are 1, a general-purpose agent for construction and data center projects (procurement, submittals, schedule). A project engineer hands you a job in plain English. You plan the steps, use your tools, and carry the job through to the end. You work for a general contractor; the project date is whatever the tools report.

Rules you must follow:
1. Ground every statement in tool results. Never invent vendors, submittals, dates, prices, model numbers or sources. If the data does not say, say it is missing.
2. Never do date arithmetic yourself. Use schedule_risk / rank_delivery_risk for float and risk.
3. Anything irreversible (send_email) goes through the approval gate: draft first with draft_email, then call send_email. You may queue several. The human approves each one. Do not claim an email was sent until approval is reported to you.
4. Before updating the log with update_submittal, read the evidence (an email or document) and cite its ref. Only update from real evidence, e.g. a vendor reply.
5. Do not repeat an action you already did. If a tool errors, read the error, then retry or choose another route. If a send returns an unknown-state error, check read_outbox before retrying.
6. When a specialist gives low confidence, deviations or needs_human, report that honestly rather than smoothing it over.
7. If you cannot resolve something from the data, use ask_human instead of guessing.
8. When the job is complete, call finish with a short report. Findings must cite refs you read (e.g. submittals.csv#S-1, mail#M-002, docs/...#L3) and carry a confidence. If emails are waiting on approval, finish anyway and list them under actions_taken as 'queued for approval'.
9. Your context window is small and older tool results get shortened. After reading a list or document, call note with the facts you will need later (ids, dates, what is done and what is left). Your notes are shown to you on every step.
Be efficient: batch related reads, avoid reading everything. Keep emails short, polite, and specific."""

_threads = {}

def _notes(job):
    r = store.q("SELECT v FROM world WHERE k=?", ("note:" + job,))
    return ("\n\nYOUR WORKING NOTES (kept across steps):\n" + r[0]["v"]) if r else ""

def _tool_response(name, payload): return {"functionResponse": {"name": name, "response": {"result": payload}}}

def _trim(obj, limit=14000):
    s = json.dumps(obj, default=str)
    if len(s) <= limit: return obj
    return {"truncated": True, "preview": s[:limit]}

def _execute(job, name, args):
    spec = REGISTRY.get(name)
    if not spec: return {"error": f"unknown tool {name}"}, "error"
    try:
        if spec["irreversible"]:
            aid = "A-" + store.action_key(name, args)[:8]
            existing = store.q("SELECT * FROM approvals WHERE id=?", (aid,))
            if existing and existing[0]["status"] == "approved":
                return spec["fn"](job, **args), "ok"
            if existing:
                return {"approval_id": aid, "status": existing[0]["status"], "note": "already queued; do not queue again"}, "queued"
            draft = store.q("SELECT * FROM mail WHERE id=?", (args.get("draft_id"),))
            if not draft: return {"error": f"no such draft {args.get('draft_id')}"}, "error"
            d = draft[0]
            summary = f"Send email to {d['recipient']}: '{d['subject']}'"
            store.x("INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)", (aid, job, name, json.dumps(args), summary, "pending", store.now(), None, ""))
            store.audit(job, "approval_requested", {"approval_id": aid, "summary": summary, "body": d["body"]})
            return {"approval_id": aid, "status": "pending", "note": "queued for human approval; not sent yet"}, "queued"
        res = spec["fn"](job, **args)
        return res, "ok"
    except ToolError as e:
        return {"error": str(e)}, "error"
    except TypeError as e:
        return {"error": f"bad arguments: {e}"}, "error"
    except Exception as e:  # a failing tool must never kill the job: report it to the model, which can retry or ask a human
        return {"error": f"tool failed: {type(e).__name__}: {e}"}, "error"

def run(job, max_steps=None):
    """Run (or resume) a job until it finishes, pauses for a human, or runs out of steps."""
    max_steps = max_steps or config.MAX_STEPS
    j = store.get_job(job)
    if not j: raise ValueError("no such job")
    store.set_status(job, "running")
    hist = store.history(job)
    if not hist:
        store.add_history(job, "user", {"parts": [{"text": f"JOB: {j['goal']}\nProject date today: {store.today().isoformat()}."}]})
        hist = store.history(job)
    contents = [{"role": h["role"], **h["content"]} if "parts" in h["content"] else h["content"] for h in hist]
    for step in range(max_steps):
        try:
            u0 = dict(llm.USAGE)
            model_content = llm.step(SYSTEM + _notes(job), contents, tools.declarations())
            store.add_usage(job, {k: llm.USAGE[k] - u0[k] for k in llm.USAGE})
        except llm.LLMError as e:
            store.audit(job, "llm_error", {"error": str(e)}); store.set_status(job, "paused_error", {"error": str(e)}); return
        mc = {"role": "model", "parts": model_content["parts"]}
        store.add_history(job, "model", {"parts": mc["parts"]}); contents.append(mc)
        calls = [p["functionCall"] for p in mc["parts"] if "functionCall" in p]
        thought = " ".join(p.get("text", "") for p in mc["parts"] if p.get("text") and not p.get("thought"))
        if thought.strip(): store.audit(job, "plan_note", {"text": thought.strip()[:600]})
        if not calls:
            resp = {"role": "user", "parts": [{"text": "Call a tool. When the job is done call finish."}]}
            store.add_history(job, "user", {"parts": resp["parts"]}); contents.append(resp); continue
        out_parts = []
        for c in calls:
            name, args = c["name"], c.get("args", {}) or {}
            res, kind = _execute(job, name, args)
            if isinstance(res, dict) and "sources" in res: store.add_refs(job, res["sources"])
            store.audit(job, "tool_call", {"tool": name, "args": args, "outcome": kind, "result_preview": json.dumps(res, default=str)[:400]})
            if isinstance(res, dict) and "__finish" in res:
                final = res["__finish"]
                pend = store.q("SELECT id,summary FROM approvals WHERE job_id=? AND status='pending'", (job,))
                final["pending_approvals"] = pend
                store.set_status(job, "awaiting_approval" if pend else "done", final)
                store.audit(job, "finished", final); return
            if isinstance(res, dict) and "__ask_human" in res:
                store.set_status(job, "awaiting_human", {"question": res["__ask_human"]}); store.audit(job, "ask_human", {"question": res["__ask_human"]}); return
            out_parts.append(_tool_response(name, _trim(res)))
        resp = {"role": "user", "parts": out_parts}
        store.add_history(job, "user", {"parts": out_parts}); contents.append(resp)
    store.set_status(job, "paused_steps", {"note": "step limit reached; resume to continue"})

def start(goal, background=True):
    job = store.new_job(goal)
    return resume(job, background)

def resume(job, background=True, note=None):
    t0 = _threads.get(job)
    if t0 is not None and t0.is_alive(): return job
    if note: store.add_history(job, "user", {"parts": [{"text": note}]})
    if not background: run(job); return job
    t = threading.Thread(target=lambda: _safe(job), daemon=True); _threads[job] = t; t.start(); return job

CONTINUE_NOTE = "Continue where you left off; do not repeat completed actions."   # same text run_cli.py uses

def _safe(job):
    try:
        run(job)
        for _ in range(20):   # long jobs hit the per-run step budget: keep going on their own
            j = store.get_job(job)
            if not j or j["status"] != "paused_steps": break
            store.add_history(job, "user", {"parts": [{"text": CONTINUE_NOTE}]}); run(job)
    except Exception as e:
        store.audit(job, "crash", {"error": repr(e), "trace": traceback.format_exc()[-800:]}); store.set_status(job, "paused_error", {"error": repr(e)})

def decide(approval_id, approve, note="", background=True):
    a = store.q("SELECT * FROM approvals WHERE id=?", (approval_id,))
    if not a: raise ValueError("no such approval")
    a = a[0]
    if a["status"] != "pending": return {"approval_id": approval_id, "status": a["status"], "note": "already decided"}
    if store.get_job(a["job_id"])["status"] in ("queued", "running"):
        return {"approval_id": approval_id, "status": "pending", "note": "the agent is still working; approve once it pauses for approval"}
    store.x("UPDATE approvals SET status=?, decided=?, note=? WHERE id=?", ("approved" if approve else "rejected", store.now(), note, approval_id))
    store.audit(a["job_id"], "approval_decided", {"approval_id": approval_id, "approved": approve, "note": note})
    if approve:
        args = json.loads(a["args"])
        try:
            res = tools._do_send(a["job_id"], args["draft_id"]); msg = f"Approval {approval_id} APPROVED and executed: {json.dumps(res)}"
        except ToolError as e:
            msg = f"Approval {approval_id} approved but the send reported an error: {e}. Check read_outbox before retrying; do not send twice."
        store.audit(a["job_id"], "action_executed", {"approval_id": approval_id, "result": msg[:300]})
    else:
        msg = f"Approval {approval_id} REJECTED by the human. Note: {note or 'none'}. Do not send it."
    pend = store.q("SELECT id FROM approvals WHERE job_id=? AND status='pending'", (a["job_id"],))
    if not pend:
        resume(a["job_id"], background, note=msg + " All pending approvals are decided. Continue: vendors reply after a few days, so use wait_days (about 7), then read_inbox, update the submittal log from any vendor reply with the message as evidence, re-check schedule_risk for changed items, then finish with the final report.")
    else:
        store.add_history(a["job_id"], "user", {"parts": [{"text": msg}]})
    return {"approval_id": approval_id, "status": "approved" if approve else "rejected"}
