import os
"""MCP server: lets another agent (e.g. Amber) hand 1 a job or call a single specialist.
Run:  python -m one.mcp_server            (stdio)
      python -m one.mcp_server --http     (streamable HTTP on :8765)
All outputs are structured JSON with sources and confidence."""
import json, sys, time
from mcp.server.fastmcp import FastMCP
from . import agent, store, specialists, linking, forecast, conductor, changes, brief as _brief, exposure as _exp, rfi as _rfi, explain as _expl, whatif as _wi, actions as _act, audit as _audit, site_intake as _si

mcp = FastMCP("one", host="0.0.0.0", port=8765)

def _job_view(jid):
    j = store.get_job(jid)
    if not j: return {"error": f"no such job {jid}"}
    return {"job_id": jid, "status": j["status"], "goal": j["goal"], "steps": j["step_count"],
            "result": json.loads(j["result"]) if j["result"] else None,
            "pending_approvals": store.q("SELECT id, summary FROM approvals WHERE job_id=? AND status='pending'", (jid,))}

@mcp.tool()
def run_job(goal: str, wait_seconds: int = 60) -> dict:
    """Hand 1 a construction job in plain English. Returns the job state; if it needs a human it returns pending_approvals.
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

@mcp.tool()
def link_records() -> dict:
    """Specialist (standalone, deterministic): link each procurement package to its PO and schedule activity, and vendors to email senders. Weak matches go to a human."""
    return {"packages": linking.link_packages(), "vendors": linking.link_vendors()}

@mcp.tool()
def forecast_delivery() -> dict:
    """Specialist (standalone, deterministic): early/likely/late delivery dates and float ranges per open submittal. The spread is a stated assumption, not fitted data."""
    return forecast.forecast_delivery(store.today())

@mcp.tool()
def site_intake(file_path: str, note: str = "") -> dict:
    """Specialist (standalone): turn a site photo, voice note or short video (a local file path) into proposed structured records with verbatim evidence, confidence and needs_human. Needs GEMINI_API_KEY. Writes nothing."""
    return _si.site_intake(file_path, note)

@mcp.tool()
def export_calendar() -> dict:
    """Specialist (standalone, deterministic): the .ics text (need-by, likely delivery, submittal due dates) for import into any calendar app."""
    from . import exports
    return {"ics": exports.export_ics(store.today()), "sources": ["submittals.csv", "purchase_orders.csv", "schedule.csv"], "confidence": 0.8, "needs_human": False}

@mcp.tool()
def parse_email(eml_path: str) -> dict:
    """Specialist (standalone): read a local .eml file: sender, matched vendor, dates mentioned with evidence, submittal ids, attachment names. Extraction only; writes nothing."""
    from . import exports
    return exports.parse_eml(open(eml_path, "rb").read())

@mcp.tool()
def ask_assistant(question: str) -> dict:
    """Ask the 1 assistant a question about the project. It calls the read-only tools and specialists, cites sources, flags needs_human, and cannot write or send. Needs a live model key (or a recorded example question offline)."""
    from . import assistant
    return assistant.ask(question)

@mcp.tool()
def review_package(package: str = "switchgear", order_by: str = "", budget_usd: float | None = None) -> dict:
    """Conduct the specialists for one procurement package (bid levelling, spec compliance, delivery forecast) and check their outputs against each other and against the order-by date and budget. Reports disagreements instead of smoothing them over. Never awards anything: it always asks a person."""
    return conductor.review_package(package, order_by or None, budget_usd, store.today())

@mcp.tool()
def audit_package(package: str = "switchgear", order_by: str = "", budget_usd: float | None = None) -> dict:
    """review_package, then re-open every cited source and check that each source resolves and each amount/date stated is supported by it. Adds an `audit` block; forces needs_human on any failure."""
    return _audit.audited(conductor.review_package(package, order_by or None, budget_usd, store.today()))

@mcp.tool()
def morning_brief(label: str = "morning") -> dict:
    """What to know today, from code only: what changed since the last brief, open items at risk with float ranges, and submittals over a week late. Every line cites a source. Sends nothing."""
    return _brief.morning_brief(store.today(), label)

@mcp.tool()
def po_exposure(delay_cost_per_day: float | None = None) -> dict:
    """Committed PO money sitting on packages the forecast says will miss their need-by date, with days late (likely and worst). Prices the delay only if delay_cost_per_day is given; none is assumed."""
    return _exp.po_exposure(store.today(), delay_cost_per_day)

@mcp.tool()
def draft_rfi(submittal_id: str, respond_by: str = "") -> dict:
    """Draft (never send) a clarification letter to the supplier from the verified spec deviations of one submittal, quoting spec and supplier text verbatim. A person sets the date and approves sending."""
    return _rfi.draft_rfi(submittal_id, None, respond_by or None)

@mcp.tool()
def explain_forecast(submittal_id: str) -> dict:
    """Walk through one forecast item step by step (status, review time, lead time, need-by, float) and say by when it must be approved to be on time. Code only; same assumptions as forecast_delivery."""
    return _expl.explain_forecast(submittal_id, store.today())

@mcp.tool()
def what_if_slip(submittal_id: str, days: int) -> dict:
    """What if this vendor slips by N days? Reruns the forecast with the delay and reports float and status before and after. Code only; nothing saved or sent."""
    return _wi.what_if_slip(submittal_id, days, store.today())

@mcp.tool()
def next_actions(limit: int = 10) -> dict:
    """Ranked list of what a person should do next (chase, ask for a decision, get a date), worst likely float first, each with who, why and sources. Suggests only; sends nothing."""
    return _act.next_actions(store.today(), limit)

@mcp.tool()
def vendor_scorecard() -> dict:
    """Per vendor: open submittals, days late, at-risk items and committed PO value, from the records. A summary, not a judgment."""
    return _act.vendor_scorecard(store.today())

@mcp.tool()
def what_changed(label: str = "default") -> dict:
    """What changed in the submittal log, purchase orders, documents and inbox since the last time this label looked (first call saves a baseline). Reports date slips, price moves, new documents and emails with their sources and which specialist to re-run. Read-only; a slip or price move is handed to a person."""
    return changes.what_changed(label, store.today())

@mcp.tool()
def public_holidays(country: str, year: int = 0, start: str = "", end: str = "") -> dict:
    """Free Nager.Date public holidays for a two-letter country code and year, optionally between start and end (YYYY-MM-DD). Public holidays only; site working days are set by local rules and the contract."""
    from . import holidays
    return holidays.public_holidays(country, year or None, start or None, end or None)

@mcp.tool()
def site_weather(place: str = "", latitude: float | None = None, longitude: float | None = None, days: int = 7) -> dict:
    """Free Open-Meteo forecast for a site (place name or coordinates): flags heavy rain, high gusts, freezing days against stated assumed thresholds."""
    from . import weather
    return weather.site_weather(place or None, latitude, longitude, days)

@mcp.tool()
def extract_text(file_path: str) -> dict:
    """Read a local .pdf, .docx, .xlsx or text file into numbered lines for citation. Scanned PDFs are reported, not guessed."""
    from . import exports
    return exports.extract_text(open(file_path, "rb").read(), os.path.basename(file_path))

if __name__ == "__main__":
    if "--http" in sys.argv: mcp.run(transport="streamable-http")
    else: mcp.run()
