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
    print(f"\nrequirement-level accuracy: {ok}/{tot}; real problems wrongly called compliant: {unsafe}")

if __name__ == "__main__": main()
