"""The 1 assistant: ask a question in plain English, get a cited answer.
One planning loop that can call every READ-ONLY tool (the log, POs, schedule, mail, documents) and every specialist
(compliance, bid levelling, delivery risk, record linking, delivery forecast, calendar export). It cannot write or send:
it has no write tools at all. When the right answer is an action (chase a vendor, update the log), it proposes a job;
that job runs through the normal agent loop and its approval gate when a person starts it.
Trust checks done in CODE, not by the model: every cited source must be one a tool actually returned in this
conversation, otherwise the claim is marked unverified and the answer is flagged needs_human."""
import json, os
from pathlib import Path
from . import store, llm, tools, config, linking, forecast, exports, weather, holidays, brief, exposure, rfi
from .tools import REGISTRY, ToolError

READ_TOOLS = ["list_submittals", "get_submittal", "get_vendor", "list_purchase_orders", "get_schedule", "schedule_risk", "rank_delivery_risk",
              "read_inbox", "read_outbox", "list_documents", "read_document", "check_compliance", "level_bids"]
CACHE = config.ROOT / "data" / "assistant_cache.json"
MAX_STEPS = 16

SYSTEM = """You are the 1 assistant for a general contractor's project engineer (procurement, submittals, schedule). Answer the question using your tools, then call answer.
Rules:
1. Ground every claim in tool results. Never invent vendors, submittals, dates, prices or sources. If the data does not say, say so.
2. Never do date arithmetic yourself: use schedule_risk, rank_delivery_risk or forecast_delivery.
3. Cite file refs (submittals.csv#S-1, mail#M-002) in findings; a finding that rests on a specialist's calculation may also cite the specialist's name. Prefer a specialist over reading raw data when one fits: check_compliance, level_bids, rank_delivery_risk, forecast_delivery, link_records.
4. You cannot send email or change the log. If the best answer is an action, put it in proposed_job as a plain-English goal; a person starts it and approves each email.
5. When a tool reports low confidence, deviations or needs_human, say so; do not smooth it over.
6. Be brief. Each finding is one sentence with the refs it came from (e.g. submittals.csv#S-1, mail#M-002, docs/...#L3)."""

def _spec(name, desc, params, fn, required=()):
    return {"fn": fn, "decl": {"name": name, "description": desc, "parameters": {"type": "object", "properties": params, "required": list(required)}}}

def _registry():
    reg = {n: {"fn": REGISTRY[n]["fn"], "decl": REGISTRY[n]["decl"]} for n in READ_TOOLS if n in REGISTRY}
    reg["link_records"] = _spec("link_records", "Link each procurement package to its PO and schedule activity, and vendors to email senders. Weak matches come back needs_human.", {},
        lambda job: {"packages": linking.link_packages(), "vendors": linking.link_vendors(), "sources": ["submittals.csv", "purchase_orders.csv", "schedule.csv", "vendors.csv"]})
    reg["forecast_delivery"] = _spec("forecast_delivery", "Early/likely/late delivery dates and float ranges for every open submittal. The spread is an assumption stated in the result.", {},
        lambda job: forecast.forecast_delivery(store.today()))
    reg["export_calendar"] = _spec("export_calendar", "Summarize the calendar events (need-by, likely delivery, due dates) and give the .ics download link.", {},
        lambda job: {"event_count": len(exports.calendar_events(store.today())), "events": exports.calendar_events(store.today())[:20], "download": "/api/export/calendar.ics",
                     "sources": ["submittals.csv", "purchase_orders.csv", "schedule.csv"], "confidence": 0.8, "needs_human": False})
    reg["site_weather"] = _spec("site_weather", "Free weather forecast (Open-Meteo) for a site given as a place name or coordinates: flags heavy rain, high gusts and freezing days against stated thresholds. The project data has no site address; ask the user for one if needed.",
        {"place": {"type": "string"}, "latitude": {"type": "number"}, "longitude": {"type": "number"}, "days": {"type": "integer", "description": "1-14"}},
        lambda job, place=None, latitude=None, longitude=None, days=7: weather.site_weather(place, latitude, longitude, days))
    reg["public_holidays"] = _spec("public_holidays", "Free public holidays (Nager.Date) for a country and year, optionally between start and end dates (YYYY-MM-DD). The project data has no country; ask the user if needed. Use it to check whether a need-by or delivery date lands on a holiday.",
        {"country": {"type": "string", "description": "two-letter code, e.g. US"}, "year": {"type": "integer"}, "start": {"type": "string"}, "end": {"type": "string"}},
        lambda job, country=None, year=None, start=None, end=None: holidays.public_holidays(country, year, start, end))
    reg["morning_brief"] = _spec("morning_brief", "Code-only brief of what to know today: what changed since the last brief, open items at risk with float ranges, submittals over a week late. Read-only here (no snapshot saved).",
        {}, lambda job: brief.morning_brief(store.today(), "assistant", save=False))
    reg["po_exposure"] = _spec("po_exposure", "Committed PO money on packages the forecast says miss their need-by date, with days late. Prices a delay only if delay_cost_per_day is given; never assume one.",
        {"delay_cost_per_day": {"type": "number"}}, lambda job, delay_cost_per_day=None: exposure.po_exposure(store.today(), delay_cost_per_day))
    reg["draft_rfi"] = _spec("draft_rfi", "Draft (never send) a clarification letter to the supplier for one submittal, from its verified spec deviations, quoting spec and supplier text verbatim. Only for a submittal that has a supplier document on file.",
        {"submittal_id": {"type": "string"}}, lambda job, submittal_id: rfi.draft_rfi(submittal_id), ["submittal_id"])
    S = {"type": "string"}
    reg["answer"] = _spec("answer", "Give the final answer. Call this once, last.", {
        "summary": {"type": "string", "description": "2-4 sentence answer"},
        "findings": {"type": "array", "items": {"type": "object", "properties": {"claim": S, "sources": {"type": "array", "items": S}}, "required": ["claim", "sources"]}},
        "confidence": {"type": "number", "description": "0 to 1"}, "needs_human": {"type": "boolean"},
        "proposed_job": {"type": "string", "description": "optional plain-English job for the full agent if an action is needed (nothing runs until a person starts it)"}},
        lambda job, **kw: kw, ["summary", "findings", "confidence", "needs_human"])
    return reg

def _refs_in(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "sources" and isinstance(v, list): out.update(str(x) for x in v)
            else: _refs_in(v, out)
    elif isinstance(obj, list):
        for v in obj: _refs_in(v, out)

def _ref_ok(ref, seen):
    base = ref.split("#")[0]
    return ref in seen or any(x.startswith(ref) or ref.startswith(x) for x in seen) or base in seen

def ask(question, history=None, max_steps=MAX_STEPS):
    reg = _registry(); decls = [r["decl"] for r in reg.values()]
    prior = "".join(f"\nEarlier question: {h['q']}\nEarlier answer: {h['a']}" for h in (history or [])[-3:])
    contents = [{"role": "user", "parts": [{"text": f"QUESTION: {question}{prior}\nProject date today: {store.today().isoformat()}."}]}]
    seen, trace, u0 = set(), [], dict(llm.USAGE)
    llm._tl.cache = str(CACHE) if llm.provider() == "offline" or os.environ.get("ONE_RECORD") == "1" else None
    try:
        for _ in range(max_steps):
            try: mc = llm.step(SYSTEM, contents, decls)
            except llm.LLMError as e:
                msg = str(e)
                if "offline replay" in msg: msg = "Offline replay only has recorded answers for the example questions. Ask one of those, or set GEMINI_API_KEY (free) to ask anything."
                return {"error": msg, "needs_human": True, "confidence": 0, "trace": trace}
            contents.append({"role": "model", "parts": mc["parts"]})
            calls = [p["functionCall"] for p in mc["parts"] if "functionCall" in p]
            if not calls: contents.append({"role": "user", "parts": [{"text": "Call a tool, or call answer."}]}); continue
            outs = []
            for c in calls:
                name, args = c["name"], c.get("args") or {}
                if name == "answer":
                    return _finish(args, seen, trace, u0)
                spec = reg.get(name)
                try: res = spec["fn"]("assistant", **args) if spec else {"error": f"unknown tool {name}"}
                except ToolError as e: res = {"error": str(e)}
                except TypeError as e: res = {"error": f"bad arguments: {e}"}
                except Exception as e: res = {"error": f"tool failed: {type(e).__name__}: {e}"}
                _refs_in(res, seen); seen.add(name); trace.append({"tool": name, "args": args, "ok": "error" not in res})
                outs.append({"functionResponse": {"name": name, "response": {"result": tools_trim(res)}}})
            contents.append({"role": "user", "parts": outs})
        return {"error": "step limit reached without an answer", "needs_human": True, "confidence": 0, "trace": trace}
    finally:
        llm._tl.cache = None

def tools_trim(res, limit=12000):
    s = json.dumps(res, default=str)
    return res if len(s) <= limit else {"truncated": True, "preview": s[:limit]}

def _finish(a, seen, trace, u0):
    findings, bad = [], 0
    for f in a.get("findings") or []:
        if not isinstance(f, dict): f = {"claim": str(f), "sources": []}  # malformed finding from a weaker model: kept, but unverified
        srcs = [str(x) for x in (f.get("sources") or [])]
        unver = [x for x in srcs if not _ref_ok(x, seen)]
        if unver or not srcs: bad += 1
        from . import audit as _au
        am = _au.audit_findings([{"statement": f.get("claim", ""), "sources": [x for x in srcs if "." in x.split("#")[0]]}])["items"][0]
        # a dollar amount in the claim that no cited file contains is not proven by its sources (code-computed amounts must cite the specialist)
        unsupported = am["amounts_not_found"] if not am["unresolved_sources"] and any("." in x.split("#")[0] for x in srcs) else []
        if unsupported: bad += 1
        findings.append({"claim": f.get("claim", ""), "sources": srcs, "unverified_sources": unver, "verified": bool(srcs) and not unver and not unsupported,
                         **({"amounts_not_in_sources": unsupported} if unsupported else {})})
    conf = float(a.get("confidence") or 0)
    out = {"summary": a.get("summary", ""), "findings": findings, "confidence": min(conf, 0.5) if bad else conf,
           "needs_human": bool(a.get("needs_human")) or bad > 0, "proposed_job": a.get("proposed_job") or None,
           "sources": sorted({x for f in findings for x in f["sources"] if _ref_ok(x, seen)}) or ["(none cited)"],
           "tools_used": [t["tool"] for t in trace], "usage": {k: round(llm.USAGE[k] - u0[k], 2) for k in llm.USAGE}}
    if bad: out["warning"] = f"{bad} finding(s) cite a source no tool returned, or cite none. Marked unverified; check before relying on them."
    return out

EXAMPLES = [
    "Which three open submittals are most at risk of delaying the schedule, and how sure are we?",
    "Does the 480V switchgear shop drawing submittal (S-002) comply with its spec section?",
    "Which vendors have not replied, and what should I chase first?",
]
