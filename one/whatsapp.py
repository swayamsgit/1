"""WhatsApp Cloud API channel for 1.

Send a job to the agent from WhatsApp, get approval requests with Approve/Reject
buttons, and get the final report back. Same agent, same approval gate.

Env: WHATSAPP_TOKEN, WHATSAPP_PHONE_ID, WHATSAPP_VERIFY_TOKEN,
     WHATSAPP_OWNER (the one number allowed to command the agent, digits only),
     WHATSAPP_APP_SECRET (optional but recommended: checks X-Hub-Signature-256).
Nothing is sent or accepted unless these are set."""
import os, json, hmac, hashlib, time, threading, traceback
import requests
from fastapi import APIRouter, Request, Response, HTTPException
from . import agent, store

GRAPH = os.environ.get("WHATSAPP_GRAPH", "https://graph.facebook.com/v21.0")
router = APIRouter()
_poller = None

def _env(k): return os.environ.get(k, "").strip()
def enabled(): return bool(_env("WHATSAPP_TOKEN") and _env("WHATSAPP_PHONE_ID") and _env("WHATSAPP_OWNER"))

# ---------- outbound ----------
def _post(payload):
    r = requests.post(f"{GRAPH}/{_env('WHATSAPP_PHONE_ID')}/messages", timeout=30,
                      headers={"Authorization": "Bearer " + _env("WHATSAPP_TOKEN")}, json={"messaging_product": "whatsapp", "to": _env("WHATSAPP_OWNER"), **payload})
    if r.status_code >= 300: raise RuntimeError(f"whatsapp send {r.status_code}: {r.text[:200]}")
    return r.json()

def send_text(text): return _post({"type": "text", "text": {"body": text[:4000]}})

def send_approval(aid, summary, body):
    return _post({"type": "interactive", "interactive": {"type": "button",
        "body": {"text": (f"{summary}\n\n{body}")[:1000]},
        "action": {"buttons": [{"type": "reply", "reply": {"id": f"approve:{aid}", "title": "Approve"}},
                               {"type": "reply", "reply": {"id": f"reject:{aid}", "title": "Reject"}}]}}})

# ---------- idempotency state (survives restarts, lives in the same db) ----------
def _seen(key): return bool(store.q("SELECT 1 FROM world WHERE k=?", (key,)))
def _mark(key, v="1"): store.x("INSERT OR REPLACE INTO world VALUES(?,?)", (key, v))

def format_report(res):
    out = [res.get("summary", "Done.")]
    for f in (res.get("findings") or [])[:6]:
        out.append(f"- {f.get('statement')} [{', '.join(f.get('sources', []))}] ({f.get('confidence')})")
    for n in (res.get("needs_human") or [])[:4]: out.append(f"? {n}")
    return "\n".join(out)

# ---------- inbound ----------
def handle_message(m):
    """One inbound WhatsApp message dict. Returns a short string saying what was done."""
    mid = m.get("id", "")
    if mid and _seen("wa:in:" + mid): return "duplicate"
    if mid: _mark("wa:in:" + mid)
    if m.get("from") != _env("WHATSAPP_OWNER"): return "ignored: not the owner"
    t = m.get("type")
    if t == "interactive":
        rid = (m.get("interactive", {}).get("button_reply") or {}).get("id", "")
        verb, _, aid = rid.partition(":")
        if verb in ("approve", "reject") and aid:
            agent.decide(aid, verb == "approve", note="via WhatsApp", background=True)
            return f"{verb} {aid}"
        return "ignored: unknown button"
    if t != "text": return "ignored: not text"
    text = (m.get("text", {}).get("body") or "").strip()
    low = text.lower()
    pend = store.q("SELECT id FROM approvals WHERE status='pending' ORDER BY created")
    if low in ("yes", "approve", "y", "ok") and pend:
        for a in pend: agent.decide(a["id"], True, note="via WhatsApp", background=True)
        return f"approved {len(pend)}"
    if low in ("no", "reject", "n") and pend:
        for a in pend: agent.decide(a["id"], False, note="via WhatsApp", background=True)
        return f"rejected {len(pend)}"
    if not text: return "ignored: empty"
    job = agent.start(text, background=True)
    _mark("wa:job:" + job, "new")
    try: send_text(f"On it. Job {job}. I will message you when something needs approval or when I am done.")
    except Exception: pass
    return "started " + job

# ---------- notifier: push approvals and results back ----------
def notify_once():
    sent = 0
    for aj in store.q("SELECT * FROM approvals WHERE status='pending'"):
        if _seen("wa:job:" + aj["job_id"]) and not _seen("wa:appr:" + aj["id"]):
            d = json.loads(aj["args"]); mail = store.q("SELECT body FROM mail WHERE id=?", (d.get("draft_id"),))
            body = mail[0]["body"] if mail else ""
            send_approval(aj["id"], aj["summary"], body); _mark("wa:appr:" + aj["id"]); sent += 1
    for k in store.q("SELECT k FROM world WHERE k LIKE 'wa:job:%'"):
        jid = k["k"][len("wa:job:"):]
        j = store.get_job(jid)
        if j and j["status"] in ("done", "failed", "paused_error") and not _seen("wa:done:" + jid):
            if j["status"] == "done":
                send_text(format_report(json.loads(j["result"] or "{}")))
            else:
                send_text(f"Job {jid} stopped: {j['status']}. Say 'resume' is not needed: open the console to continue.")
            _mark("wa:done:" + jid); sent += 1
    return sent

def _loop():
    while True:
        try:
            if enabled(): notify_once()
        except Exception: traceback.print_exc()
        time.sleep(3)

def start_poller():
    global _poller
    if _poller is None and enabled():
        _poller = threading.Thread(target=_loop, daemon=True); _poller.start()

# ---------- routes ----------
@router.get("/webhook/whatsapp")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and _env("WHATSAPP_VERIFY_TOKEN") and hmac.compare_digest(p.get("hub.verify_token", ""), _env("WHATSAPP_VERIFY_TOKEN")):
        return Response(p.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(403, "bad verify token")

@router.post("/webhook/whatsapp")
async def receive(request: Request):
    raw = await request.body()
    secret = _env("WHATSAPP_APP_SECRET")
    if secret:
        sig = request.headers.get("x-hub-signature-256", "")
        want = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, want): raise HTTPException(403, "bad signature")
    if not enabled(): raise HTTPException(503, "whatsapp not configured")
    data = json.loads(raw or b"{}")
    results = []
    for e in data.get("entry", []):
        for c in e.get("changes", []):
            for m in c.get("value", {}).get("messages", []):
                results.append(handle_message(m))
    start_poller()
    return {"handled": results}
