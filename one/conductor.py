"""Package review: the conductor for challenge 1.2. One goal about a procurement package ("get the switchgear ordered by a date, within a budget")
is broken into steps, each handed to the right specialist (bid levelling, spec compliance, delivery forecast), and the outputs are then CHECKED
AGAINST EACH OTHER in code. Disagreements are reported, never smoothed over. It never awards anything: an award is irreversible, so the
result always asks a person. Dates come from code. No price, adder or date is invented. The bid-implied arrival assumes an award on the
as-of date and the bid's own weeks ARO, and says so."""
import re, datetime as dt
from pathlib import Path
from . import world, specialists, forecast

def _norm(s): return re.sub(r"\s*\(synthetic\)\s*", "", s or "", flags=re.I).strip().lower()

def _no_doc(msg): return bool(re.search(r"no (supplier document|datasheet|document|spec text) ", msg or "", re.I))

def _match_rows(keyword):
    k = keyword.lower()
    pos = [p for p in world.pos() if k in p["package"].lower()]
    subs = [s for s in world.submittals() if k in s["package"].lower()]
    return pos, subs

def _explain(d):
    """Fixed wording (no model): why this disagreement matters and who has to decide. Never adds a fact, number or date."""
    w = d.get("what", "") + " " + " ".join(d.get("between", []))
    if "budget" in w: return {"why_it_matters": "Awarding any bid would exceed the budget given in the goal.", "decide": "Project manager or owner: raise the budget, rescope, or re-bid."}
    if "not like-for-like" in w or "exclusions" in w: return {"why_it_matters": "The cheapest price may leave out scope the others include, so the ranking can reverse once exclusions are priced.", "decide": "Estimator: get the excluded items priced before comparing."}
    if "PO " in w and "bid" in w: return {"why_it_matters": "The bid and the purchase order for the same vendor disagree, so one of them is wrong or the scope changed.", "decide": "Procurement: confirm with the vendor which figure or lead time stands."}
    if "deviate" in w or "missing" in w: return {"why_it_matters": "The submitted product does not meet the spec as written; approving it as is would accept the deviation.", "decide": "Engineer of record: approve as noted, or reject and request a resubmittal (draft_rfi can draft the letter)."}
    return {"why_it_matters": "Two results disagree.", "decide": "A person reviews the sources listed."}

def review_package(keyword="switchgear", order_by=None, budget_usd=None, today=None, run=None):
    """run: optional dict of callables {"bids","compliance","forecast"} so tests can stub the specialists; defaults call the real ones."""
    today = today or dt.date.today()
    run = {"bids": specialists.level_bids, "compliance": specialists.check_compliance, "forecast": forecast.forecast_delivery, **(run or {})}
    pos, subs = _match_rows(keyword)
    if not pos and not subs:
        return {"error": f"no purchase order or submittal matches '{keyword}'", "needs_human": True, "confidence": 0}
    steps, checks, disagreements, sources, confs = [], [], [], [], []
    def step(name, specialist, fn, *a):
        try: r = fn(*a)
        except Exception as e: r = {"error": f"{type(e).__name__}: {e}", "needs_human": True, "confidence": 0}
        ok = "error" not in r
        steps.append({"step": name, "specialist": specialist, "ok": ok, "confidence": r.get("confidence", 0), "needs_human": r.get("needs_human", True),
                      **({"error": r["error"]} if not ok else {})})
        if ok: confs.append(float(r.get("confidence", 0))); sources.extend(r.get("sources", []))
        return r if ok else None
    bids = step(f"Level the bids for '{keyword}'", "bid_leveling", run["bids"], keyword)
    comps = {}
    for s in subs:
        if str(s.get("status", "")).lower().startswith("not submitted"): continue
        r = step(f"Check submittal {s['id']} against spec {s['spec_section']}", "spec_compliance", run["compliance"], s["id"])
        if r: comps[s["id"]] = r
        elif _no_doc(steps[-1].get("error", "")): steps[-1].update(ok=True, skipped=True, note="no datasheet on file for this submittal, so nothing to check; not counted as a failure")
    fc = step("Forecast delivery range for open submittals", "delivery_forecast", run["forecast"], today)
    items = [i for i in (fc or {}).get("ranked", []) if keyword.lower() in (i.get("package") or "").lower()]
    po_by_vendor = {}
    for p in pos: po_by_vendor.setdefault(_norm(world.vendors().get(p["vendor_id"], {}).get("name", "")), p)
    def bid_src(b):
        first = _norm(b.get("name", "")).split(" ")[0]
        mine = [x for x in (bids or {}).get("sources", []) if first and first in x.lower()]
        return mine or (bids or {}).get("sources", [])
    need_by = order_by or (min((p["need_by"] for p in pos if p.get("need_by")), default=None))
    # check 1: budget (like-for-like is NOT assumed, see check 3)
    priced = [b for b in (bids or {}).get("bidders", []) if b.get("base_price_usd")]
    if budget_usd is not None and priced:
        low = min(priced, key=lambda b: b["base_price_usd"])
        over = low["base_price_usd"] - budget_usd
        checks.append({"check": "budget", "result": "within budget" if over <= 0 else "over budget", "detail": f"lowest bid {low['name']} USD {low['base_price_usd']:,} vs budget USD {int(budget_usd):,}" + ("" if over <= 0 else f" (over by USD {over:,})"),
                       "sources": bid_src(low)})
        if over > 0: disagreements.append({"between": ["budget given in the goal", "every bid received"], "what": f"no bid is within the budget; the lowest is over by USD {over:,} before any unpriced exclusion"})
    # check 2: bid-implied arrival vs the date that matters
    if need_by:
        for b in (bids or {}).get("bidders", []):
            w = b.get("delivery_weeks")
            if not w: checks.append({"check": "delivery date", "bidder": b["name"], "result": "no delivery time in the bid", "sources": bid_src(b)}); continue
            arr = today + dt.timedelta(weeks=int(w)); slack = (dt.date.fromisoformat(need_by) - arr).days
            checks.append({"check": "delivery date", "bidder": b["name"], "result": "meets the date" if slack >= 0 else "misses the date",
                           "detail": f"award on {today} + {int(w)} weeks ARO = {arr}; date to meet {need_by}; slack {slack} days (assumes award today, no review time)",
                           "sources": bid_src(b)})
    # check 3: unpriced exclusions make prices not comparable
    if priced and len(priced) > 1:
        ex = {b["name"]: len(b.get("exclusions", [])) for b in priced}; low = min(priced, key=lambda b: b["base_price_usd"])
        if ex[low["name"]] >= max(ex.values()):
            disagreements.append({"between": ["price ranking", "scope coverage"], "what": f"the lowest price ({low['name']}) also has the most exclusions ({ex[low['name']]}); its price is not like-for-like with the others and no adder is invented"})
    # check 4: a bidder who is already a PO vendor: do the bid and the PO agree?
    for b in (bids or {}).get("bidders", []):
        po = po_by_vendor.get(_norm(b["name"]))
        if not po: continue
        src = [f"purchase_orders.csv#{po['po_id']}"] + bid_src(b)
        if b.get("base_price_usd") and abs(float(po["amount_usd_synthetic"]) - b["base_price_usd"]) > 0.05 * b["base_price_usd"]:
            disagreements.append({"between": [f"bid from {b['name']}", f"PO {po['po_id']}"], "what": f"bid USD {b['base_price_usd']:,} but the PO is USD {int(float(po['amount_usd_synthetic'])):,}", "sources": src})
        if b.get("delivery_weeks") and abs(int(po["lead_time_weeks"]) - int(b["delivery_weeks"])) >= 2:
            disagreements.append({"between": [f"bid from {b['name']}", f"PO {po['po_id']}"], "what": f"bid says {b['delivery_weeks']} weeks, PO says {po['lead_time_weeks']} weeks", "sources": src})
    # check 5: compliance of the current submittal vs delivery forecast vs bid-implied dates
    for sid, c in comps.items():
        dev = [i for i in c.get("items", []) if i.get("status") in ("deviates", "missing")]
        if dev:
            disagreements.append({"between": [f"submittal {sid} datasheet", "spec"], "what": f"{len(dev)} requirement(s) deviate or are missing: " + "; ".join(i["requirement"][:60] for i in dev[:4]),
                                  "sources": sorted({s for i in dev for s in i.get("sources", [])})})
    for it in items:
        if it.get("status") == "AT RISK" and need_by:
            checks.append({"check": "forecast", "result": "AT RISK", "detail": f"{it['submittal_id']}: likely delivery {it['delivery']['likely']}, float {it['float_days']['likely']} days (range {it['float_days']['worst']} to {it['float_days']['best']})", "sources": it.get("sources", [])})
    for d in disagreements: d.update(_explain(d))
    meets = [c["bidder"] for c in checks if c["check"] == "delivery date" and c["result"] == "meets the date"]
    rec = ("Bidders that meet the date: " + (", ".join(meets) if meets else "none") + ". Do not pick on price alone: see the exclusions and disagreements. Awarding is irreversible and needs a person.")
    failed = [s["step"] for s in steps if not s["ok"]]
    conf = min(confs) if confs else 0.0
    if failed: conf = min(conf, 0.4)
    out = {"package": keyword, "as_of": str(today), "plan": [s["step"] for s in steps], "steps": steps, "checks": checks, "disagreements": disagreements,
           "recommendation": rec, "decision_needed_from_person": True, "failed_steps": failed,
           "sources": sorted(set(sources)) or ["(none)"], "confidence": round(conf, 2), "needs_human": True,
           "note": "Not an award decision. Bid-implied arrival assumes award on the as-of date. Disagreements are listed so a person can resolve them; none are smoothed over."}
    return out
