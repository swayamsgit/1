"""Tool registry for the 1 agent. Every tool returns JSON with `sources` (file#row / doc#line / mail#id).
Tools marked irreversible never execute directly: they are queued for human approval."""
import hashlib
from datetime import date, timedelta
from . import store, world, specialists, config
from .config import DATA

class ToolError(Exception): pass

REGISTRY = {}
def tool(name, desc, params, required=(), irreversible=False):
    def deco(fn):
        REGISTRY[name] = {"fn": fn, "irreversible": irreversible,
                          "decl": {"name": name, "description": desc,
                                   "parameters": {"type": "object", "properties": params, "required": list(required)}}}
        return fn
    return deco

S = lambda d: {"type": "string", "description": d}
N = lambda d: {"type": "integer", "description": d}
B = lambda d: {"type": "boolean", "description": d}

def _ok(**kw): return kw

@tool("list_submittals", "List submittals from the submittal log. Filters are optional. Each row includes days_late computed against the project date.",
      {"status": S("exact status, e.g. 'Not submitted', 'Under review', 'Revise and resubmit'"), "vendor_id": S("e.g. V01"),
       "package": S("package name"), "min_days_late": N("only rows at least this many days late")})
def list_submittals(job, status=None, vendor_id=None, package=None, min_days_late=None):
    t = store.today(); out = []
    for r in world.submittals():
        if status and r["status"].lower() != status.lower(): continue
        if vendor_id and r["vendor_id"] != vendor_id: continue
        if package and package.lower() not in r["package"].lower(): continue
        dl = world.days_late(r, t)
        if min_days_late is not None and dl < int(min_days_late): continue
        out.append({**r, "days_late": dl})
    return _ok(project_date=t.isoformat(), count=len(out), rows=out, sources=[f"submittals.csv#{r['id']}" for r in out])

@tool("get_submittal", "Get one submittal by id (e.g. S-1) with its days_late.", {"id": S("submittal id")}, ["id"])
def get_submittal(job, id):
    r = world.submittal(id)
    if not r: raise ToolError(f"unknown submittal {id}")
    return _ok(row={**r, "days_late": world.days_late(r, store.today())}, sources=[f"submittals.csv#{id}"])

@tool("get_vendor", "Get a vendor's name and contact email by vendor id.", {"vendor_id": S("e.g. V01")}, ["vendor_id"])
def get_vendor(job, vendor_id):
    v = world.vendors().get(vendor_id)
    if not v: raise ToolError(f"unknown vendor {vendor_id}")
    return _ok(vendor=v, sources=[f"vendors.csv#{vendor_id}"])

@tool("list_purchase_orders", "List purchase orders, optionally by package.", {"package": S("package name")})
def list_purchase_orders(job, package=None):
    rows = [r for r in world.pos() if not package or package.lower() in r["package"].lower()]
    return _ok(rows=rows, sources=[f"purchase_orders.csv#{r['po_id']}" for r in rows])

@tool("get_schedule", "Read the project schedule (activities, need-by dates, predecessors). Optionally one activity id like A210.", {"activity_id": S("e.g. A210")})
def get_schedule(job, activity_id=None):
    rows = [r for r in world.schedule() if not activity_id or r["activity_id"] == activity_id]
    return _ok(rows=rows, sources=[f"schedule.csv#{r['activity_id']}" for r in rows])

@tool("schedule_risk", "Compute schedule float for a submittal (deterministic date math: approval + fabrication lead vs need-by). Use this, never estimate dates yourself.",
      {"submittal_id": S("e.g. S-1")}, ["submittal_id"])
def schedule_risk(job, submittal_id):
    r = world.schedule_risk(submittal_id, store.today())
    if not r: raise ToolError(f"cannot compute risk for {submittal_id}")
    return r

@tool("rank_delivery_risk", "Specialist: rank all open submittals by schedule float, most at-risk first.", {})
def rank_delivery_risk(job):
    return specialists.delivery_risk(store.today())

@tool("read_inbox", "Read delivered emails in the project inbox (delivered up to the project date).", {"since_day": S("YYYY-MM-DD, optional"), "from_contains": S("filter sender")})
def read_inbox(job, since_day=None, from_contains=None):
    t = store.today().isoformat()
    rows = store.q("SELECT * FROM mail WHERE box='inbox' AND day<=? ORDER BY day, id", (t,))
    if since_day: rows = [r for r in rows if r["day"] >= since_day]
    if from_contains: rows = [r for r in rows if from_contains.lower() in r["sender"].lower()]
    return _ok(project_date=t, count=len(rows), messages=[{k: r[k] for k in ("id", "day", "sender", "subject", "body")} for r in rows],
               sources=[f"mail#{r['id']}" for r in rows])

@tool("read_outbox", "List emails already sent from this project mailbox.", {})
def read_outbox(job):
    rows = store.q("SELECT * FROM mail WHERE box='outbox' ORDER BY day, id")
    return _ok(count=len(rows), messages=[{k: r[k] for k in ("id", "day", "recipient", "subject", "related")} for r in rows], sources=[f"mail#{r['id']}" for r in rows])

@tool("read_document", "Read a supplier document, bid or spec by filename from docs/ or specs/, with line numbers for citation.", {"path": S("e.g. docs/S-002_switchgear_datasheet.txt or specs/26_13_13.txt")}, ["path"])
def read_document(job, path):
    p = (DATA / path).resolve()
    if DATA.resolve() not in p.parents or not p.exists(): raise ToolError(f"no such document {path}")
    if p.suffix.lower() in (".pdf", ".docx", ".xlsx"):
        from . import exports; r = exports.extract_text(p.read_bytes(), p.name)
        if "error" in r: raise ToolError(r["error"])
        return _ok(path=path, text=r["text"], sources=[f"{path}#L{i}" for i in range(1, r["line_count"] + 1)] + [path])
    lines = p.read_text().splitlines()
    return _ok(path=path, text="\n".join(f"L{i}: {l}" for i, l in enumerate(lines, 1)), sources=[f"{path}#L{i}" for i in range(1, len(lines) + 1)] + [path])

@tool("list_documents", "List available supplier documents, bids and specs.", {})
def list_documents(job):
    files = sorted(str(p.relative_to(DATA)) for d in ("docs", "specs") for p in sorted((DATA / d).glob("*")) if p.suffix.lower() in (".txt", ".pdf", ".docx", ".xlsx"))
    return _ok(files=files, sources=files)

@tool("check_compliance", "Specialist: compare a submittal's supplier document against its spec section. Returns complies/deviates/missing per requirement with verbatim citations and a confidence.", {"submittal_id": S("e.g. S-002")}, ["submittal_id"])
def check_compliance(job, submittal_id): return specialists.check_compliance(submittal_id)

@tool("level_bids", "Specialist: level competing bids for a package onto a common scope and flag hidden exclusions. package_keyword like 'switchgear'.", {"package_keyword": S("e.g. switchgear")}, ["package_keyword"])
def level_bids(job, package_keyword): return specialists.level_bids(package_keyword)

@tool("draft_email", "Create an email draft (nothing is sent). Recipient must be a known vendor or an address seen in the inbox.",
      {"to": S("recipient email"), "subject": S("subject"), "body": S("plain-text body, polite and specific; cite submittal ids and dates"),
       "related_submittals": S("comma-separated submittal ids this email is about")}, ["to", "subject", "body"])
def draft_email(job, to, subject, body, related_submittals=""):
    known = {v["email"] for v in world.vendors().values()} | {m["sender"] for m in store.q("SELECT sender FROM mail WHERE box='inbox'")}
    if to not in known: raise ToolError(f"{to} is not a known contact; refusing to invent recipients")
    key = store.action_key("draft_email", {"to": to, "subject": subject, "body": body})
    prior = store.done_action(key)
    if prior: return {**prior, "note": "identical draft already exists, reusing it"}
    did = "D-" + key[:6]   # deterministic so a recorded run replays byte for byte
    store.x("INSERT INTO mail VALUES(?,?,?,?,?,?,?,?,?)", (did, "draft", store.today().isoformat(), "me@harbor-gc.example", to, subject, body, related_submittals, "draft"))
    res = _ok(draft_id=did, to=to, subject=subject, sources=[f"mail#{did}"])
    store.record_action(key, job, "draft_email", res); return res

@tool("send_email", "Send a drafted email. IRREVERSIBLE: this is queued for human approval and only goes out once approved.", {"draft_id": S("id returned by draft_email")}, ["draft_id"], irreversible=True)
def send_email(job, draft_id):
    return _do_send(job, draft_id)

def _do_send(job, draft_id):
    rows = store.q("SELECT * FROM mail WHERE id=?", (draft_id,))
    if not rows or rows[0]["box"] not in ("draft", "outbox"): raise ToolError(f"no draft {draft_id}")
    m = rows[0]
    key = store.action_key("send_email", {"draft_id": draft_id})
    prior = store.done_action(key)
    if prior: return {**prior, "note": "already sent earlier, not sent again (idempotent)"}
    # record first, then perform, so a crash after sending can never lead to a second send
    store.x("UPDATE mail SET box='outbox', day=? WHERE id=?", (store.today().isoformat(), draft_id))
    res = _ok(sent=True, id=draft_id, to=m["recipient"], day=store.today().isoformat(), sources=[f"mail#{draft_id}"])
    store.record_action(key, job, "send_email", res)
    _schedule_reply(m)
    if config.CHAOS and not store.done_action("chaos:" + draft_id) and sum(1 for _ in store.q("SELECT 1 FROM actions WHERE tool='send_email'")) == 2:
        store.record_action("chaos:" + draft_id, job, "chaos", {"x": 1})
        raise ToolError("SMTP connection timed out after the server accepted the message (simulated fault). Delivery state unknown.")
    return res

def _schedule_reply(m):
    """The simulated world: vendors answer after a delay, depending on their behaviour. Not agent logic."""
    vendors = world.vendors(); beh = world.behaviours(); tpl = world.templates()
    v = next((v for v in vendors.values() if v["email"] == m["recipient"]), None)
    if not v: return
    b = beh[v["vendor_id"]]
    if b["behaviour"] == "never": return
    sids = [s.strip() for s in (m["related"] or "").split(",") if s.strip()] or ["(unspecified)"]
    for sid in sids[:3]:
        when = store.today() + timedelta(days=b["delay_days"])
        promised = when + timedelta(days=10 if b["behaviour"] == "responsive" else 21)
        body = tpl[b["behaviour"]].format(sid=sid, date=promised.isoformat(), vendor=v["name"])
        store.x("INSERT OR IGNORE INTO mail VALUES(?,?,?,?,?,?,?,?,?)",
                (f"M-R{hashlib.sha1((m['id'] + sid).encode()).hexdigest()[:5]}", "inbox", when.isoformat(), v["email"], "me@harbor-gc.example", f"Re: {m['subject']}", body, sid, "scheduled"))

@tool("update_submittal", "Update the submittal log. Allowed fields: expected_resubmit (YYYY-MM-DD), status, notes. You MUST cite evidence_ref, a source you already read in this job (e.g. mail#M-R1a2b3). Reversible and logged.",
      {"id": S("submittal id"), "field": S("expected_resubmit | status | notes"), "value": S("new value"), "evidence_ref": S("a source ref you have seen, e.g. mail#M-002")},
      ["id", "field", "value", "evidence_ref"])
def update_submittal(job, id, field, value, evidence_ref):
    if field not in ("expected_resubmit", "status", "notes"): raise ToolError("field not allowed")
    r = world.submittal(id)
    if not r: raise ToolError(f"unknown submittal {id}")
    if evidence_ref not in store.seen_refs(job): raise ToolError(f"evidence_ref {evidence_ref} was not read in this job; read it first")
    if field == "expected_resubmit": date.fromisoformat(value)
    store.x("INSERT INTO edits(job_id,table_name,row_id,field,old,new,evidence,ts) VALUES(?,?,?,?,?,?,?,?)",
            (job, "submittals", id, field, r.get(field, ""), value, evidence_ref, store.now()))
    return _ok(updated=id, field=field, old=r.get(field, ""), new=value, evidence=evidence_ref, sources=[f"submittals.csv#{id}"])

@tool("wait_days", "Let project time pass (simulated). Vendor replies scheduled in that window are delivered. Use when you are waiting on someone.", {"days": N("1 to 30")}, ["days"])
def wait_days(job, days):
    if store.q("SELECT 1 FROM approvals WHERE job_id=? AND status='pending'", (job,)):
        raise ToolError("emails are still waiting for human approval; time cannot pass until they are decided. Call finish and list them as queued.")
    days = max(1, min(30, int(days))); t = store.advance(days)
    new = store.q("SELECT id FROM mail WHERE box='inbox' AND day>? AND day<=?", ((t - timedelta(days=days)).isoformat(), t.isoformat()))
    return _ok(project_date=t.isoformat(), new_messages=len(new), sources=[])

@tool("ask_human", "Pause and ask the human a question you cannot resolve from the data. Use instead of guessing.", {"question": S("specific question")}, ["question"])
def ask_human(job, question): return {"__ask_human": question}

@tool("finish", "End the job with the report. Every finding needs sources you actually read and a confidence 0-1. Put anything unsure under needs_human. Do not call finish until the job is complete.",
      {"summary": S("short report back to the project engineer"),
       "findings": {"type": "array", "items": {"type": "object", "properties": {"statement": {"type": "string"}, "sources": {"type": "array", "items": {"type": "string"}}, "confidence": {"type": "number"}}, "required": ["statement", "sources", "confidence"]}},
       "actions_taken": {"type": "array", "items": {"type": "string"}},
       "needs_human": {"type": "array", "items": {"type": "string"}}},
      ["summary", "findings"])
def finish(job, summary, findings, actions_taken=None, needs_human=None):
    seen = store.seen_refs(job); clean, flagged = [], list(needs_human or [])
    for f in findings:
        srcs = list(f.get("sources", [])); bad = [s for s in srcs if s not in seen]
        conf = float(f.get("confidence", 0))
        if not srcs or bad:
            flagged.append(f"UNVERIFIED (sources not read in this job: {bad or 'none cited'}): {f['statement']}")
            continue
        if conf < config.CONFIDENCE_THRESHOLD:
            flagged.append(f"LOW CONFIDENCE {conf:.2f}: {f['statement']}"); continue
        clean.append({"statement": f["statement"], "sources": srcs, "confidence": conf})
    return {"__finish": {"summary": summary, "findings": clean, "actions_taken": actions_taken or [], "needs_human": flagged}}

def declarations(): return [t["decl"] for t in REGISTRY.values()]


@tool("note", "Save short working notes (ids, dates, decisions, what is done) that stay in front of you on every later step. Older tool results are shortened to fit small context windows, so note what you will need.", {"text": S("short note, under 600 characters")}, ["text"])
def note(job, text):
    k = "note:" + job
    cur = store.q("SELECT v FROM world WHERE k=?", (k,)); old = cur[0]["v"] if cur else ""
    new = (old + "\n- " + str(text)[:600]).strip()
    if len(new) > 3000: new = new[-3000:]
    store.x("INSERT OR REPLACE INTO world VALUES(?,?)", (k, new))
    return _ok(saved=True, notes_chars=len(new))

# Optional extra specialist tools for the planning agent. OFF by default: adding tools changes the model request, which
# would invalidate the recorded offline replay cache. Enable with ONE_EXTRA_TOOLS=1 when running against a live provider.
import os as _os
if _os.environ.get("ONE_EXTRA_TOOLS") == "1":
    from . import linking as _linking, forecast as _forecast, exports as _exports

    @tool("link_records", "Specialist: link each procurement package to its PO and schedule activity, and vendors to email senders. Weak matches come back needs_human.", {})
    def link_records(job): return {"packages": _linking.link_packages(), "vendors": _linking.link_vendors(), "sources": ["submittals.csv", "purchase_orders.csv", "schedule.csv", "vendors.csv"]}

    @tool("forecast_delivery", "Specialist: early/likely/late delivery dates and float ranges for every open submittal. The spread is an assumption stated in the result. Prefer this over a single date when reporting risk.", {})
    def forecast_delivery(job): return _forecast.forecast_delivery(store.today())

    @tool("export_calendar", "Specialist: build an .ics calendar text of need-by, likely delivery and submittal due dates. Returns the event list and a count; the file itself is served by the console.", {})
    def export_calendar(job):
        ev = _exports.calendar_events(store.today())
        return {"events": ev[:50], "event_count": len(ev), "download": "/api/export/calendar.ics", "sources": ["submittals.csv", "purchase_orders.csv", "schedule.csv"], "confidence": 0.8, "needs_human": False}
