"""What changed since the job last looked (challenge 1.3: dates slip, prices move after a quote, documents arrive, replies come in).
It compares the project's key facts with a saved snapshot, in code with no model, and reports each difference with its source and which
specialist to re-run. The first call for a label only saves a baseline and says so. Differences are facts about the records, not judgments:
a slip or a price move is handed to a person, never acted on. Snapshots live in the same SQLite file as the job state, so they survive a restart."""
import json, time, datetime as dt
from . import world, store
from .config import DATA

_FIELDS = {"submittals": ("status", "due_date", "submitted_date", "expected_resubmit"),
           "purchase_orders": ("promised_delivery", "need_by", "lead_time_weeks", "status", "amount_usd_synthetic")}
_RERUN = {"promised_delivery": "rank_delivery_risk / forecast_delivery", "need_by": "rank_delivery_risk / forecast_delivery", "lead_time_weeks": "forecast_delivery",
          "amount_usd_synthetic": "level_bids / review_package (price moved)", "status": "rank_delivery_risk", "due_date": "list_submittals",
          "submitted_date": "check_compliance", "expected_resubmit": "rank_delivery_risk"}

def _state():
    docs = sorted(p.name for d in ("docs", "specs") for p in (DATA / d).glob("*") if p.is_file()) if DATA.exists() else []
    return {"submittals": {r["id"]: {f: r.get(f, "") for f in _FIELDS["submittals"]} for r in world.submittals()},
            "purchase_orders": {r["po_id"]: {f: r.get(f, "") for f in _FIELDS["purchase_orders"]} for r in world.pos()},
            "documents": docs, "inbox": sorted(m["id"] for m in store.q("SELECT id FROM mail WHERE box='inbox' AND status!='scheduled'"))}

def _table():
    store.x("CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT, ts REAL, as_of TEXT, data TEXT)")

def _days(a, b):
    try: return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days
    except Exception: return None

def what_changed(label="default", today=None, save=True):
    _table(); cur = _state(); today = str(today or store.today())
    prev = store.q("SELECT * FROM snapshots WHERE label=? ORDER BY id DESC LIMIT 1", (label,))
    if save: store.x("INSERT INTO snapshots(label, ts, as_of, data) VALUES (?,?,?,?)", (label, time.time(), today, json.dumps(cur)))
    if not prev:
        return {"label": label, "baseline": True, "as_of": today, "changes": [], "sources": ["submittals.csv", "purchase_orders.csv"], "confidence": 1.0, "needs_human": False,
                "note": "First look for this label: a baseline was saved. Call again later to see what changed." if save else "No earlier snapshot for this label."}
    old = json.loads(prev[0]["data"]); ch = []
    for kind, ref in (("submittals", "submittals.csv#"), ("purchase_orders", "purchase_orders.csv#")):
        for rid, row in cur[kind].items():
            o = old[kind].get(rid)
            if o is None: ch.append({"kind": kind, "id": rid, "change": "new row", "source": ref + rid, "rerun": "list_submittals" if kind == "submittals" else "list_purchase_orders", "severity": "info"}); continue
            for f, v in row.items():
                if o.get(f) == v: continue
                c = {"kind": kind, "id": rid, "field": f, "from": o.get(f), "to": v, "source": ref + rid, "rerun": _RERUN.get(f, "")}
                sev = "info"
                if f in ("promised_delivery", "need_by", "due_date", "expected_resubmit"):
                    d = _days(v, o.get(f) or ""); 
                    if d is not None: c["days"] = d; sev = "slip" if d > 0 else "earlier"
                if f == "amount_usd_synthetic":
                    try: c["percent"] = round(100 * (float(v) - float(o[f])) / float(o[f]), 1); sev = "price change"
                    except (ValueError, ZeroDivisionError, TypeError): pass
                c["severity"] = sev; ch.append(c)
        for rid in old[kind]:
            if rid not in cur[kind]: ch.append({"kind": kind, "id": rid, "change": "row removed", "source": ref + rid, "severity": "warn"})
    for d in sorted(set(cur["documents"]) - set(old["documents"])): ch.append({"kind": "documents", "id": d, "change": "new document", "source": f"docs/{d}", "rerun": "check_compliance / level_bids", "severity": "info"})
    for d in sorted(set(old["documents"]) - set(cur["documents"])): ch.append({"kind": "documents", "id": d, "change": "document removed", "source": f"docs/{d}", "severity": "warn"})
    for m in sorted(set(cur["inbox"]) - set(old["inbox"])): ch.append({"kind": "inbox", "id": m, "change": "new email", "source": f"mail#{m}", "rerun": "read_inbox", "severity": "info"})
    need = any(c["severity"] in ("slip", "price change", "warn") for c in ch)
    return {"label": label, "baseline": False, "as_of": today, "since": prev[0]["as_of"], "count": len(ch), "changes": ch,
            "sources": sorted({c["source"] for c in ch}) or ["submittals.csv", "purchase_orders.csv"], "confidence": 1.0, "needs_human": need,
            "note": "Compared with the snapshot saved on " + prev[0]["as_of"] + ". A slip or price move is handed to a person; nothing was changed or sent."}
