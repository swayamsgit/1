"""Morning brief (challenge 1.3: work that takes days). One code-only call that answers "what do I need to know today?":
what changed since the last brief, which open submittals put a need-by date at risk (ranges, from the forecast), and which are more than a
week late. It uses no model, cites a source for every line, and never sends or changes anything. Each brief saves a snapshot, so the next
one reports only what is new."""
import datetime as dt
from . import world, forecast, changes, store

def morning_brief(today=None, label="morning", save=True):
    today = today or store.today()
    ch = changes.what_changed(label, today, save)
    fc = forecast.forecast_delivery(today)
    at_risk = [i for i in fc.get("ranked", []) if i.get("status") == "AT RISK"]
    late = []
    for s in world.submittals():
        if str(s.get("status", "")).lower().startswith(("approved", "not submitted")): continue
        d = world.days_late(s, today)
        if d and d > 7: late.append({"id": s["id"], "package": s["package"], "days_late": d, "source": f"submittals.csv#{s['id']}"})
    late.sort(key=lambda x: -x["days_late"])
    lines = []
    if ch.get("baseline"): lines.append("First brief: baseline saved. Tomorrow's brief will list what changed." if save else "No earlier brief to compare with, so changes are not listed.")
    else:
        slips = [c for c in ch["changes"] if c["severity"] in ("slip", "price change", "warn")]
        lines.append(f"{len(ch['changes'])} change(s) since {ch['since']}, {len(slips)} need a decision." if ch["changes"] else f"Nothing changed since {ch['since']}.")
        for c in slips[:5]:
            lines.append(f"- {c['id']}: " + (f"{c['field']} {c['from']} to {c['to']}" + (f" ({c['days']:+d} days)" if 'days' in c else f" ({c['percent']:+}%)" if 'percent' in c else "") if 'field' in c else c['change']) + f" [{c['source']}]")
    lines.append(f"{len(at_risk)} open item(s) AT RISK on the likely forecast." if at_risk else "No open item is at risk on the likely forecast.")
    for i in at_risk[:5]:
        lines.append(f"- {i['submittal_id']} {i['package']}: likely float {i['float_days']['likely']} days (range {i['float_days']['worst']} to {i['float_days']['best']}) [{', '.join(i.get('sources', [])[:2])}]")
    lines.append(f"{len(late)} submittal(s) more than a week late." if late else "No submittal is more than a week late.")
    for l in late[:5]: lines.append(f"- {l['id']} {l['package']}: {l['days_late']} days late [{l['source']}]")
    srcs = sorted(set(ch.get("sources", [])) | {s for i in at_risk for s in i.get("sources", [])} | {l["source"] for l in late}) or ["submittals.csv"]
    return {"as_of": str(today), "text": "\n".join(lines), "changes": ch, "at_risk": at_risk, "late": late, "sources": srcs,
            "confidence": round(min(ch.get("confidence", 1), fc.get("confidence", 0.8)), 2), "needs_human": bool(at_risk or late or ch.get("needs_human")),
            "note": "Code only, no model. Forecast ranges rest on stated assumptions. Nothing was sent or changed."}
