"""Specialist sub-agents Aurum can call (also exposed standalone over MCP).
Each returns structured JSON with sources, a confidence score, and a human handoff flag. LLM output is
verified in code: every quoted piece of evidence must literally appear in the cited document, or it is dropped."""
import re
from pathlib import Path
from . import llm, store
from .config import DATA, CONFIDENCE_THRESHOLD
from . import world

def _numbered(text):
    return "\n".join(f"L{i}: {l}" for i, l in enumerate(text.splitlines(), 1))

def _norm(s):
    s = re.sub(r"\bL\d+:\s*", "", s or "")
    s = s.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", s).strip().lower().rstrip(".")

def _verify_quote(quote, text):
    return bool(quote) and _norm(quote) in _norm(text)

def _finish(result, confidences):
    conf = min(confidences) if confidences else 0.0
    result["confidence"] = round(conf, 2)
    result["needs_human"] = conf < CONFIDENCE_THRESHOLD or result.get("dropped_unverified", 0) > 0
    return result

SPEC_SYS = ("You are a submittal compliance checker for construction. Compare the supplier document to the specification line by line. "
            "Use ONLY the two texts given. Never invent requirements or values. For each spec requirement output a status: "
            "complies, deviates, or missing (the supplier document does not address it). Quote the exact supplier text and spec text you relied on, "
            "copied verbatim. If unsure, lower the confidence. Return JSON: "
            '{"items":[{"requirement":str,"status":"complies|deviates|missing","spec_quote":str,"supplier_quote":str,"explanation":str,"confidence":number}]}')

def check_compliance(submittal_id):
    s = world.submittal(submittal_id)
    if not s: return {"error": f"unknown submittal {submittal_id}"}
    doc = next(iter((DATA / "docs").glob(f"{submittal_id}_*.txt")), None)
    if not doc:
        return {"submittal_id": submittal_id, "error": "no supplier document on file", "needs_human": True, "confidence": 0.0,
                "sources": [f"submittals.csv#{submittal_id}"]}
    spec_file = DATA / "specs" / (s["spec_section"].replace(" ", "_") + ".txt")
    if not spec_file.exists():
        return {"submittal_id": submittal_id, "error": f"no spec text on file for section {s['spec_section']}", "needs_human": True, "confidence": 0.0}
    spec_t, doc_t = spec_file.read_text(), doc.read_text()
    out = llm.json_out(SPEC_SYS, f"SPEC ({spec_file.name}):\n{_numbered(spec_t)}\n\nSUPPLIER DOCUMENT ({doc.name}):\n{_numbered(doc_t)}")
    items, unverified, confs = [], [], []
    for it in out.get("items", []):
        ok_spec = _verify_quote(it.get("spec_quote", ""), spec_t)
        ok_sup = (it.get("status") == "missing" and not it.get("supplier_quote")) or _verify_quote(it.get("supplier_quote", ""), doc_t)
        if not (ok_spec and ok_sup):
            unverified.append(it); continue
        c = float(it.get("confidence", 0.5)); confs.append(c)
        it["sources"] = [f"specs/{spec_file.name}", f"docs/{doc.name}"]
        items.append(it)
    # coverage: every numbered requirement line in the spec must be addressed by some verified item
    req_lines = [l for l in spec_t.splitlines() if re.match(r"\s*\d+\.\d+", l)]
    quotes = [_norm(i.get("spec_quote", "")) for i in items + unverified if i.get("spec_quote")]
    uncovered = [l for l in req_lines if not any(qn and (qn in _norm(l) or _norm(l) in qn) for qn in quotes)]
    res = {"submittal_id": submittal_id, "spec_section": s["spec_section"], "items": items,
           "unverified_items": unverified, "uncovered_spec_lines": uncovered,
           "dropped_unverified": len(unverified) + len(uncovered),
           "summary": {k: sum(1 for i in items if i["status"] == k) for k in ("complies", "deviates", "missing")},
           "sources": [f"submittals.csv#{submittal_id}", f"specs/{spec_file.name}", f"docs/{doc.name}"] + [f"docs/{doc.name}#L{i}" for i in range(1, len(doc_t.splitlines()) + 1)] + [f"specs/{spec_file.name}#L{i}" for i in range(1, len(spec_t.splitlines()) + 1)]}
    if uncovered or unverified:
        res["warning"] = "Some requirements could not be verified against verbatim quotes. Do NOT report this document as fully compliant; hand to a human."
    return _finish(res, confs)

BID_SYS = ("You are a bid-leveling analyst for construction procurement. Extract each bid into a common scope. Use ONLY the bid text. "
           "Never invent prices, scope or terms. Output JSON: "
           '{"bidders":[{"name":str,"base_price_usd":number,"delivery_weeks":number|null,"validity_days":number|null,'
           '"scope":{"<item>":"included|excluded|not_stated"},"exclusions":[str],"conditions":[str],"quotes":[str],"confidence":number}],'
           '"common_scope_items":[str]} '
           "common_scope_items must be the union of scope items across bids (e.g. freight, seismic hardware, start-up, metering, factory testing). "
           "quotes are verbatim snippets from the bid supporting the exclusions and conditions.")

def level_bids(package_keyword="switchgear"):
    files = sorted((DATA / "docs").glob(f"BID_{package_keyword.lower()}_*.txt"))
    if not files: return {"error": f"no bids found for '{package_keyword}'", "needs_human": True, "confidence": 0.0}
    texts = {f.name: f.read_text() for f in files}
    prompt = "\n\n".join(f"=== {n} ===\n{_numbered(t)}" for n, t in texts.items())
    out = llm.json_out(BID_SYS, prompt)
    alltext = " ".join(texts.values()); dropped = 0; confs = []
    bidders = []
    for b in out.get("bidders", []):
        good = [qt for qt in b.get("quotes", []) if _verify_quote(qt, alltext)]
        dropped += len(b.get("quotes", [])) - len(good); b["quotes"] = good
        # price must literally appear in the bid text, otherwise the number is not trusted
        price = b.get("base_price_usd")
        if price is not None and f"{int(price):,}" not in alltext:
            dropped += 1; b["base_price_usd"] = None
        confs.append(float(b.get("confidence", 0.5))); bidders.append(b)
    items = out.get("common_scope_items", [])
    gaps = {i: [b["name"] for b in bidders if b.get("scope", {}).get(i) != "included"] for i in items}
    res = {"package": package_keyword, "bidders": bidders, "scope_gaps": gaps,
           "like_for_like_warning": "Prices are NOT comparable until scope gaps are priced; no adder prices are invented.",
           "dropped_unverified": dropped, "sources": [f"docs/{n}" for n in texts]}
    return _finish(res, confs)

def delivery_risk(today):
    """Rank every open submittal by schedule float (deterministic). Specialist 3: no LLM needed."""
    rows = []
    for s in world.submittals():
        if s["status"] in ("Approved", "Approved as noted"): continue
        r = world.schedule_risk(s["id"], today)
        if r: rows.append({**r, "days_late": world.days_late(s, today), "vendor_id": s["vendor_id"], "status": s["status"]})
    rows.sort(key=lambda r: r["float_days"])
    return {"as_of": today.isoformat(), "ranked": rows[:15], "total_open": len(rows),
            "sources": sorted({src for r in rows[:15] for src in r["sources"]}), "confidence": 0.9, "needs_human": False}
