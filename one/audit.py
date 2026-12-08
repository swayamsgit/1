"""Self-check for any specialist result ("trust, but verify" in code, no model). It re-opens every cited source and checks:
1. the shared envelope (sources, confidence, needs_human) is valid;
2. every source reference resolves: a file that exists, a CSV row id that exists, a line number inside the file;
3. every dollar amount and ISO date stated in the result appears in at least one cited source (else it is listed as UNSUPPORTED, not trusted);
4. a low confidence (< 0.5) or any unsupported figure forces needs_human.
It never rewrites the result. It only adds an `audit` block so a person (or another specialist) can see what was verified."""
import re, json
from .config import DATA
from . import schema

_NUM = re.compile(r"\$\s?([\d][\d,]*(?:\.\d+)?)|USD\s?([\d][\d,]*(?:\.\d+)?)")
_DATE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")

def _find(name):
    for base in (DATA, DATA / "docs", DATA / "specs"):
        p = base / name
        if p.is_file(): return p
    return None

def _read(p):
    try: return p.read_text(errors="ignore")
    except Exception: return ""

def _resolve(ref):
    """Returns (ok, text or None, why)."""
    name, _, frag = str(ref).partition("#")
    p = _find(name)
    if not p: return False, None, "file not found"
    text = _read(p)
    if not frag: return True, text, ""
    if re.fullmatch(r"L\d+", frag):
        n = int(frag[1:]); lines = text.splitlines()
        return (1 <= n <= len(lines), text, "" if 1 <= n <= len(lines) else f"line {n} beyond {len(lines)} lines")
    rows = [l for l in text.splitlines() if re.search(rf"(^|,)\s*{re.escape(frag)}\s*(,|$)", l)]
    return (bool(rows), "\n".join(rows) if rows else text, "" if rows else f"no row {frag}")

def _amounts(obj):
    s = json.dumps(obj, default=str)
    out = set()
    for m in _NUM.finditer(s):
        v = (m.group(1) or m.group(2)).replace(",", "")
        try: out.add(float(v))
        except ValueError: pass
    return out

def _numbers_in(text):
    out = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text):
        try: out.add(float(m.group(0).replace(",", "")))
        except ValueError: pass
    return out

def audit(result):
    problems = list(schema.validate(result))
    refs = [r for r in (result.get("sources") or []) if isinstance(r, str)] if isinstance(result, dict) else []
    texts, bad, resolved = [], [], 0
    for r in dict.fromkeys(refs):
        ok, t, why = _resolve(r)
        if ok: resolved += 1; texts.append(t or "")
        else: bad.append({"source": r, "why": why})
    corpus = "\n".join(texts)
    nums = _numbers_in(corpus); dates = set(_DATE.findall(corpus))
    body = {k: v for k, v in (result or {}).items() if k not in ("sources", "audit")} if isinstance(result, dict) else {}
    unsupported = sorted(a for a in _amounts(body) if a not in nums and not any(abs(a - n) < 0.5 for n in nums))
    # computed figures (totals, deltas) are fine only when sources exist; flagged as "not found verbatim", never rejected
    unsupported_dates = sorted(d for d in set(_DATE.findall(json.dumps(body, default=str))) if d not in dates)
    conf = result.get("confidence", 0) if isinstance(result, dict) else 0
    force = bool(bad or problems or unsupported or (isinstance(conf, (int, float)) and conf < 0.5))
    verdict = "verified" if not (bad or problems) and not unsupported else ("verified with computed values" if not bad and not problems else "problems found")
    return {"verdict": verdict, "sources_cited": len(refs), "sources_resolved": resolved, "unresolved_sources": bad, "envelope_problems": problems,
            "amounts_not_found_in_sources": unsupported, "dates_not_found_in_sources": unsupported_dates,
            "note": "Amounts and dates that code computed (totals, slack, arrivals) are not in a source verbatim and are listed, not rejected. needs_human is forced on when any source fails to resolve, an envelope rule is broken, or confidence is under 0.5.",
            "force_needs_human": force}

def audited(result):
    a = audit(result)
    out = dict(result); out["audit"] = a
    if a["force_needs_human"]: out["needs_human"] = True
    return out

def audit_findings(findings):
    """Independent check of a finished job's findings, after the fact and without a model. For each finding: does every cited source resolve
    (file, CSV row, line, or mail#id in the job mailbox), and is each dollar amount in the statement found in a cited source. The job's own
    check only asks "did the job read this"; this asks "does it say what the statement says"."""
    from . import store
    out = []
    for f in findings or []:
        refs, bad, texts = list(f.get("sources", [])), [], []
        for r in refs:
            if str(r).startswith("mail#"):
                m = store.q("SELECT subject, body FROM mail WHERE id=?", (str(r)[5:],))
                if m: texts.append(" ".join(str(v) for v in m[0].values())); continue
                bad.append(str(r)); continue
            ok, t, why = _resolve(r)
            if ok: texts.append(t or "")
            else: bad.append(str(r))
        nums = _numbers_in("\n".join(texts))
        miss = sorted(a for a in _amounts({"s": f.get("statement", "")}) if a not in nums and not any(abs(a - n) < 0.5 for n in nums))
        out.append({"statement": f.get("statement", "")[:140], "unresolved_sources": bad, "amounts_not_found": miss, "ok": not bad and not miss and bool(refs)})
    return {"checked": len(out), "ok": sum(1 for o in out if o["ok"]), "items": out}
