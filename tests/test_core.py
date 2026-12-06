"""Offline tests (no API key needed): idempotency, approval gate, evidence rules, restart, risk math."""
import os, sys, tempfile, importlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
d = tempfile.mkdtemp(); os.environ["ONE_DB"] = d + "/t.db"; os.environ["ONE_LOG"] = d + "/t.jsonl"
from datetime import date
from one import store, tools, agent, world, specialists

def setup(): store.reset(True)

def test_risk_math_is_deterministic():
    setup(); r = world.schedule_risk("S-1", date(2027, 1, 18))
    assert r["float_days"] == (date.fromisoformat(r["need_by"]) - date.fromisoformat(r["projected_delivery"])).days
    assert r["sources"]

def test_unknown_recipient_refused():
    setup(); job = store.new_job("t")
    try: tools.REGISTRY["draft_email"]["fn"](job, to="ceo@fake.example", subject="x", body="y"); assert False
    except tools.ToolError: pass

def test_send_is_idempotent_and_queued():
    setup(); job = store.new_job("t")
    d = tools.REGISTRY["draft_email"]["fn"](job, to="sales@northgate-electrical.example", subject="s", body="b", related_submittals="S-1")
    res, kind = agent._execute(job, "send_email", {"draft_id": d["draft_id"]})
    assert kind == "queued" and not store.q("SELECT 1 FROM mail WHERE box='outbox'")
    res2, kind2 = agent._execute(job, "send_email", {"draft_id": d["draft_id"]})
    assert kind2 == "queued" and len(store.q("SELECT 1 FROM approvals")) == 1  # no duplicate approval
    aid = res["approval_id"]
    store.x("UPDATE jobs SET status='awaiting_approval' WHERE id=?", (job,))
    # execute directly twice: second must not send again
    tools._do_send(job, d["draft_id"]); r2 = tools._do_send(job, d["draft_id"])
    assert "already sent" in r2["note"] and len(store.q("SELECT 1 FROM mail WHERE box='outbox'")) == 1

def test_update_requires_evidence_read_in_job():
    setup(); job = store.new_job("t")
    try: tools.REGISTRY["update_submittal"]["fn"](job, id="S-1", field="expected_resubmit", value="2027-02-01", evidence_ref="mail#M-002"); assert False
    except tools.ToolError as e: assert "not read" in str(e)
    store.add_refs(job, ["mail#M-002"])
    r = tools.REGISTRY["update_submittal"]["fn"](job, id="S-1", field="expected_resubmit", value="2027-02-01", evidence_ref="mail#M-002")
    assert r["new"] == "2027-02-01" and world.submittal("S-1")["expected_resubmit"] == "2027-02-01"

def test_finish_drops_invented_sources():
    setup(); job = store.new_job("t"); store.add_refs(job, ["submittals.csv#S-1"])
    out = tools.REGISTRY["finish"]["fn"](job, summary="s", findings=[
        {"statement": "real", "sources": ["submittals.csv#S-1"], "confidence": 0.9},
        {"statement": "invented", "sources": ["vendors.csv#V99"], "confidence": 0.99},
        {"statement": "unsure", "sources": ["submittals.csv#S-1"], "confidence": 0.3}])["__finish"]
    assert [f["statement"] for f in out["findings"]] == ["real"] and len(out["needs_human"]) == 2

def test_wait_blocked_while_approvals_pending():
    setup(); job = store.new_job("t")
    store.x("INSERT INTO approvals VALUES('A-x',?,?,?,?,?,?,?,?)", (job, "send_email", "{}", "s", "pending", 0, None, ""))
    try: tools.REGISTRY["wait_days"]["fn"](job, days=3); assert False
    except tools.ToolError: pass

def test_state_survives_restart():
    setup(); job = store.new_job("goal"); store.add_history(job, "user", {"parts": [{"text": "hi"}]})
    store.reset(False)  # drop connection, keep the file: a process restart
    assert store.get_job(job)["goal"] == "goal" and len(store.history(job)) == 1

if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)

def test_offline_replay_and_openai_translation():
    setup(); os.environ["ONE_RECORD"] = "1"
    import one.llm as L
    body = {"systemInstruction": {"parts": [{"text": "sys"}]},
            "contents": [{"role": "user", "parts": [{"text": "hi"}]}], "generationConfig": {"temperature": 0.0}}
    resp = {"candidates": [{"content": {"role": "model", "parts": [{"text": '{"ok": 1}'}]}}]}
    # record into a temp cache, then replay offline
    d = os.environ["ONE_DB"].rsplit("/", 1)[0]; os.environ["ONE_REPLAY"] = d + "/replay.json"
    L._record(body, resp)
    os.environ["ONE_PROVIDER"] = "offline"
    assert L._replay(body) == resp
    try: L._replay({"contents": []})
    except L.LLMError: pass
    else: assert False, "unknown request must raise in offline mode"
    # openai translation round trip
    msgs = L._to_messages({"systemInstruction": {"parts": [{"text": "S"}]},
        "contents": [{"role": "user", "parts": [{"text": "u"}]},
                     {"role": "model", "parts": [{"functionCall": {"name": "f", "args": {"a": 1}}}]},
                     {"role": "user", "parts": [{"functionResponse": {"name": "f", "response": {"r": 2}}}]}]})
    assert msgs[0]["role"] == "system" and msgs[1] == {"role": "user", "content": "u"}
    assert msgs[2]["tool_calls"][0]["function"]["name"] == "f"
    assert msgs[3] == {"role": "tool", "tool_call_id": "f", "content": '{"r": 2}'}
    back = L._from_openai({"choices": [{"message": {"content": None, "tool_calls": [
        {"id": "f", "type": "function", "function": {"name": "f", "arguments": '{"a": 1}'}}]}}], "usage": {}})
    assert back["candidates"][0]["content"]["parts"][0]["functionCall"]["args"] == {"a": 1}
    os.environ.pop("ONE_PROVIDER"); os.environ.pop("ONE_REPLAY")
