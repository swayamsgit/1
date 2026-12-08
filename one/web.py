"""Web console for 1. Run: uvicorn one.web:app --port 8000"""
import json
from pathlib import Path
from fastapi import FastAPI, Body
from fastapi.responses import HTMLResponse, JSONResponse
import base64, tempfile, os
from . import agent, store, config, llm, whatsapp, telegram, extras, exports, assistant, linking, forecast, conductor, changes, site_intake

app = FastAPI(title="1")
app.include_router(whatsapp.router)
app.include_router(extras.router)
@app.on_event("startup")
def _wa(): whatsapp.start_poller(); telegram.start_poller(); extras.start_scheduler()
STATIC = Path(__file__).parent / "static"

@app.get("/", response_class=HTMLResponse)
def index(): return (STATIC / "index.html").read_text()

def _view(j):
    return {**j, "result": json.loads(j["result"]) if j["result"] else None}

@app.get("/api/jobs")
def jobs(): return [_view(j) for j in store.q("SELECT * FROM jobs ORDER BY created DESC")]

@app.post("/api/jobs")
def create(body: dict = Body(...)):
    return {"job_id": agent.start(body["goal"], background=True)}

@app.get("/api/jobs/{jid}")
def job(jid: str):
    j = store.get_job(jid)
    if not j: return JSONResponse({"error": "job not found"}, status_code=404)
    return {"job": _view(j), "log": store.read_audit(jid, 400),
            "approvals": store.q("SELECT * FROM approvals WHERE job_id=? ORDER BY created", (jid,)),
            "emails": {a["id"]: store.q("SELECT body, subject, recipient FROM mail WHERE id=?", (json.loads(a["args"]).get("draft_id"),)) for a in store.q("SELECT * FROM approvals WHERE job_id=?", (jid,))}}

@app.post("/api/approvals/{aid}")
def decide(aid: str, body: dict = Body(...)):
    return agent.decide(aid, bool(body.get("approve")), body.get("note", ""), background=True)

@app.post("/api/jobs/{jid}/approve_all")
def approve_all(jid: str):
    pend = store.q("SELECT id FROM approvals WHERE job_id=? AND status='pending'", (jid,))
    for a in pend: agent.decide(a["id"], True, background=True)
    return {"approved": len(pend)}

@app.post("/api/jobs/{jid}/answer")
def answer(jid: str, body: dict = Body(...)):
    agent.resume(jid, True, note="Human answer: " + body["answer"]); return {"ok": True}

@app.post("/api/jobs/{jid}/resume")
def resume(jid: str):
    agent.resume(jid, True, note=agent.CONTINUE_NOTE); return {"ok": True}

@app.get("/api/world")
def world():
    return {"today": store.today().isoformat(),
            "inbox": store.q("SELECT id,day,sender,subject,body FROM mail WHERE box='inbox' AND day<=? ORDER BY day DESC", (store.today().isoformat(),)),
            "outbox": store.q("SELECT id,day,recipient,subject FROM mail WHERE box='outbox' ORDER BY day DESC"),
            "edits": store.q("SELECT row_id,field,old,new,evidence FROM edits ORDER BY id DESC"),
            "llm": {"model": config.MODEL, "provider": llm.provider(), **llm.USAGE}}

@app.post("/api/time/advance")
def advance(body: dict = Body(...)): return {"today": store.advance(int(body.get("days", 1))).isoformat()}

@app.post("/api/reset")
def reset(): store.reset(True); return {"ok": True}

@app.get("/api/specialists/link_records")
def sp_link(): return {"packages": linking.link_packages(), "vendors": linking.link_vendors()}

@app.get("/api/specialists/what_changed")
def sp_changed(label: str = "default"): return changes.what_changed(label, store.today())

@app.get("/api/specialists/morning_brief")
def sp_brief(label: str = "morning"):
    from . import brief as _b
    return _b.morning_brief(store.today(), label)
@app.get("/api/specialists/po_exposure")
def sp_exp(delay_cost_per_day: float | None = None):
    from . import exposure as _e
    return _e.po_exposure(store.today(), delay_cost_per_day)
@app.get("/api/specialists/draft_rfi")
def sp_rfi(submittal_id: str, respond_by: str = ""):
    from . import rfi as _r
    return _r.draft_rfi(submittal_id, None, respond_by or None)
@app.get("/api/specialists/explain_forecast")
def sp_explain(submittal_id: str):
    from . import explain as _x
    return _x.explain_forecast(submittal_id, store.today())
@app.get("/api/specialists/what_if_slip")
def sp_whatif(submittal_id: str, days: int = 7):
    from . import whatif as _w
    return _w.what_if_slip(submittal_id, days, store.today())
@app.get("/api/specialists/next_actions")
def sp_next(limit: int = 10):
    from . import actions as _a
    return _a.next_actions(store.today(), limit)
@app.get("/api/specialists/vendor_scorecard")
def sp_vs():
    from . import actions as _a
    return _a.vendor_scorecard(store.today())
@app.get("/api/specialists/audit_package")
def sp_audit(package: str = "switchgear", order_by: str = "", budget_usd: float | None = None):
    from . import audit as _a
    return _a.audited(conductor.review_package(package, order_by or None, budget_usd, store.today()))
@app.get("/api/specialists/review_package")
def sp_review(package: str = "switchgear", order_by: str = "", budget_usd: float | None = None): return conductor.review_package(package, order_by or None, budget_usd, store.today())

@app.get("/api/specialists/forecast_delivery")
def sp_forecast(): return forecast.forecast_delivery(store.today())

from fastapi.responses import Response
@app.post("/api/assistant")
def ask_assistant(body: dict = Body(...)): return assistant.ask(str(body.get("question", ""))[:1000], body.get("history"))

@app.get("/api/assistant/examples")
def assistant_examples(): return {"examples": assistant.EXAMPLES, "mode": llm.provider()}

@app.get("/api/export/calendar.ics")
def ex_ics(): return Response(exports.export_ics(store.today()), media_type="text/calendar", headers={"Content-Disposition": "attachment; filename=one-schedule.ics"})

@app.get("/api/export/log.xlsx")
def ex_xlsx():
    try: data = exports.export_xlsx(store.today())
    except ImportError: return JSONResponse({"error": "openpyxl is not installed (pip install openpyxl)"}, 501)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=one-log.xlsx"})

@app.post("/api/import/xlsx")
def im_xlsx(body: dict = Body(...)):
    try: return exports.import_xlsx(base64.b64decode(body["data_base64"]))
    except ImportError: return JSONResponse({"error": "openpyxl is not installed"}, 501)

@app.post("/api/import/document")
def im_doc(body: dict = Body(...)):
    return exports.extract_text(base64.b64decode(body["data_base64"]), str(body.get("filename", "file.txt")))

@app.post("/api/import/eml")
def im_eml(body: dict = Body(...)): return exports.parse_eml(base64.b64decode(body["data_base64"]))

@app.post("/api/specialists/site_intake")
def sp_intake(body: dict = Body(...)):
    """JSON body: {filename, data_b64, note}. Returns proposed records; nothing is applied."""
    name = os.path.basename(body.get("filename", "upload.jpg"))
    try: raw = base64.b64decode(body.get("data_b64", ""), validate=True)
    except Exception: return JSONResponse({"error": "data_b64 is not valid base64"}, status_code=400)
    with tempfile.TemporaryDirectory() as d:
        pth = os.path.join(d, name); open(pth, "wb").write(raw)
        return site_intake.site_intake(pth, body.get("note", ""))
