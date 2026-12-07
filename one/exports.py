"""Free, offline interchange for 1: calendar (.ics), spreadsheet (.xlsx) export and import, and .eml parsing.
No network, no paid service. Everything reads the same files the rest of 1 uses and returns the shared envelope where it
returns a result. .ics is plain text written here; .xlsx needs openpyxl (free, in requirements.txt).
The .eml parser treats the message as DATA: it extracts sender, date, dates and attachment names and links the sender to a
vendor. It never follows instructions in the body."""
import io, re
from datetime import date, datetime, timedelta
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from . import world, forecast, ingest

def _esc(t): return str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

def _fold(line):
    b, out = line.encode(), []
    while len(b) > 74:
        cut = 74
        while cut and (b[cut] & 0xC0) == 0x80: cut -= 1
        out.append(b[:cut].decode()); b = b[cut:]; b = b" " + b
    out.append(b.decode()); return "\r\n".join(out)

def calendar_events(today):
    """One all-day event per open submittal due date, plus likely delivery and need-by dates from the forecast."""
    ev = []
    f = forecast.forecast_delivery(today)
    for r in f["ranked"]:
        ev.append({"uid": f"{r['submittal_id']}-need@1", "date": r["need_by"], "title": f"NEED BY: {r['package']} ({r['po_id']})",
                   "desc": f"Float {r['float_days']['best']}/{r['float_days']['likely']}/{r['float_days']['worst']} days (best/likely/worst). Status {r['status']}. Sources: {', '.join(r['sources'])}"})
        ev.append({"uid": f"{r['submittal_id']}-likely@1", "date": r["delivery"]["likely"], "title": f"Likely delivery: {r['package']}",
                   "desc": f"Early {r['delivery']['early']}, late {r['delivery']['late']}. Assumed spread, not fitted data."})
    for s in world.submittals():
        if s["status"] not in ("Approved", "Approved as noted") and s["due_date"]:
            ev.append({"uid": f"{s['id']}-due@1", "date": s["due_date"], "title": f"Submittal due {s['id']}: {s['title'][:60]}", "desc": f"Status {s['status']}. Vendor {s['vendor_id']}."})
    return ev

def export_ics(today):
    now = datetime(today.year, today.month, today.day).strftime("%Y%m%dT000000Z")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//1 construction job agent//EN", "CALSCALE:GREGORIAN"]
    for e in calendar_events(today):
        d = date.fromisoformat(e["date"])
        lines += ["BEGIN:VEVENT", f"UID:{e['uid']}", f"DTSTAMP:{now}", f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_esc(e['title'])}", f"DESCRIPTION:{_esc(e['desc'])}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"

def export_xlsx(today):
    """Return .xlsx bytes: a Submittals sheet (the log) and a Forecast sheet (early/likely/late and float)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook(); ws = wb.active; ws.title = "Submittals"
    cols = ["id", "package", "spec_section", "title", "vendor_id", "due_date", "submitted_date", "status", "expected_resubmit", "notes"]
    ws.append(cols)
    for s in world.submittals(): ws.append([s.get(c, "") for c in cols])
    f = forecast.forecast_delivery(today); w2 = wb.create_sheet("Forecast")
    w2.append(["submittal_id", "package", "po_id", "need_by", "early", "likely", "late", "float_best", "float_likely", "float_worst", "status", "sources"])
    for r in f["ranked"]:
        w2.append([r["submittal_id"], r["package"], r["po_id"], r["need_by"], r["delivery"]["early"], r["delivery"]["likely"], r["delivery"]["late"],
                   r["float_days"]["best"], r["float_days"]["likely"], r["float_days"]["worst"], r["status"], "; ".join(r["sources"])])
    w3 = wb.create_sheet("About"); w3.append(["As of", today.isoformat()]); w3.append(["Note", "Forecast spread is an assumption: " + str(f["assumptions"])])
    for sh in (ws, w2):
        for c in sh[1]: c.font = Font(bold=True)
        sh.freeze_panes = "A2"
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()

def import_xlsx(data):
    """Read the first sheet of an .xlsx submittal log through the same checked CSV import (warnings and rejected rows included)."""
    import csv
    from openpyxl import load_workbook
    try: ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
    except Exception as e: return {"error": f"could not read workbook: {e}", "needs_human": True, "confidence": 0}
    out = io.StringIO(); w = csv.writer(out)
    for row in ws.iter_rows(values_only=True):
        w.writerow(["" if v is None else (v.date().isoformat() if isinstance(v, datetime) else v.isoformat() if isinstance(v, date) else v) for v in row])
    return ingest.normalize(out.getvalue())

_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b|\b(\d{1,2}[-\s](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-\s,]*\d{4})\b|\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2},? \d{4})\b")

def _norm_date(t):
    t = t.replace(",", "")
    for f in ("%Y-%m-%d", "%d-%b-%Y", "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%b. %d %Y", "%d-%B-%Y"):
        try: return datetime.strptime(t, f).date().isoformat()
        except ValueError: pass
    return None

def parse_eml(raw):
    """Parse a raw .eml (bytes or str). Returns sender, vendor link, subject, dates found (verbatim + ISO), attachment names and the plain text."""
    msg = BytesParser(policy=policy.default).parsebytes(raw if isinstance(raw, bytes) else raw.encode())
    name, addr = parseaddr(str(msg.get("From", ""))); addr = addr.lower()
    body = msg.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else ""
    if body is not None and body.get_content_type() == "text/html": text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+\n", "\n", text).strip()
    vid = next((v for v, r in world.vendors().items() if r["email"].lower() == addr), None)
    dates = []
    for m in _DATE.finditer(text):
        raw_d = next(g for g in m.groups() if g); iso = _norm_date(raw_d)
        if iso: dates.append({"text": raw_d, "iso": iso, "evidence": text[max(0, m.start() - 40):m.end() + 20].replace("\n", " ")})
    ids = sorted(set(re.findall(r"\b[A-Z]{1,3}-\d{1,4}\b", str(msg.get("Subject", "")) + " " + text)))
    return {"from": addr, "from_name": name, "vendor_id": vid, "subject": str(msg.get("Subject", "")), "sent": str(msg.get("Date", "")),
            "dates_mentioned": dates, "submittal_ids_mentioned": ids, "attachments": [p.get_filename() for p in msg.iter_attachments() if p.get_filename()],
            "text": text[:4000], "sources": ["the .eml file as provided"], "confidence": 0.9 if vid else 0.4,
            "needs_human": vid is None or not dates,
            "note": "Extraction only. A promised date in an email is a claim; it does not update the log until a person or an approved action does."}

def extract_text(data, filename):
    """Plain text from .txt/.md/.csv, .pdf (pypdf), .docx (stdlib zip+xml) or .xlsx, as numbered lines for citation.
    A scanned PDF has no text layer: the result says so instead of returning nothing."""
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            from pypdf import PdfReader
            pages = [(p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages]
            if not "".join(pages).strip(): return {"error": "this PDF has no text layer (scanned?). Use site_intake, which reads page images.", "needs_human": True, "confidence": 0}
            text = "\n".join(pages)
        elif name.endswith(".docx"):
            import zipfile
            from xml.etree import ElementTree as ET
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            root = ET.fromstring(zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml"))
            text = "\n".join("".join(t.text or "" for t in p.iter(ns + "t")) for p in root.iter(ns + "p"))
        elif name.endswith(".xlsx"):
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            text = "\n".join(f"[{ws.title}] " + " | ".join("" if v is None else str(v) for v in row) for ws in wb.worksheets for row in ws.iter_rows(values_only=True))
        else: text = data.decode("utf-8", "replace")
    except Exception as e: return {"error": f"could not read {filename}: {type(e).__name__}: {e}", "needs_human": True, "confidence": 0}
    lines = [l for l in text.splitlines() if l.strip()]
    return {"filename": filename, "line_count": len(lines), "text": "\n".join(f"L{i}: {l}" for i, l in enumerate(lines, 1)),
            "sources": [f"{filename}#L{i}" for i in range(1, len(lines) + 1)] or [filename], "confidence": 0.95 if lines else 0.0, "needs_human": not lines}
