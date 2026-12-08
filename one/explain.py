"""Explain one forecast item step by step, and say what would have to change for it to be on time. Code only, no model. Every number comes from the
forecast row, the submittal, the PO and the stated assumptions; nothing is added. The 'latest start' figures are arithmetic on the same
assumptions, so they are as uncertain as the forecast itself."""
from datetime import date, timedelta
from . import forecast, world, store

def explain_forecast(submittal_id, today=None):
    today = today or store.today()
    f = forecast.forecast_delivery(today)
    row = next((r for r in f["ranked"] if r["submittal_id"] == submittal_id), None)
    if not row:
        h = next((x for x in f["handed_to_human"] if x["submittal_id"] == submittal_id), None)
        if h: return {"submittal_id": submittal_id, "error": h["reason"], "needs_human": True, "confidence": 0, "sources": h["sources"]}
        s = world.submittal(submittal_id)
        return {"submittal_id": submittal_id, "error": "no forecast for this submittal" + (" (already approved, so nothing is open)" if s and s["status"] in ("Approved", "Approved as noted") else " (unknown id)"),
                "needs_human": True, "confidence": 0, "sources": [f"submittals.csv#{submittal_id}"] if s else ["submittals.csv"]}
    s = world.submittal(submittal_id); po = next(p for p in world.pos() if p["po_id"] == row["po_id"])
    rd = f["assumptions"]["review_days_low_likely_high"]; ff = f["assumptions"]["fab_factor_low_likely_high"]
    weeks = float(po["lead_time_weeks"]); need = date.fromisoformat(po["need_by"])
    def appr(i): return (date.fromisoformat(row["delivery"][("early", "likely", "late")[i]]) - timedelta(days=round(weeks * 7 * ff[i]))).isoformat()
    steps = [f"Submittal {s['id']} ({row['package']}) is '{s['status']}'" + (f", submitted {s['submitted_date']}" if s.get("submitted_date") else "") + (f", vendor promised a resubmittal on {s['expected_resubmit']}" if s.get("expected_resubmit") else "") + ".",
             f"Review time is assumed {rd[0]} to {rd[2]} days (likely {rd[1]}), so approval is expected {appr(0)} (early), {appr(1)} (likely), {appr(2)} (late).",
             f"Fabrication and delivery is the PO lead time of {weeks:g} weeks ({po['po_id']}), scaled by {ff[0]} to {ff[2]} (likely {ff[1]}): delivery early {row['delivery']['early']}, likely {row['delivery']['likely']}, late {row['delivery']['late']}.",
             f"Need-by is {row['need_by']} ({row['activity']}). Float is need-by minus delivery: best {row['float_days']['best']}, likely {row['float_days']['likely']}, worst {row['float_days']['worst']} days.",
             f"Status {row['status']}."]
    latest_approval = need - timedelta(days=round(weeks * 7 * ff[1]))
    latest_submit = latest_approval - timedelta(days=rd[1])
    what = {"likely_scenario": f"To land on the need-by date in the likely case, approval must be done by {latest_approval} and the submittal must be in by about {latest_submit}.",
            "each_week_of_delay": "Each further week of vendor delay moves delivery and float by 7 days in the same direction (the lead time does not shrink).",
            "already_passed": latest_submit < today}
    return {"submittal_id": submittal_id, "status": row["status"], "steps": steps, "what_would_change_it": what, "assumptions": f["assumptions"],
            "sources": row["sources"], "confidence": 0.6, "needs_human": row["status"] != "OK",
            "note": "Same assumptions as forecast_delivery: the spread is assumed, not fitted to delivery history."}
