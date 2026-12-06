"""Link the same thing across systems that were never designed to talk to each other.
Matches each procurement package (submittal log / PO register) to the schedule activity it feeds, and each
vendor name to the sender of an email. Deterministic text similarity, no model, no built-in package map:
it works on whatever CSVs are in the data folder. Every link carries its score, the runner-up, and sources;
weak or ambiguous matches are handed to a human instead of guessed."""
import re
from . import world

STOP = {"install", "installation", "pull", "and", "the", "of", "for", "a", "an", "to", "unit", "units", "system", "systems",
        "package", "synthetic", "co", "inc", "ltd", "llc", "company", "supply", "lineup", "static"}

# Common construction abbreviations, expanded on BOTH sides before matching. A general glossary, not project data:
# extend it for your trade. Every token a match relied on is a plain word from the project's own files.
ABBR = {"mv": "medium voltage", "lv": "low voltage", "hv": "high voltage", "ahu": "air handling unit", "rtu": "rooftop unit",
        "ats": "automatic transfer switch", "vfd": "variable frequency drive", "mcc": "motor control center",
        "pdu": "power distribution unit", "gen": "generator", "xfmr": "transformer", "sw": "switch", "swgr": "switchgear",
        "fp": "fire pump", "elev": "elevator", "hvac": "heating ventilation air conditioning", "fcu": "fan coil unit"}

def _stem(w):
    if w.endswith("ing") and len(w) > 5: w = w[:-3]
    for suf in ("ies", "es", "s"):
        if w.endswith(suf) and len(w) > len(suf) + 2: return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w

def tokens(text):
    out = set()
    words = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        words += ABBR.get(w, w).split()
    for w in words:
        if w in STOP or len(w) < 2: continue
        out.add(_stem(w))
        m = re.match(r"(\d+)([a-z]+)$", w)          # 480v -> 480 and v
        if m: out.add(m.group(1))
    return out

def _score(a, b):
    if not a or not b: return 0.0
    inter = len(a & b)
    return inter / min(len(a), len(b)) * 0.7 + inter / len(a | b) * 0.3

def link_packages(threshold=0.6):
    """For every package in the submittal log: the PO and the schedule activity it feeds."""
    pos, acts = world.pos(), world.schedule()
    packages = sorted({s["package"] for s in world.submittals()})
    links = []
    for pkg in packages:
        pt = tokens(pkg)
        po_cands = sorted(((_score(pt, tokens(p["package"] + " " + p["description"])) if p["package"] != pkg else 1.0, p) for p in pos), key=lambda x: -x[0])
        po = po_cands[0][1] if po_cands and po_cands[0][0] >= threshold else None
        pt2 = pt | (tokens(po["description"]) if po else set())
        ac = sorted(((max(_score(pt, tokens(a["name"])), _score(pt2, tokens(a["name"]))), a) for a in acts), key=lambda x: -x[0])   # package name alone, or with the PO description; a long description must not dilute a clear match
        best, second = ac[0], (ac[1] if len(ac) > 1 else (0, None))
        conf = round(min(best[0], 1.0) * (1.0 if best[0] - second[0] >= 0.15 else 0.7), 2)
        ok = po is not None and conf >= threshold
        links.append({"package": pkg,
                      "po_id": po["po_id"] if po else None,
                      "activity_id": best[1]["activity_id"] if ok else None,
                      "activity_name": best[1]["name"] if ok else None,
                      "runner_up": second[1]["activity_id"] if second[1] and second[0] > 0 else None,
                      "score": round(best[0], 2), "confidence": conf if ok else min(conf, 0.5), "needs_human": not ok,
                      "sources": [f"submittals.csv#package={pkg}"] + ([f"purchase_orders.csv#{po['po_id']}"] if po else []) +
                                 ([f"schedule.csv#{best[1]['activity_id']}"] if ok else [])})
    confs = [l["confidence"] for l in links]
    return {"links": links, "unlinked": [l["package"] for l in links if l["needs_human"]],
            "sources": ["submittals.csv", "purchase_orders.csv", "schedule.csv"],
            "confidence": min(confs) if confs else 0.0, "needs_human": any(l["needs_human"] for l in links)}

def link_vendors(threshold=0.6):
    """Match each vendor in vendors.csv to the sender addresses seen in the inbox (domain vs company name)."""
    from . import store
    vendors = world.vendors()
    senders = sorted({m["sender"] for m in store.q("SELECT DISTINCT sender FROM mail WHERE box='inbox'") if m.get("sender")}) if _has_mail() else []
    links = []
    for vid, v in vendors.items():
        vt = tokens(v["name"])
        cands = sorted(((_score(vt, tokens(s.split("@")[-1].split(".")[0].replace("-", " ") + " " + s.split("@")[0])), s) for s in senders), key=lambda x: -x[0])
        if v.get("email") in senders: sc, s = 1.0, v["email"]
        elif cands: sc, s = cands[0]
        else: sc, s = 0.0, None
        ok = sc >= threshold
        links.append({"vendor_id": vid, "vendor": v["name"], "sender": s if ok else None, "confidence": round(sc, 2) if ok else min(round(sc, 2), 0.5),
                      "needs_human": not ok, "sources": [f"vendors.csv#{vid}"] + ([f"inbox#{s}"] if ok else [])})
    return {"links": links, "sources": ["vendors.csv", "inbox"], "confidence": min([l["confidence"] for l in links] or [0.0]),
            "needs_human": any(l["needs_human"] for l in links)}

def _has_mail():
    from . import store
    try: store.q("SELECT sender FROM mail LIMIT 1"); return True
    except Exception: return False
