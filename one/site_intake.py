"""Multimodal site intake: a photo, a voice note or a short video clip from the job site becomes structured, sourced records.
Uses the Gemini free tier (needs GEMINI_API_KEY). Records are PROPOSALS: nothing is written to the submittal log or sent.
Checks done in code, not by the model:
  - voice notes: the model must return a verbatim transcript, and every record's evidence must literally appear in it;
  - photos and video: every record's evidence must be text the model says is legible in the media (for a PDF: text on its pages) (visible_text), quoted verbatim;
  - package and submittal references must exist in the project data, otherwise the link is dropped and the record goes to a human;
  - a record with no verifiable evidence is dropped and counted; low confidence goes to a human."""
import base64, json, re
from pathlib import Path
from . import llm, world, specialists, config
from .config import CONFIDENCE_THRESHOLD

MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".heic": "image/heic",
        ".wav": "audio/wav", ".mp3": "audio/mp3", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".flac": "audio/flac",
        ".pdf": "application/pdf", ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}
MAX_BYTES = 15 * 1024 * 1024
MODEL = config.MODEL

SYS = ("You turn site media from a construction job into structured records. Use ONLY what is visible or audible in the media. "
       "Never guess a vendor, quantity, model number or date that is not shown or said. If something is unclear, leave it null and lower the confidence. "
       "Return JSON: {\"media_kind\":\"photo|voice|video|document\",\"transcript\":str|null,\"visible_text\":[str],"
       "\"records\":[{\"type\":\"delivery|defect|progress|safety|rfi|other\",\"summary\":str,\"package\":str|null,\"submittal_id\":str|null,"
       "\"quantity\":str|null,\"date\":str|null,\"evidence\":str,\"confidence\":number}]}. "
       "transcript: verbatim words for audio or speech in video, else null. visible_text: each legible piece of text you can read in an image or video frame, copied exactly. "
       "evidence: a short verbatim quote from the transcript or from visible_text that supports the record. If a record has nothing to quote, do not output it. "
       "package must be one of the known packages given, submittal_id one of the known ids given, else null.")

def _norm(s): return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

def site_intake(path, note=""):
    p = Path(path)
    if not p.exists(): return _err(f"file not found: {path}")
    mime = MIME.get(p.suffix.lower())
    if not mime: return _err(f"unsupported media type {p.suffix}; use a photo, audio, short video or PDF")
    data = p.read_bytes()
    if len(data) > MAX_BYTES: return _err("file over 15 MB; send a shorter clip or a smaller photo")
    if not config.API_KEY: return _err("site intake needs GEMINI_API_KEY (free key: https://aistudio.google.com/apikey)")
    pk = sorted({s["package"] for s in world.submittals()}); ids = [s["id"] for s in world.submittals()]
    ctx = f"Known packages: {json.dumps(pk)}\nKnown submittal ids: {json.dumps(ids)}\nNote from the sender: {note or 'none'}"
    body = {"systemInstruction": {"parts": [{"text": SYS}]},
            "contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}, {"text": ctx}]}],
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"}}
    try:
        try: j = llm._post_gemini(MODEL, body, timeout=120)
        except llm.LLMError:
            if not config.FALLBACK_MODEL or config.FALLBACK_MODEL == MODEL: raise
            j = llm._post_gemini(config.FALLBACK_MODEL, body, timeout=120)
        txt = "".join(x.get("text", "") for x in j["candidates"][0]["content"]["parts"])
        out = json.loads(txt)
    except Exception as e:
        return _err(f"model call failed: {str(e)[:200]}")
    return verify(out, pk, ids, p.name)

def verify(out, packages, ids, fname="media"):
    """Pure function, so it is testable without a model: keep only records whose evidence is really in the media text."""
    transcript = out.get("transcript") or ""
    visible = [v for v in (out.get("visible_text") or []) if isinstance(v, str)]
    haystack = _norm(transcript + " " + " ".join(visible))
    kept, dropped = [], 0
    for r in out.get("records", []) or []:
        ev = _norm(r.get("evidence"))
        if not ev or ev not in haystack: dropped += 1; continue
        pkg = r.get("package"); sid = r.get("submittal_id"); flags = []
        if pkg and pkg not in packages: flags.append(f"package '{pkg}' not in project data"); pkg = None
        if sid and sid not in ids: flags.append(f"submittal '{sid}' not in project data"); sid = None
        try: c = max(0.0, min(1.0, float(r.get("confidence", 0.5))))
        except Exception: c = 0.0
        kept.append({"type": r.get("type", "other"), "summary": r.get("summary", ""), "package": pkg, "submittal_id": sid,
                     "quantity": r.get("quantity"), "date": r.get("date"), "evidence": r.get("evidence"), "confidence": round(c, 2),
                     "needs_human": c < CONFIDENCE_THRESHOLD or bool(flags), "flags": flags,
                     "sources": [f"media:{fname}"] + ([f"submittals.csv#{sid}"] if sid else [])})
    conf = min([r["confidence"] for r in kept]) if kept else 0.0
    return {"media_kind": out.get("media_kind"), "transcript": transcript or None, "visible_text": visible, "records": kept,
            "dropped_unverified": dropped, "applied": False,
            "note": "Proposed records only. Nothing was written to the log or sent.",
            "sources": [f"media:{fname}"], "confidence": round(conf, 2),
            "needs_human": (not kept) or dropped > 0 or any(r["needs_human"] for r in kept)}

def _err(msg): return {"error": msg, "needs_human": True, "confidence": 0.0, "records": []}
