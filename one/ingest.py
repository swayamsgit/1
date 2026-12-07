"""Read a submittal log exported from another system (Procore-style exports, spreadsheets) into 1's format.
Handles: BOM, comma / semicolon / tab delimiters, header names that differ in case or wording, dates written as
2027-01-18, 01/18/2027, 18-Jan-2027 or 18 January 2027, and vendor names instead of vendor ids.
It never guesses silently: every assumption and every row it could not read is returned in `warnings` / `rejected`."""
import csv, io, re
from datetime import date, datetime
from . import world, linking

ALIASES = {
    "id": ["id", "submittal id", "submittal #", "submittal no", "submittal number", "number", "no", "item", "ref"],
    "package": ["package", "spec package", "bid package", "trade", "division", "equipment"],
    "spec_section": ["spec section", "spec", "specification section", "csi", "section"],
    "title": ["title", "description", "submittal title", "name", "subject"],
    "vendor_id": ["vendor id", "vendor", "supplier", "responsible contractor", "subcontractor", "manufacturer", "company"],
    "due_date": ["due date", "due", "required date", "required on site", "submit by", "date due"],
    "submitted_date": ["submitted date", "submitted", "date submitted", "received date", "received"],
    "status": ["status", "state", "review status", "stage"],
    "expected_resubmit": ["expected resubmit", "resubmit date", "promised date"],
    "notes": ["notes", "comments", "remarks"],
}
REQUIRED = ["id", "package", "title", "vendor_id", "due_date", "status"]
STATUS = {"open": "Not submitted", "not submitted": "Not submitted", "pending": "Not submitted", "draft": "Not submitted",
          "submitted": "Submitted", "in review": "Under review", "under review": "Under review", "reviewing": "Under review",
          "approved": "Approved", "closed": "Approved", "approved as noted": "Approved as noted", "aan": "Approved as noted",
          "revise and resubmit": "Revise and resubmit", "rejected": "Revise and resubmit", "r&r": "Revise and resubmit"}
MONTHS = "%d-%b-%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%b-%y"

def _key(s): return re.sub(r"[^a-z0-9#]+", " ", (s or "").lower().replace("_", " ")).strip()

def _parse_dates(values):
    """Return (parser, note). Numeric a/b/yyyy is read day-first only if some value proves it (a > 12); otherwise month-first, and that is reported."""
    nums = [re.match(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})$", v.strip()) for v in values if v and v.strip()]
    nums = [m for m in nums if m]
    dayfirst = any(int(m.group(1)) > 12 for m in nums)
    monthfirst_proof = any(int(m.group(2)) > 12 for m in nums)
    note = None
    if nums and not dayfirst and not monthfirst_proof and any(int(m.group(1)) != int(m.group(2)) for m in nums):
        ex = next(m.group(0) for m in nums if int(m.group(1)) != int(m.group(2)))
        note = f"dates like {ex} are ambiguous; read as month/day/year. Check the day and month order."
    def parse(v):
        v = (v or "").strip()
        if not v: return ""
        try: return date.fromisoformat(v[:10]).isoformat() if re.match(r"^\d{4}-\d{2}-\d{2}", v) else _p(v)
        except ValueError: raise
    def _p(v):
        m = re.match(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})$", v)
        if m:
            a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3)); y += 2000 if y < 100 else 0
            d, mo = (a, b) if dayfirst else (b, a)
            return date(y, mo, d).isoformat()
        for f in MONTHS:
            try: return datetime.strptime(v, f).date().isoformat()
            except ValueError: pass
        raise ValueError(f"unreadable date '{v}'")
    return parse, note

def normalize(text):
    text = text.lstrip("\ufeff")
    try: dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t")
    except csv.Error: dialect = csv.excel
    rd = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not rd.fieldnames: return {"error": "empty file"}
    colmap, used = {}, set()
    for field, names in ALIASES.items():
        for h in rd.fieldnames:
            if _key(h) in names and h not in used: colmap[field] = h; used.add(h); break
    miss = [f for f in REQUIRED if f not in colmap]
    if miss: return {"error": "could not find columns for: " + ", ".join(miss) + ". Accepted names include: " + "; ".join(f"{f}: {', '.join(ALIASES[f][:4])}" for f in miss)}
    raw = list(rd)
    warnings = [f"column '{colmap[f]}' read as {f}" for f in colmap if _key(colmap[f]) != f.replace("_", " ")]
    parse, note = _parse_dates([r.get(colmap["due_date"], "") for r in raw] + [r.get(colmap.get("submitted_date", ""), "") for r in raw])
    if note: warnings.append(note)
    vendors = world.vendors(); by_name = {v["name"].lower(): vid for vid, v in vendors.items()}
    rows, rejected, seen = [], [], set()
    for n, r in enumerate(raw, 2):
        try:
            row = {f: (r.get(colmap[f], "") or "").strip() for f in colmap}
            if not row["id"]: raise ValueError("no id")
            if row["id"] in seen: raise ValueError(f"duplicate id {row['id']}")
            seen.add(row["id"])
            for f in ("due_date", "submitted_date", "expected_resubmit"):
                if f in row:
                    try: row[f] = parse(row[f])
                    except ValueError as e: raise ValueError(f"{f.replace('_', ' ')} '{row[f]}' is not a valid date ({e})")
            if not row["due_date"]: raise ValueError("no due date")
            st = STATUS.get(_key(row["status"]))
            if st is None: warnings.append(f"row {n}: status '{row['status']}' is not a known status; kept as written"); st = row["status"]
            row["status"] = st
            v = row["vendor_id"]
            if v not in vendors:
                hit = by_name.get(v.lower()) or next((vid for vid, vv in vendors.items() if linking._score(linking.tokens(v), linking.tokens(vv["name"])) >= 0.8), None)
                if hit: warnings.append(f"row {n}: vendor '{v}' matched to {hit}"); row["vendor_id"] = hit
                else: warnings.append(f"row {n}: vendor '{v}' is not in vendors.csv; emails cannot be sent to it until it is added")
            rows.append(row)
        except ValueError as e:
            rejected.append({"row": n, "reason": str(e)})
    if not raw: warnings.append("the file has a header but no data rows")
    return {"rows": rows, "rejected": rejected, "warnings": list(dict.fromkeys(warnings))}
