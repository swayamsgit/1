"""Free public holidays from Nager.Date (no key, no account), so a delivery or install date that lands on a holiday is caught.
The project data has no country, so the caller must give one (ISO 3166 code such as US, GB, IN); nothing is assumed.
Public holidays are not site shutdown days: local rules, unions and the contract decide those. The result says so."""
import re, datetime as dt, requests

def public_holidays(country, year=None, start=None, end=None):
    c = (country or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", c): return {"error": "give a two-letter country code such as US, GB or IN", "needs_human": True, "confidence": 0}
    try:
        y = int(year or dt.date.today().year)
        r = requests.get(f"https://date.nager.at/api/v3/PublicHolidays/{y}/{c}", timeout=15)
        if r.status_code == 404: return {"error": f"no holiday data for country '{c}'", "needs_human": True, "confidence": 0}
        r.raise_for_status(); rows = r.json()
    except Exception as e:
        return {"error": f"holiday service unreachable or refused: {type(e).__name__}", "needs_human": True, "confidence": 0}
    hol = [{"date": h["date"], "name": h["name"], "nationwide": bool(h.get("global"))} for h in rows if (not start or h["date"] >= start) and (not end or h["date"] <= end)]
    return {"country": c, "year": y, "holidays": hol, "count": len(hol), "sources": [f"date.nager.at PublicHolidays {y} {c}"], "confidence": 0.8, "needs_human": False,
            "note": "Public holidays only. Whether the site works that day is set by local rules and the contract; confirm before moving a date."}
