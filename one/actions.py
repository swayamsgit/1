"""Ranked "what should a person do next" list and a vendor scorecard. Both are code only: they re-use the forecast, the submittal log and the PO register,
add no data, and decide nothing. Each action names who must act, what, why, and its source. Ranking is plain arithmetic (worst likely float first)."""
from . import world, forecast, exposure, store

def next_actions(today=None, limit=10):
    today = today or store.today()
    fc = forecast.forecast_delivery(today); vend = world.vendors(); pos = {p["po_id"]: p for p in world.pos()}
    subs = {s["id"]: s for s in world.submittals()}
    acts = []
    for r in fc.get("ranked", []):
        if r["status"] == "OK": continue
        s = subs.get(r["submittal_id"], {}); po = pos.get(r["po_id"], {}); v = vend.get(s.get("vendor_id"), {}); late = world.days_late(s, today) if s else 0
        if late > 0: what = f"Chase {v.get('name', 'the vendor')} for submittal {s['id']}: {late} days past its due date."
        elif s.get("status") in ("Submitted", "Under review"): what = f"Ask the reviewer for a decision on submittal {s['id']} (under review since {s.get('submitted_date')})."
        else: what = f"Get a resubmittal date from {v.get('name', 'the vendor')} for {s['id']}."
        acts.append({"rank_key": r["float_days"]["likely"], "submittal_id": r["submittal_id"], "package": r["package"], "who": "project manager",
                     "action": what, "why": f"likely float {r['float_days']['likely']} days (range {r['float_days']['worst']} to {r['float_days']['best']}), status {r['status']}, PO {r['po_id']} USD {int(float(po.get('amount_usd_synthetic', 0))):,}",
                     "tool_to_run": "explain_forecast / what_if_slip", "sources": r["sources"]})
    acts.sort(key=lambda a: a["rank_key"])
    for i, a in enumerate(acts, 1): a["rank"] = i; a.pop("rank_key")
    return {"as_of": str(today), "count": len(acts), "actions": acts[:limit], "sources": sorted({x for a in acts[:limit] for x in a["sources"]}) or ["submittals.csv"],
            "confidence": 0.6, "needs_human": bool(acts), "note": "Ranked by likely float, worst first. A suggestion list: nothing was sent or changed, and the forecast spread is assumed."}

def vendor_scorecard(today=None):
    today = today or store.today()
    fc = {r["submittal_id"]: r for r in forecast.forecast_delivery(today).get("ranked", [])}
    out = {}
    for s in world.submittals():
        v = out.setdefault(s["vendor_id"], {"vendor_id": s["vendor_id"], "vendor": world.vendors().get(s["vendor_id"], {}).get("name", s["vendor_id"]), "open_submittals": 0, "days_late_total": 0, "worst_days_late": 0, "at_risk": 0, "po_committed_usd": 0, "sources": set()})
        if s["status"] not in ("Approved", "Approved as noted"):
            v["open_submittals"] += 1; d = world.days_late(s, today); v["days_late_total"] += d; v["worst_days_late"] = max(v["worst_days_late"], d)
            if fc.get(s["id"], {}).get("status") in ("AT RISK", "LATE"): v["at_risk"] += 1
        v["sources"].add(f"submittals.csv#{s['id']}")
    for p in world.pos():
        if p["vendor_id"] in out: out[p["vendor_id"]]["po_committed_usd"] += int(float(p["amount_usd_synthetic"])); out[p["vendor_id"]]["sources"].add(f"purchase_orders.csv#{p['po_id']}")
    rows = sorted(out.values(), key=lambda v: (-v["at_risk"], -v["days_late_total"]))
    for v in rows: v["sources"] = sorted(v["sources"])
    return {"as_of": str(today), "vendors": rows, "sources": sorted({x for v in rows for x in v["sources"]}) or ["submittals.csv"], "confidence": 0.8, "needs_human": False,
            "note": "Counts from the submittal log and PO register as of the date. This is a record summary, not a judgment of the vendor: late submittals can have causes the data does not show."}
