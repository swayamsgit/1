"""PO exposure (challenge 1.2/1.3): how much committed money sits on packages that the forecast says miss their need-by date, and, only if the
user gives a daily delay cost, what the slip would cost. Code only, no model. Amounts come straight from purchase_orders.csv. No delay cost is
assumed: without `delay_cost_per_day` the result shows days late and the committed amount and says it did not price the delay."""
from . import world, forecast, store

def po_exposure(today=None, delay_cost_per_day=None):
    today = today or store.today()
    fc = forecast.forecast_delivery(today)
    pos = {p["po_id"]: p for p in world.pos()}
    rows = []
    for i in fc.get("ranked", []):
        fl = i.get("float_days", {})
        if i.get("status") != "AT RISK": continue
        po = next((p for p in pos.values() if p["package"] == i["package"]), None)
        if not po: continue
        late = lambda f: max(0, -f)
        r = {"po_id": po["po_id"], "package": i["package"], "vendor": world.vendors().get(po["vendor_id"], {}).get("name", po["vendor_id"]),
             "committed_usd": int(float(po["amount_usd_synthetic"])), "need_by": po["need_by"], "days_late_likely": late(fl["likely"]), "days_late_worst": late(fl["worst"]),
             "sources": sorted(set(i.get("sources", []) + [f"purchase_orders.csv#{po['po_id']}"]))}
        if delay_cost_per_day is not None:
            r["delay_cost_likely_usd"] = round(r["days_late_likely"] * delay_cost_per_day); r["delay_cost_worst_usd"] = round(r["days_late_worst"] * delay_cost_per_day)
        rows.append(r)
    seen, uniq = set(), []
    for r in sorted(rows, key=lambda x: -x["days_late_likely"]):
        if r["po_id"] in seen: continue
        seen.add(r["po_id"]); uniq.append(r)
    total = sum(r["committed_usd"] for r in uniq)
    out = {"as_of": str(today), "at_risk_pos": uniq, "committed_on_at_risk_usd": total, "po_count": len(uniq),
           "delay_priced": delay_cost_per_day is not None, "sources": sorted({s for r in uniq for s in r["sources"]}) or ["purchase_orders.csv"],
           "confidence": 0.75, "needs_human": bool(uniq),
           "note": "Committed amount is the PO value, not a loss. " + ("Delay cost uses the daily rate you gave." if delay_cost_per_day is not None else "No delay cost was priced: give delay_cost_per_day to see one. None is assumed.") + " Days late come from the forecast ranges and rest on its stated assumptions."}
    if delay_cost_per_day is not None:
        out["delay_cost_likely_usd"] = sum(r["delay_cost_likely_usd"] for r in uniq); out["delay_cost_worst_usd"] = sum(r["delay_cost_worst_usd"] for r in uniq)
    return out
