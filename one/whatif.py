"""What if a vendor slips? Shifts one open submittal's start by N days and reruns the same forecast, then reports the float before and after and
whether the status changes. Code only, no model, nothing is saved or sent. It reuses forecast_delivery, so it carries the same assumed spread."""
from datetime import timedelta, date
from . import forecast, world, store

def what_if_slip(submittal_id, days, today=None):
    today = today or store.today()
    try: days = int(days)
    except (TypeError, ValueError): return {"error": "days must be a whole number", "needs_human": True, "confidence": 0, "sources": ["submittals.csv"]}
    base = forecast.forecast_delivery(today)
    row = next((r for r in base["ranked"] if r["submittal_id"] == submittal_id), None)
    if not row: return {"submittal_id": submittal_id, "error": "no open forecast for this submittal", "needs_human": True, "confidence": 0, "sources": ["submittals.csv"]}
    rd = list(base["assumptions"]["review_days_low_likely_high"])
    shifted = [d + days for d in rd]            # the vendor's slip delays the review start by the same days in every scenario
    alt = forecast.forecast_delivery(today, review_days=shifted)
    new = next(r for r in alt["ranked"] if r["submittal_id"] == submittal_id)
    others = [r["submittal_id"] for r in alt["ranked"] if r["submittal_id"] != submittal_id and r["package"] == row["package"]]
    return {"submittal_id": submittal_id, "package": row["package"], "slip_days": days, "before": {"float_days": row["float_days"], "status": row["status"], "likely_delivery": row["delivery"]["likely"]},
            "after": {"float_days": new["float_days"], "status": new["status"], "likely_delivery": new["delivery"]["likely"]},
            "status_changed": row["status"] != new["status"], "same_package_other_submittals": others,
            "sources": row["sources"], "confidence": 0.6, "needs_human": new["status"] != "OK",
            "note": f"Adds {days} days to the review time in every scenario, then reruns forecast_delivery (assumed spread, not fitted). Nothing was saved or sent."}
