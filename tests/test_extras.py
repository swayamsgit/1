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
    d = c.post("/api/digest").json()["text"]; assert "daily digest" in d and "Since the last digest" in d and "AT RISK" in d.upper() or "No open item" in d
    c.delete(f"/api/schedules/{s['id']}"); assert c.get("/api/schedules").json() == []

def test_assistant_is_read_only_checks_sources_and_replays_examples():
    import os, tempfile
    from one import assistant, store, llm, tools
    store.reset(True)
    reg = assistant._registry()
    assert not {"send_email", "draft_email", "update_submittal", "wait_days"} & set(reg)      # no write or send tools exist for it
    assert {"check_compliance", "level_bids", "rank_delivery_risk", "link_records", "forecast_delivery", "export_calendar"} <= set(reg)
    # a scripted model that cites one real source and one invented one
    script = iter([{"parts": [{"functionCall": {"name": "get_submittal", "args": {"id": "S-1"}}}]},
                   {"parts": [{"functionCall": {"name": "answer", "args": {"summary": "x", "confidence": 0.9, "needs_human": False,
                     "findings": [{"claim": "real", "sources": ["submittals.csv#S-1"]}, {"claim": "made up", "sources": ["mail#M-999"]}]}}}]}])
    real = llm.step; llm.step = lambda *a, **k: next(script)
    try: r = assistant.ask("test")
    finally: llm.step = real
    assert [f["verified"] for f in r["findings"]] == [True, False] and r["needs_human"] and r["confidence"] <= 0.5 and "warning" in r
    # offline replay: recorded example answers, and a clear message for anything else
    os.environ["ONE_PROVIDER"] = "offline"
    try:
        for q in assistant.EXAMPLES:
            store.reset(True); out = assistant.ask(q); assert out.get("summary") and not out.get("error"), q
        store.reset(True); assert "recorded answers" in assistant.ask("something never recorded")["error"]
    finally: del os.environ["ONE_PROVIDER"]

def test_document_reader_and_weather_with_a_stubbed_service():
    import io, zipfile
    from unittest import mock
    from one import exports, weather
    docx = io.BytesIO()
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Short-circuit rating: 65 kA</w:t></w:r></w:p><w:p><w:r><w:t>Seismic: IBC 2021</w:t></w:r></w:p></w:body></w:document>')
    r = exports.extract_text(docx.getvalue(), "spec.docx")
    assert r["line_count"] == 2 and "L1: Short-circuit rating: 65 kA" in r["text"] and r["sources"][0] == "spec.docx#L1"
    assert exports.extract_text(b"%PDF-1.4 not really", "x.pdf")["needs_human"]
    from openpyxl import Workbook
    wb = Workbook(); wb.active.append(["a", 1]); b = io.BytesIO(); wb.save(b)
    assert "a | 1" in exports.extract_text(b.getvalue(), "t.xlsx")["text"]
    fake = {"daily": {"time": ["2027-02-01", "2027-02-02"], "precipitation_sum": [12.0, 0.0], "wind_gusts_10m_max": [30, 70], "temperature_2m_min": [3, -2], "temperature_2m_max": [8, 4]}}
    with mock.patch.object(weather, "_get", return_value=fake):
        w = weather.site_weather(latitude=20.3, longitude=85.8, days=2)
    assert w["flagged_days"] == ["2027-02-01", "2027-02-02"] and w["days"][1]["flags"] == ["high gusts", "freezing"] and w["thresholds_assumed"]
    assert weather.site_weather()["needs_human"]          # no place given: asks, does not assume

def test_provider_chain_rotates_keys_then_providers_and_never_leaks_a_key():
    import os
    from unittest import mock
    from one import llm
    env = {"GEMINI_API_KEYS": "g-secret-1,g-secret-2", "GROQ_API_KEY": "q-secret-1", "CEREBRAS_API_KEYS": "c-secret-1"}
    with mock.patch.dict(os.environ, env, clear=False):
        os.environ.pop("ONE_PROVIDER", None); os.environ.pop("ONE_PROVIDERS", None); os.environ.pop("ONE_OFFLINE", None)
        llm._cool.clear()
        assert llm.chain() == [("gemini", 0), ("gemini", 1), ("groq", 0), ("cerebras", 0)] or llm.chain()[:2] == [("gemini", 0), ("gemini", 1)]
        calls = []
        def fake(prov, i, body, attempts):
            calls.append((prov, i))
            if (prov, i) in [("gemini", 0), ("gemini", 1)]: raise llm.LLMError("429: quota", status=429)
            return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}
        with mock.patch.object(llm, "_try", fake), mock.patch.object(llm.time, "sleep"):
            j = llm.call({"contents": []})
        assert j["candidates"] and calls[:3] == [("gemini", 0), ("gemini", 1), ("groq", 0)]
        assert llm._cool[("gemini", 0)] > 0                               # rate-limited key is skipped for a while
        with mock.patch.object(llm, "_try", side_effect=llm.LLMError("401: bad key", status=401)), mock.patch.object(llm.time, "sleep"):
            try: llm.call({"contents": []}); assert False
            except llm.LLMError as e: assert "secret" not in str(e) and "all providers failed" in str(e)
    os.environ["ONE_PROVIDERS"] = "cerebras,groq"
    try:
        with mock.patch.dict(os.environ, {"CEREBRAS_API_KEY": "m-1", "GROQ_API_KEY": "q-1"}): assert llm.chain() == [("cerebras", 0), ("groq", 0)]
    finally: del os.environ["ONE_PROVIDERS"]

def test_openrouter_refuses_a_paid_model():
    import os
    from unittest import mock
    from one import llm
    with mock.patch.dict(os.environ, {"ONE_OPENROUTER_MODEL": "openai/gpt-4o"}):
        try: llm._post_openai("openrouter", {"contents": []}, key="k", attempts=1); assert False
        except llm.LLMError as e: assert "not a free model" in str(e)


def test_strict_openai_compatible_messages_and_malformed_findings():
    from one import llm, assistant
    body = {"systemInstruction": {"parts": [{"text": "sys"}]},
            "contents": [{"role": "user", "parts": [{"text": "job"}]},
                         {"role": "model", "parts": [{"functionCall": {"name": "t", "args": {}}}]},
                         {"role": "user", "parts": [{"functionResponse": {"name": "t", "response": {"r": 1}}}]}]}
    msgs = llm._to_messages(body)
    # strict APIs (Cohere) reject any message with empty content and no tool calls
    assert all(m.get("content") or m.get("tool_calls") for m in msgs), msgs
    assert msgs[-1]["role"] == "tool"
    out = assistant._finish({"summary": "s", "findings": ["a bare string", {"claim": "c", "sources": []}], "confidence": 0.9}, set(), [], dict(llm.USAGE))
    assert out["needs_human"] and out["confidence"] <= 0.5
    assert all(not f["verified"] for f in out["findings"])


def test_kilo_refuses_a_paid_model_and_needs_no_key():
    import os
    from unittest import mock
    from one import llm
    with mock.patch.dict(os.environ, {"ONE_KILO_MODEL": "anthropic/claude-sonnet"}):
        try: llm._post_openai("kilo", {"contents": [{"role": "user", "parts": [{"text": "hi"}]}]}, attempts=1); assert False
        except llm.LLMError as e: assert "not a free model" in str(e)
    with mock.patch.dict(os.environ, {"ONE_PROVIDERS": "kilo"}): assert llm.chain() == [("kilo", 0)]


def test_public_holidays_with_a_stubbed_service():
    from unittest import mock
    from one import holidays
    class R:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return [{"date": "2027-01-01", "name": "New Year's Day", "global": True}, {"date": "2027-07-04", "name": "Independence Day", "global": True}]
    with mock.patch.object(holidays.requests, "get", return_value=R()):
        h = holidays.public_holidays("us", 2027, start="2027-06-01")
    assert h["count"] == 1 and h["holidays"][0]["date"] == "2027-07-04" and h["sources"] and "Public holidays only" in h["note"]
    assert holidays.public_holidays("")["needs_human"] and holidays.public_holidays("USA")["needs_human"]   # no country: asks, does not assume


def test_assistant_has_brief_and_exposure_tools():
    from one import assistant
    r = assistant._registry()
    assert "morning_brief" in r and "po_exposure" in r and "draft_rfi" in r
    out = r["po_exposure"]["fn"]("j")
    assert "at_risk_pos" in out


def test_assistant_flags_an_amount_its_sources_do_not_contain():
    from one import assistant
    out = assistant._finish({"summary": "s", "confidence": 0.9, "needs_human": False,
        "findings": [{"claim": "The switchgear PO is $12,345,678", "sources": ["purchase_orders.csv"]}, {"claim": "A PO exists", "sources": ["purchase_orders.csv"]}]},
        {"purchase_orders.csv"}, [], dict(assistant.llm.USAGE))
    assert out["findings"][0]["verified"] is False and out["findings"][0]["amounts_not_in_sources"] == [12345678.0]
    assert out["findings"][1]["verified"] is True and out["needs_human"] is True
