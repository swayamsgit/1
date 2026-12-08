"""End-to-end extras: job history, report export, approval queue, CSV upload, scheduled runs + digest, audit search.
Pure code on top of the stores; none of this touches the agent prompts, so the recorded replay stays valid."""
import csv, io, json, threading, time, uuid
from datetime import datetime
from fastapi import APIRouter, Body
from fastapi.responses import HTMLResponse, PlainTextResponse
from pathlib import Path
from . import agent, store, config, telegram

router = APIRouter()
PAGE = Path(__file__).parent / "static" / "console.html"

@router.get("/console", response_class=HTMLResponse)
def console(): return PAGE.read_text()

def _ts(t): return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S") if t else ""

# 1. job history
@router.get("/api/history")
def history():
    out = []
    for j in store.q("SELECT * FROM jobs ORDER BY created DESC"):
        ap = store.q("SELECT status, count(*) n FROM approvals WHERE job_id=? GROUP BY status", (j["id"],))
        c = {a["status"]: a["n"] for a in ap}
        out.append({"id": j["id"], "goal": j["goal"], "status": j["status"], "steps": j["step_count"],
                    "created": _ts(j["created"]), "updated": _ts(j["updated"]),
                    "emails_sent": c.get("approved", 0), "pending": c.get("pending", 0), "rejected": c.get("rejected", 0)})
    return out

# 2. report export
def build_report(jid):
    j = store.get_job(jid)
    if not j: return None
    res = json.loads(j["result"]) if j["result"] else {}
    L = [f"# 1 job report: {jid}", "", f"**Goal:** {j['goal']}", f"**Status:** {j['status']}  |  **Steps:** {j['step_count']}",
         f"**Started:** {_ts(j['created'])}  |  **Last update:** {_ts(j['updated'])}", ""]
    if res:
        L += ["## Outcome", ""]
        for k, v in res.items():
            L.append(f"**{k}:** " + (json.dumps(v, indent=1) if not isinstance(v, str) else v)); L.append("")
    if res.get("findings"):
        try:
            from . import audit as _au
            a = _au.audit_findings(res["findings"])
            L += ["## Self-check of the findings (code, after the fact)", "", f"{a['ok']} of {a['checked']} findings check out: every cited source resolves and every dollar amount in the statement appears in a cited source."]
            L += [f"- NOT VERIFIED: {o['statement']} (unresolved: {o['unresolved_sources']}, amounts not found: {o['amounts_not_found']})" for o in a["items"] if not o["ok"]] + [""]
        except Exception as e: L += [f"(self-check unavailable: {type(e).__name__})", ""]
    u = store.get_usage(jid)
    L += ["## Model usage (live calls only)", "",
          (f"{u['calls']} model calls, {u['prompt_tokens']:,} prompt tokens, {u['output_tokens']:,} output tokens, {u['seconds']:.0f} s waiting on the model. Cost: $0 on free tiers." if u["calls"]
           else "No live model calls were made for this job (offline replay, or none recorded). Cost: $0."), ""]
    L += ["## Emails and approvals", ""]
    for a in store.q("SELECT * FROM approvals WHERE job_id=? ORDER BY created", (jid,)):
        L.append(f"- [{a['status']}] {a['summary']}" + (f" (note: {a['note']})" if a.get("note") else ""))
    L += ["", "## Log edits made", ""]
    for e in store.q("SELECT * FROM edits WHERE job_id=? ORDER BY id", (jid,)):
        L.append(f"- {e['row_id']}.{e['field']}: {e['old']!r} -> {e['new']!r} (evidence: {e['evidence']})")
    L += ["", "## Audit trail", ""]
    for r in store.read_audit(jid, 400):
        L.append(f"- {r.get('ts')} {r.get('kind')} " + (r.get("tool") or r.get("status") or ""))
    return "\n".join(L) + "\n"

@router.get("/api/jobs/{jid}/report.md")
def report(jid: str):
    r = build_report(jid)
    return PlainTextResponse(r if r else "not found", media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="{jid}-report.md"'})

# 3. approval queue
@router.get("/api/queue")
def queue():
    out = []
    for a in store.q("SELECT * FROM approvals WHERE status='pending' ORDER BY created"):
        args = json.loads(a["args"]); m = store.q("SELECT subject, body, recipient FROM mail WHERE id=?", (args.get("draft_id"),))
        out.append({"id": a["id"], "job": a["job_id"], "summary": a["summary"], "tool": a["tool"], "draft_id": args.get("draft_id"),
                    "mail": m[0] if m else None})
    return out

@router.post("/api/queue/{aid}/edit")
def edit(aid: str, body: dict = Body(...)):
    a = store.q("SELECT * FROM approvals WHERE id=? AND status='pending'", (aid,))
    if not a: return {"error": "not pending"}
    d = json.loads(a[0]["args"]).get("draft_id")
    if body.get("body") is not None: store.x("UPDATE mail SET body=? WHERE id=?", (body["body"], d))
    if body.get("subject") is not None: store.x("UPDATE mail SET subject=? WHERE id=?", (body["subject"], d))
    store.audit(a[0]["job_id"], "human_edit", {"approval": aid, "draft": d})
    return {"ok": True}

@router.post("/api/queue/approve_all")
def queue_all():
    pend = store.q("SELECT id FROM approvals WHERE status='pending'")
    for a in pend: agent.decide(a["id"], True, background=True)
    return {"approved": len(pend)}

# 4. CSV upload (replaces the submittal log; demo copy kept for reset)
REQ = ["id", "package", "title", "vendor_id", "due_date", "status"]
@router.post("/api/upload/submittals")
def upload(body: dict = Body(...)):
    from . import ingest
    text = body.get("csv", "")
    if not text.strip(): return {"error": "empty csv"}
    res = ingest.normalize(text)
    if "error" in res: return {"error": res["error"]}
    rows = res["rows"]
    if not rows: return {"error": "no readable rows", "rejected": res["rejected"], "warnings": res["warnings"]}
    live, demo = config.DATA / "submittals.csv", config.DATA / "submittals.csv.demo"
    if not demo.exists(): demo.write_text(live.read_text())
    cols = list(csv.DictReader(io.StringIO(demo.read_text())).fieldnames)
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows: w.writerow({c: r.get(c, "") for c in cols})
    live.write_text(buf.getvalue()); store.audit(None, "upload", {"rows": len(rows), "rejected": len(res["rejected"])})
    return {"ok": True, "rows": len(rows), "rejected": res["rejected"], "warnings": res["warnings"]}

@router.post("/api/upload/reset")
def upload_reset():
    live, demo = config.DATA / "submittals.csv", config.DATA / "submittals.csv.demo"
    if demo.exists(): live.write_text(demo.read_text())
    return {"ok": True}

# 5. scheduled runs + Telegram digest (kept in the world table; polled by a thread)
def _sched(): return [dict(id=r["k"][6:], **json.loads(r["v"])) for r in store.q("SELECT * FROM world WHERE k LIKE 'sched:%'")]

@router.get("/api/schedules")
def schedules(): return _sched()

@router.post("/api/schedules")
def add_schedule(body: dict = Body(...)):
    sid = uuid.uuid4().hex[:6]
    rec = {"goal": body["goal"], "every_min": max(1, int(body.get("every_min", 1440))), "next": time.time() + 5 if body.get("run_now") else time.time() + 60 * max(1, int(body.get("every_min", 1440))), "last_job": ""}
    store.x("INSERT INTO world VALUES(?,?)", ("sched:" + sid, json.dumps(rec))); return {"id": sid, **rec}

@router.delete("/api/schedules/{sid}")
def del_schedule(sid: str): store.x("DELETE FROM world WHERE k=?", ("sched:" + sid,)); return {"ok": True}

def digest():
    h = history()[:5]; pend = len(queue())
    lines = ["1 daily digest", f"{pend} email(s) awaiting approval"] + [f"- {j['id']} {j['status']} ({j['emails_sent']} sent): {j['goal'][:70]}" for j in h]
    try:
        from . import brief
        lines += ["", "Since the last digest:"] + brief.morning_brief(store.today(), "digest")["text"].split("\n")
    except Exception as e: lines.append(f"(brief unavailable: {type(e).__name__})")
    if telegram.enabled(): telegram.send_text("\n".join(lines))
    return "\n".join(lines)

@router.post("/api/digest")
def send_digest(): return {"text": digest(), "telegram": telegram.enabled()}

def tick():
    for s in _sched():
        if s["next"] <= time.time():
            s["next"] = time.time() + 60 * s["every_min"]
            s["last_job"] = agent.start(s["goal"], background=True)
            store.x("UPDATE world SET v=? WHERE k=?", (json.dumps({k: v for k, v in s.items() if k != "id"}), "sched:" + s["id"]))
            store.audit(s["last_job"], "scheduled_run", {"schedule": s["id"]}); digest()

def _loop():
    while True:
        try: tick()
        except Exception: pass
        time.sleep(20)

def start_scheduler(): threading.Thread(target=_loop, daemon=True).start()

# 6. audit search
@router.get("/api/audit")
def audit(q: str = "", kind: str = "", job: str = "", limit: int = 200):
    rows = store.read_audit(job or None, 5000)
    if kind: rows = [r for r in rows if r.get("kind") == kind]
    if q: rows = [r for r in rows if q.lower() in json.dumps(r, default=str).lower()]
    return rows[-limit:][::-1]

@router.get("/api/audit/kinds")
def kinds(): return sorted({r.get("kind") for r in store.read_audit(None, 5000)})
