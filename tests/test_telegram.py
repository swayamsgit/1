"""Telegram channel test against a local fake Bot API (no network, no token)."""
import os, sys, json, threading, tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SENT, QUEUE = [], []
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); method = self.path.rsplit("/", 1)[1]
        SENT.append((method, body))
        res = {"ok": True, "result": (QUEUE.pop(0) if QUEUE else []) if method == "getUpdates" else {"message_id": 1}}
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(json.dumps(res).encode())
    def log_message(self, *a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(ONE_DB=tempfile.mktemp(suffix=".db"), ONE_LOG=tempfile.mktemp(), ONE_PROVIDER="offline",
    TELEGRAM_API=f"http://127.0.0.1:{srv.server_port}", TELEGRAM_BOT_TOKEN="tok", TELEGRAM_OWNER="555")
from one import agent, store, telegram

def test_all():
    started = []
    agent.start = lambda goal, background=True: (started.append(goal), store.new_job(goal))[1]
    msg = lambda uid, who, text: {"update_id": uid, "message": {"chat": {"id": who}, "from": {"id": who}, "text": text}}
    QUEUE.append([msg(1, 555, "Chase late submittals"), msg(2, 999, "do evil")]); assert telegram.poll_once(0) == 2
    assert started == ["Chase late submittals"]
    QUEUE.append([msg(1, 555, "Chase late submittals")]); telegram.poll_once(0)      # redelivery
    assert started == ["Chase late submittals"]
    assert [b for m, b in SENT if m == "getUpdates"][-1]["offset"] == 3
    job = store.q("SELECT id FROM jobs")[0]["id"]
    store.x("INSERT INTO mail VALUES('D1','draft','2026-01-01','me','v@x.example','Subj','Body text','','draft')")
    store.x("INSERT INTO approvals VALUES('A-1',?,?,?,?,?,?,?,?)", (job, "send_email", json.dumps({"draft_id": "D1"}), "Send email to v@x.example: 'Subj'", "pending", 0, None, ""))
    n = len(SENT); telegram.notify_once(); telegram.notify_once()
    kb = [b for m, b in SENT[n:] if m == "sendMessage" and "reply_markup" in b]
    assert len(kb) == 1 and kb[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "approve:A-1"
    decided = []; agent.decide = lambda aid, ok, note="", background=True: decided.append((aid, ok))
    QUEUE.append([{"update_id": 5, "callback_query": {"id": "c1", "from": {"id": 999}, "data": "approve:A-1"}}]); telegram.poll_once(0)
    assert decided == []                                                            # a stranger's tap does nothing
    QUEUE.append([{"update_id": 6, "callback_query": {"id": "c2", "from": {"id": 555}, "data": "approve:A-1"}}]); telegram.poll_once(0)
    assert decided == [("A-1", True)]
    store.set_status(job, "done", {})
    store.x("UPDATE jobs SET result=? WHERE id=?", (json.dumps({"summary": "All chased.", "findings": []}), job))
    n = len(SENT); telegram.notify_once(); telegram.notify_once()
    assert len([1 for m, b in SENT[n:] if m == "sendMessage" and "All chased." in b["text"]]) == 1
if __name__ == "__main__":
    test_all(); print("telegram ok")
