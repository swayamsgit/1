"""Accuracy check for the spec-compliance specialist on documents the code was never tuned on.
Uses tests/eval/project (made-up elevator, joist and rooftop-unit datasheets with known answers in labels.json).
Needs a live model (GEMINI_API_KEY or GROQ_API_KEY); free tiers are fine. Prints per-requirement results and totals.
usage: ONE_PROVIDER=gemini GEMINI_API_KEY_FILE=... python scripts/eval_specialists.py"""
import json, os, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.environ["ONE_DATA"] = str(ROOT / "tests" / "eval" / "project")
d = tempfile.mkdtemp(); os.environ.setdefault("ONE_DB", d + "/e.db"); os.environ.setdefault("ONE_LOG", d + "/e.jsonl")
sys.path.insert(0, str(ROOT))
from one import specialists, store, schema

def main():
    store.reset(True)
    labels = json.load(open(ROOT / "tests" / "eval" / "labels.json"))
    ok = tot = unsafe = 0; rows = []
    for sid, want in labels.items():
        r = specialists.check_compliance(sid)
        if schema.validate(r): print("ENVELOPE PROBLEM", sid, schema.validate(r))
        for key, exp in want.items():
            tot += 1
            item = next((i for i in r.get("items", []) if key.lower() in (i.get("spec_quote", "") or "").lower()), None)
            got = item["status"] if item else "not_reported"
            allowed = exp if isinstance(exp, list) else [exp]
            good = got in allowed; ok += good
            if "complies" not in allowed and got == "complies": unsafe += 1      # a real problem called compliant
            rows.append((sid, key, exp, got, "ok" if good else "WRONG", r.get("needs_human")))
        print(sid, "needs_human:", r.get("needs_human"), "dropped:", r.get("dropped_unverified"), "confidence:", r.get("confidence"))
    for row in rows: print(*row, sep=" | ")
    bl = json.load(open(ROOT / "tests" / "eval" / "bids_labels.json"))
    r = specialists.level_bids(bl["keyword"]); bok = btot = bad_price = 0
    print("\nbid leveling: needs_human:", r.get("needs_human"), "dropped:", r.get("dropped_unverified"))
    for b in r.get("bidders", []):
        key = next((k for k in bl["bidders"] if k in (b.get("name") or "").lower()), None)
        if not key: print("unmatched bidder", b.get("name")); continue
        want = bl["bidders"][key]; checks = {}
        checks["price"] = b.get("base_price_usd") == want["price"] or (b.get("base_price_usd") is None)   # null is safe, a wrong number is not
        if want["price"] is not None and b.get("base_price_usd") is None: checks["price"] = False
        if b.get("base_price_usd") not in (None, want["price"]): bad_price += 1
        checks["weeks"] = b.get("delivery_weeks") == want["weeks"]
        text = " ".join(list(map(str, b.get("exclusions", []))) + list(map(str, b.get("scope", {}).keys())) + [k for k, v in b.get("scope", {}).items() if v == "excluded"]).lower()
        checks["exclusions"] = bool(all(w in text for w in want["exclusions"]) and (want["exclusions"] or not b.get("exclusions")))
        for k, v in checks.items(): btot += 1; bok += bool(v)
        print(key, checks, "price:", b.get("base_price_usd"))
    print(f"bid leveling checks: {bok}/{btot}; wrong prices stated: {bad_price}")
    print(f"\nrequirement-level accuracy: {ok}/{tot}; real problems wrongly called compliant: {unsafe}")

if __name__ == "__main__": main()
