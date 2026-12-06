"""Telegram channel for 1 (free, long polling: no public URL needed).

Message the bot a job, get each outbound email as an Approve/Reject button message,
get the final report back. Same agent, same approval gate as the web console.

Env: TELEGRAM_BOT_TOKEN (from @BotFather), TELEGRAM_OWNER (numeric chat id of the one person
allowed to command the agent). Find your chat id: message the bot, then run
`python -m one.telegram --whoami`. Nothing runs unless both are set."""
import os, json, time, threading, traceback, sys
import requests
from . import agent, store
from .whatsapp import format_report

API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
_t = None

def _env(k): return os.environ.get(k, "").strip()
def enabled(): return bool(_env("TELEGRAM_BOT_TOKEN") and _env("TELEGRAM_OWNER"))

def _call(method, **payload):
    r = requests.post(f"{API}/bot{_env('TELEGRAM_BOT_TOKEN')}/{method}", json=payload, timeout=payload.get("timeout", 10) + 10)
    j = r.json()
    if not j.get("ok"): raise RuntimeError(f"telegram {method}: {str(j)[:200]}")
    return j["result"]

def send_text(text): return _call("sendMessage", chat_id=_env("TELEGRAM_OWNER"), text=text[:4000])

def send_approval(aid, summary, body):
    return _call("sendMessage", chat_id=_env("TELEGRAM_OWNER"), text=(summary + "\n\n" + body)[:3900],
                 reply_markup={"inline_keyboard": [[{"text": "Approve", "callback_data": "approve:" + aid},
                                                    {"text": "Reject", "callback_data": "reject:" + aid}]]})

def _seen(k): return bool(store.q("SELECT 1 FROM world WHERE k=?", (k,)))
def _mark(k, v="1"): store.x("INSERT OR REPLACE INTO world VALUES(?,?)", (k, v))

def handle_update(u):
    """One Telegram update. Returns a short string saying what was done."""
    uid = u.get("update_id")
    if uid is not None:
        if _seen(f"tg:in:{uid}"): return "duplicate"
        _mark(f"tg:in:{uid}")
    cb = u.get("callback_query")
    if cb:
        if str((cb.get("from") or {}).get("id")) != _env("TELEGRAM_OWNER"): return "ignored: not the owner"
        verb, _, aid = (cb.get("data") or "").partition(":")
        try: _call("answerCallbackQuery", callback_query_id=cb["id"], text=verb + "d" if verb in ("approve", "reject") else "?")
        except Exception: pass
        if verb in ("approve", "reject") and aid:
            agent.decide(aid, verb == "approve", note="via Telegram", background=True); return f"{verb} {aid}"
        return "ignored: unknown button"
    m = u.get("message") or {}
    if str((m.get("chat") or {}).get("id")) != _env("TELEGRAM_OWNER") or str((m.get("from") or {}).get("id")) != _env("TELEGRAM_OWNER"):
        return "ignored: not the owner"
    text = (m.get("text") or "").strip()
    if not text or text.startswith("/start"): return "ignored: empty"
    low = text.lower()
    pend = store.q("SELECT id FROM approvals WHERE status='pending' ORDER BY created")
    if low in ("yes", "approve", "y", "ok") and pend:
        for a in pend: agent.decide(a["id"], True, note="via Telegram", background=True)
        return f"approved {len(pend)}"
    if low in ("no", "reject", "n") and pend:
        for a in pend: agent.decide(a["id"], False, note="via Telegram", background=True)
        return f"rejected {len(pend)}"
    job = agent.start(text, background=True)
    _mark("tg:job:" + job, "new")
    try: send_text(f"On it. Job {job}. I will message you when something needs approval or when I am done.")
    except Exception: pass
    return "started " + job

def notify_once():
    sent = 0
    for ap in store.q("SELECT * FROM approvals WHERE status='pending'"):
        if _seen("tg:job:" + ap["job_id"]) and not _seen("tg:appr:" + ap["id"]):
            d = json.loads(ap["args"]); mail = store.q("SELECT body FROM mail WHERE id=?", (d.get("draft_id"),))
            send_approval(ap["id"], ap["summary"], mail[0]["body"] if mail else ""); _mark("tg:appr:" + ap["id"]); sent += 1
    for k in store.q("SELECT k FROM world WHERE k LIKE 'tg:job:%'"):
        jid = k["k"][len("tg:job:"):]; j = store.get_job(jid)
        if j and j["status"] in ("done", "failed", "paused_error") and not _seen("tg:done:" + jid):
            send_text(format_report(json.loads(j["result"] or "{}")) if j["status"] == "done" else f"Job {jid} stopped: {j['status']}. Open the console to continue.")
            _mark("tg:done:" + jid); sent += 1
    return sent

def poll_once(timeout=25):
    off = store.q("SELECT v FROM world WHERE k='tg:offset'")
    offset = int(off[0]["v"]) if off else 0
    ups = _call("getUpdates", offset=offset, timeout=timeout, allowed_updates=["message", "callback_query"])
    for u in ups:
        try: handle_update(u)
        except Exception: traceback.print_exc()
        _mark("tg:offset", str(u["update_id"] + 1))
    return len(ups)

def _loop():
    while True:
        try: poll_once(); notify_once()
        except Exception: traceback.print_exc(); time.sleep(5)

def start_poller():
    global _t
    if _t is None and enabled():
        _t = threading.Thread(target=_loop, daemon=True); _t.start()

if __name__ == "__main__" and "--whoami" in sys.argv:
    for u in _call("getUpdates", timeout=0):
        m = u.get("message") or {}
        print("chat id", (m.get("chat") or {}).get("id"), "from", (m.get("from") or {}).get("first_name"))
