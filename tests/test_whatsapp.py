"""WhatsApp channel test against a local fake Graph API (no network, no key)."""
import os, sys, json, hmac, hashlib, threading, tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SENT = []
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        SENT.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"messages":[{"id":"wamid.X"}]}')
    def log_message(self, *a): pass
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ.update(ONE_DB=tempfile.mktemp(suffix=".db"), ONE_LOG=tempfile.mktemp(), ONE_PROVIDER="offline",
    WHATSAPP_GRAPH=f"http://127.0.0.1:{srv.server_port}", WHATSAPP_TOKEN="t", WHATSAPP_PHONE_ID="123",
    WHATSAPP_VERIFY_TOKEN="vt", WHATSAPP_OWNER="911234567890", WHATSAPP_APP_SECRET="sec")
from fastapi.testclient import TestClient
from one import web, agent, store, whatsapp

def post(msg):
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}).encode()
    sig = "sha256=" + hmac.new(b"sec", body, hashlib.sha256).hexdigest()
    return c.post("/webhook/whatsapp", content=body, headers={"x-hub-signature-256": sig})
c = TestClient(web.app)

def test_all():
    assert c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "vt", "hub.challenge": "42"}).text == "42"
    assert c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "42"}).status_code == 403
    assert c.post("/webhook/whatsapp", content=b"{}", headers={"x-hub-signature-256": "sha256=bad"}).status_code == 403
    started = []
    agent.start = lambda goal, background=True: (started.append(goal), store.new_job(goal))[1]
    m = {"id": "wamid.1", "from": "911234567890", "type": "text", "text": {"body": "Chase late submittals"}}
    assert post(m).json()["handled"][0].startswith("started")
    assert post(m).json()["handled"] == ["duplicate"]            # webhook retries do not start a second job
    assert started == ["Chase late submittals"]
    assert post({"id": "wamid.2", "from": "919999999999", "type": "text", "text": {"body": "do evil"}}).json()["handled"] == ["ignored: not the owner"]
    assert started == ["Chase late submittals"]
    job = store.q("SELECT id FROM jobs")[0]["id"]
    store.x("INSERT INTO mail VALUES('D1','draft','2026-01-01','me','v@x.example','Subj','Body text','','draft')")
    store.x("INSERT INTO approvals VALUES('A-1',?,?,?,?,?,?,?,?)", (job, "send_email", json.dumps({"draft_id": "D1"}), "Send email to v@x.example: 'Subj'", "pending", 0, None, ""))
    store.set_status(job, "awaiting_approval")
    n0 = len(SENT); whatsapp.notify_once(); whatsapp.notify_once()
    btn = [s for s in SENT[n0:] if s.get("type") == "interactive"]
    assert len(btn) == 1 and btn[0]["interactive"]["action"]["buttons"][0]["reply"]["id"] == "approve:A-1"   # sent once only
    decided = []
    agent.decide = lambda aid, ok, note="", background=True: decided.append((aid, ok))
    post({"id": "wamid.3", "from": "911234567890", "type": "interactive", "interactive": {"button_reply": {"id": "approve:A-1"}}})
    assert decided == [("A-1", True)]
    store.set_status(job, "done", {"result": None})
    store.x("UPDATE jobs SET result=? WHERE id=?", (json.dumps({"summary": "All chased.", "findings": [{"statement": "S-1 late", "sources": ["submittals.csv#S-1"], "confidence": 0.9}]}), job))
    n1 = len(SENT); whatsapp.notify_once(); whatsapp.notify_once()
    assert len(SENT) - n1 == 1 and "All chased." in SENT[-1]["text"]["body"]
if __name__ == "__main__":
    test_all(); print("whatsapp ok")
