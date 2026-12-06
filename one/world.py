"""Read-only access to the project files, plus helpers that compute dates deterministically.
The model never does date arithmetic: schedule risk comes from here."""
import csv, json
from datetime import date, timedelta
from .config import DATA
from . import store

def csv_rows(name):
    return list(csv.DictReader(open(DATA / name)))

def submittals():
    rows = csv_rows("submittals.csv")
    # apply edits made by agents (the edits table is the live overlay on the base CSV)
    for e in store.q("SELECT * FROM edits WHERE table_name='submittals' ORDER BY id"):
        for r in rows:
            if r["id"] == e["row_id"]: r[e["field"]] = e["new"]
    return rows

def submittal(sid):
    return next((r for r in submittals() if r["id"] == sid), None)

def vendors(): return {r["vendor_id"]: r for r in csv_rows("vendors.csv")}
def pos(): return csv_rows("purchase_orders.csv")
def schedule(): return csv_rows("schedule.csv")
def behaviours(): return json.load(open(DATA / "vendor_behaviour.json"))
def templates(): return json.load(open(DATA / "reply_templates.json"))

def days_late(row, today):
    due = date.fromisoformat(row["due_date"])
    if row["status"] in ("Not submitted",) or not row["submitted_date"]:
        return max(0, (today - due).days)
    return 0

PACKAGE_ACTIVITY = {"480V Switchgear":"A210","Medium-Voltage Transformers":"A200","Chillers":"A310","CRAH Units":"A320",
                    "Standby Generators":"A230","UPS Systems":"A240","Fire Pump Package":"A410","Cable and Tray":"A220"}
REVIEW_DAYS = 14

def schedule_risk(sid, today):
    """float = need_by - (approval + fabrication). Positive float = safe, negative = late."""
    s = submittal(sid)
    if not s: return None
    po = next((p for p in pos() if p["package"] == s["package"]), None)
    act_id = PACKAGE_ACTIVITY.get(s["package"])
    if not act_id:   # a package this map does not know: link it from the data instead of guessing
        from . import linking
        lk = next((l for l in linking.link_packages()["links"] if l["package"] == s["package"]), None)
        act_id = lk["activity_id"] if lk and not lk["needs_human"] else None
    act = next((a for a in schedule() if a["activity_id"] == act_id), None)
    if not po or not act: return None
    expected = s.get("expected_resubmit") or ""
    if s["status"] in ("Approved", "Approved as noted"):
        approval = date.fromisoformat(s["submitted_date"] or po["po_date"]); basis = "already approved"
    elif s["status"] in ("Submitted", "Under review"):
        approval = date.fromisoformat(s["submitted_date"]) + timedelta(days=REVIEW_DAYS); basis = "under review, +14 day review"
    else:
        start = date.fromisoformat(expected) if expected else today
        approval = start + timedelta(days=REVIEW_DAYS); basis = ("vendor-promised date " + expected if expected else "no date promised, assumes today") + " + 14 day review"
    weeks = int(po["lead_time_weeks"])
    delivery = max(approval, today) + timedelta(weeks=weeks)
    need = date.fromisoformat(po["need_by"])
    fl = (need - delivery).days
    dependents = [a["activity_id"] + " " + a["name"] for a in schedule() if act_id in (a["predecessors"] or "").split(",")]
    return {"submittal_id": sid, "package": s["package"], "po_id": po["po_id"], "activity": f"{act_id} {act['name']}",
            "need_by": po["need_by"], "assumed_approval": approval.isoformat(), "fab_lead_weeks": weeks,
            "projected_delivery": delivery.isoformat(), "float_days": fl,
            "risk": "AT RISK (late)" if fl < 0 else ("TIGHT (<14 days float)" if fl < 14 else "OK"),
            "basis": basis, "downstream_activities": dependents,
            "sources": [f"submittals.csv#{sid}", f"purchase_orders.csv#{po['po_id']}", f"schedule.csv#{act_id}"]}
