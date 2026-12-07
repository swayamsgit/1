"""RFI / resubmittal-comment drafter. Turns the VERIFIED deviations from check_compliance into a draft letter to the supplier. Every point quotes the
spec text and the supplier text verbatim (they were already checked against the files) and names the spec section. It is a draft only: it does
not send, it never invents a requirement, a date or a price, and it leaves the response date for a person to set. Wording is a fixed template
(no model), so the same findings always give the same letter."""
from . import world, specialists

def draft_rfi(submittal_id, compliance=None, respond_by=None):
    s = world.submittal(submittal_id)
    if not s: return {"error": f"unknown submittal {submittal_id}", "needs_human": True, "confidence": 0}
    c = compliance if compliance is not None else specialists.check_compliance(submittal_id)
    if "error" in c: return {"submittal_id": submittal_id, "error": c["error"], "needs_human": True, "confidence": 0, "sources": c.get("sources", [f"submittals.csv#{submittal_id}"])}
    pts = [i for i in c.get("items", []) if i.get("status") in ("deviates", "missing")]
    vendor = world.vendors().get(s["vendor_id"], {}).get("name", s["vendor_id"])
    if not pts:
        return {"submittal_id": submittal_id, "draft": None, "points": 0, "sources": c.get("sources", []), "confidence": c.get("confidence", 0.8), "needs_human": bool(c.get("warning") or c.get("unverified_items") or c.get("uncovered_spec_lines")),
                "note": "No verified deviation or missing item, so no RFI is drafted." + (" Some requirements could not be verified: a person must review." if c.get("warning") else "")}
    lines = [f"Subject: {s['id']} {s['package']}: clarification needed (spec section {s['spec_section']})", "", f"To: {vendor}", "",
             f"We reviewed submittal {s['id']} ({s['title']}) against specification section {s['spec_section']}. Please clarify or resubmit on the following points:", ""]
    for n, i in enumerate(pts, 1):
        lines.append(f"{n}. {i['requirement']} ({'not addressed in your document' if i['status'] == 'missing' else 'differs from the spec'})")
        lines.append(f"   Spec says: \"{i.get('spec_quote', '')}\"")
        if i.get("supplier_quote"): lines.append(f"   Your document says: \"{i['supplier_quote']}\"")
        lines.append("")
    lines.append("Response date: " + (respond_by if respond_by else "[to be set by the reviewer]"))
    lines.append("Please confirm whether the item complies as supplied or send a corrected submittal.")
    confs = [float(i.get("confidence", 0.5)) for i in pts]
    return {"submittal_id": submittal_id, "to_vendor": vendor, "spec_section": s["spec_section"], "points": len(pts), "draft": "\n".join(lines),
            "sources": sorted(set(c.get("sources", [])) | {f"submittals.csv#{submittal_id}"}), "confidence": round(min(confs), 2), "needs_human": True, "sent": False,
            "note": "Draft only. Nothing was sent. Quotes are verbatim from the spec and the supplier document. A person sets the response date and approves sending."}
