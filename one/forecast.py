"""Delivery forecast with honest ranges, not single dates.
For each open submittal: low / likely / high delivery date and the resulting float range.
HONESTY NOTE: the spread is an explicit ASSUMPTION, not a statistic fitted to data (the demo data has no
delivery history). Defaults: approval review takes 7 / 14 / 28 days, fabrication takes 0.9 / 1.0 / 1.25 x the PO lead time.
Both are parameters and are echoed in every result. A submittal whose float range crosses zero is flagged 'UNCERTAIN',
and anything with no PO or no linked activity is handed to a human."""
from datetime import date, timedelta
from . import world, linking

DEFAULTS = {"review_days": (7, 14, 28), "fab_factor": (0.9, 1.0, 1.25)}

def forecast_delivery(today, review_days=None, fab_factor=None):
    rd = tuple(review_days or DEFAULTS["review_days"]); ff = tuple(fab_factor or DEFAULTS["fab_factor"])
    lk = {l["package"]: l for l in linking.link_packages()["links"]}
    pos = {p["po_id"]: p for p in world.pos()}; acts = {a["activity_id"]: a for a in world.schedule()}
    rows, handoff = [], []
    for s in world.submittals():
        if s["status"] in ("Approved", "Approved as noted"): continue
        l = lk.get(s["package"])
        if not l or l["needs_human"] or l["po_id"] not in pos:
            handoff.append({"submittal_id": s["id"], "reason": "package could not be linked to a PO and schedule activity", "sources": [f"submittals.csv#{s['id']}"]}); continue
        po = pos[l["po_id"]]; act = acts[l["activity_id"]]
        if s["status"] in ("Submitted", "Under review") and s["submitted_date"]: base = date.fromisoformat(s["submitted_date"])
        else: base = max(today, date.fromisoformat(s["expected_resubmit"])) if s.get("expected_resubmit") else today
        need = date.fromisoformat(po["need_by"]); weeks = float(po["lead_time_weeks"])
        dates = [max(base + timedelta(days=rd), today) + timedelta(days=round(weeks * 7 * f)) for rd, f in zip(rd_f(rd), ff)]
        fl = [(need - d).days for d in dates]
        status = "LATE" if fl[1] < 0 and fl[0] < 0 else ("AT RISK" if fl[1] < 0 else ("UNCERTAIN" if fl[2] < 0 else "OK"))
        rows.append({"submittal_id": s["id"], "package": s["package"], "po_id": po["po_id"], "activity": f"{act['activity_id']} {act['name']}",
                     "need_by": po["need_by"], "delivery": {"early": dates[0].isoformat(), "likely": dates[1].isoformat(), "late": dates[2].isoformat()},
                     "float_days": {"best": fl[0], "likely": fl[1], "worst": fl[2]}, "status": status,
                     "link_confidence": l["confidence"],
                     "sources": [f"submittals.csv#{s['id']}", f"purchase_orders.csv#{po['po_id']}", f"schedule.csv#{act['activity_id']}"]})
    rows.sort(key=lambda r: r["float_days"]["likely"])
    return {"as_of": today.isoformat(), "assumptions": {"review_days_low_likely_high": list(rd), "fab_factor_low_likely_high": list(ff),
            "basis": "assumed spread, not fitted to delivery history"}, "ranked": rows, "handed_to_human": handoff,
            "sources": sorted({x for r in rows for x in r["sources"]}) or ["submittals.csv"],
            "confidence": 0.6 if rows else 0.0, "needs_human": bool(handoff) or not rows}

def rd_f(rd): return rd
