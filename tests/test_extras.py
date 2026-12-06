import os, tempfile, shutil
d = tempfile.mkdtemp()
os.environ.update(ONE_DB=d + "/t.db", ONE_LOG=d + "/t.jsonl", ONE_PROVIDER="offline")
shutil.copytree(os.path.join(os.path.dirname(__file__), "..", "data", "project_alpha"), d + "/data")
os.environ["ONE_DATA"] = d + "/data"
from fastapi.testclient import TestClient
from one import web, store
c = TestClient(web.app)

def test_console_and_empty_lists():
    assert "Approval queue" in c.get("/console").text
    assert c.get("/api/history").json() == []
    assert c.get("/api/queue").json() == []
    assert c.get("/api/audit").status_code == 200

def test_report_and_history():
    jid = store.new_job("test goal")
    assert c.get("/api/history").json()[0]["id"] == jid
    r = c.get(f"/api/jobs/{jid}/report.md")
    assert "test goal" in r.text and "attachment" in r.headers["content-disposition"]

def test_queue_edit_and_audit_search():
    jid = store.new_job("g2")
    store.x("INSERT INTO mail VALUES('D1','drafts','2027-01-01','me','v','subj','body','','draft')")
    store.x("INSERT INTO approvals VALUES('A1',?,?,?,?,?,?,?,?)", (jid, "send_email", '{"draft_id":"D1"}', "Send x", "pending", 1.0, None, ""))
    q = c.get("/api/queue").json(); assert q[0]["mail"]["body"] == "body"
    assert c.post("/api/queue/A1/edit", json={"body": "new body"}).json()["ok"]
    assert c.get("/api/queue").json()[0]["mail"]["body"] == "new body"
    assert any(r["kind"] == "human_edit" for r in c.get("/api/audit?q=human_edit").json())

def test_upload_and_reset():
    bad = c.post("/api/upload/submittals", json={"csv": "a,b\n1,2"}).json(); assert "could not find columns" in bad["error"]
    good = "id,package,title,vendor_id,due_date,status\nX-1,480V Switchgear,t,V01,2026-12-01,Not submitted\n"
    assert c.post("/api/upload/submittals", json={"csv": good}).json()["rows"] == 1
    from one import world; assert [r["id"] for r in world.submittals()] == ["X-1"]
    c.post("/api/upload/reset"); assert len(world.submittals()) > 1

def test_schedule_and_digest():
    s = c.post("/api/schedules", json={"goal": "daily", "every_min": 60}).json()
    assert c.get("/api/schedules").json()[0]["id"] == s["id"]
    assert "daily digest" in c.post("/api/digest").json()["text"]
    c.delete(f"/api/schedules/{s['id']}"); assert c.get("/api/schedules").json() == []
