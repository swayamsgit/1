"""SQLite state: jobs, the conversation history, approvals, the simulated world (clock, outbox, inbox),
and an idempotency table so a restarted or retrying job never repeats an irreversible action."""
import json, sqlite3, threading, time, uuid, hashlib
from datetime import date, timedelta
from .config import DB_PATH, LOG_PATH, DATA

_lock = threading.RLock()
START_DAY = date(2027, 1, 18)

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, goal TEXT, status TEXT, created REAL, updated REAL, result TEXT, step_count INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, role TEXT, content TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY, job_id TEXT, tool TEXT, args TEXT, summary TEXT, status TEXT, created REAL, decided REAL, note TEXT);
CREATE TABLE IF NOT EXISTS actions(key TEXT PRIMARY KEY, job_id TEXT, tool TEXT, result TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS world(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS mail(id TEXT PRIMARY KEY, box TEXT, day TEXT, sender TEXT, recipient TEXT, subject TEXT, body TEXT, related TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS edits(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, table_name TEXT, row_id TEXT, field TEXT, old TEXT, new TEXT, evidence TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS refs(job_id TEXT, ref TEXT, PRIMARY KEY(job_id, ref));
"""

def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c

_c = None
def db():
    global _c
    if _c is None:
        _c = conn(); _c.executescript(SCHEMA); _c.commit()
        _seed_world()
    return _c

def reset(hard=True):
    global _c
    if _c: _c.close(); _c = None
    if hard and DB_PATH.exists(): DB_PATH.unlink()
    return db()

def q(sql, args=()):
    with _lock:
        cur = db().execute(sql, args); rows = cur.fetchall(); db().commit(); return [dict(r) for r in rows]

def x(sql, args=()):
    with _lock:
        db().execute(sql, args); db().commit()

def _seed_world():
    cur = _c.execute("SELECT v FROM world WHERE k='today'").fetchone()
    if cur: return
    _c.execute("INSERT INTO world VALUES('today',?)", (START_DAY.isoformat(),))
    seed = json.load(open(DATA / "inbox_seed.json"))
    for m in seed:
        _c.execute("INSERT OR IGNORE INTO mail VALUES(?,?,?,?,?,?,?,?,?)",
                   (m["id"], "inbox", m["day"], m["from"], "me@harbor-gc.example", m["subject"], m["body"], "", "scheduled"))
    _c.commit()

def today():
    return date.fromisoformat(q("SELECT v FROM world WHERE k='today'")[0]["v"])

def advance(days):
    t = today() + timedelta(days=days)
    x("UPDATE world SET v=? WHERE k='today'", (t.isoformat(),))
    return t

def now(): return time.time()

# ---- jobs ----
def new_job(goal):
    jid = "job-" + uuid.uuid4().hex[:8]
    x("INSERT INTO jobs VALUES(?,?,?,?,?,?,0)", (jid, goal, "queued", now(), now(), ""))
    audit(jid, "job_created", {"goal": goal})
    return jid

def get_job(jid):
    r = q("SELECT * FROM jobs WHERE id=?", (jid,)); return r[0] if r else None

def set_status(jid, status, result=None):
    if result is None: x("UPDATE jobs SET status=?, updated=? WHERE id=?", (status, now(), jid))
    else: x("UPDATE jobs SET status=?, updated=?, result=? WHERE id=?", (status, now(), json.dumps(result), jid))
    audit(jid, "status", {"status": status})

def add_history(jid, role, content):
    x("INSERT INTO history(job_id,role,content,ts) VALUES(?,?,?,?)", (jid, role, json.dumps(content), now()))
    x("UPDATE jobs SET step_count=step_count+1, updated=? WHERE id=?", (now(), jid))

def history(jid):
    return [{"role": r["role"], "content": json.loads(r["content"])} for r in q("SELECT * FROM history WHERE job_id=? ORDER BY id", (jid,))]

# ---- idempotency ----
def action_key(tool, args):
    return hashlib.sha256((tool + json.dumps(args, sort_keys=True)).encode()).hexdigest()[:20]

def done_action(key):
    r = q("SELECT result FROM actions WHERE key=?", (key,)); return json.loads(r[0]["result"]) if r else None

def record_action(key, jid, tool, result):
    x("INSERT OR REPLACE INTO actions VALUES(?,?,?,?,?)", (key, jid, tool, json.dumps(result), now()))

# ---- evidence refs the job has actually seen (used to reject invented sources) ----
def add_refs(jid, refs):
    for r in refs: x("INSERT OR IGNORE INTO refs VALUES(?,?)", (jid, r))

def seen_refs(jid):
    return {r["ref"] for r in q("SELECT ref FROM refs WHERE job_id=?", (jid,))}

# ---- audit log (append-only JSONL, also mirrored to stdout by the CLI) ----
def audit(jid, kind, data):
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "job": jid, "kind": kind, **data}
    with _lock, open(LOG_PATH, "a") as f: f.write(json.dumps(rec, default=str) + "\n")
    return rec

def read_audit(jid=None, limit=500):
    if not LOG_PATH.exists(): return []
    out = [json.loads(l) for l in open(LOG_PATH) if l.strip()]
    if jid: out = [r for r in out if r.get("job") == jid]
    return out[-limit:]


def add_usage(job, delta):
    """Accumulate live model usage (calls, tokens, seconds) per job. Offline replay makes no live calls, so it adds zeros."""
    k = "usage:" + job
    cur = q("SELECT v FROM world WHERE k=?", (k,))
    tot = json.loads(cur[0]["v"]) if cur else {"calls": 0, "prompt_tokens": 0, "output_tokens": 0, "seconds": 0.0}
    for key in tot: tot[key] = round(tot[key] + delta.get(key, 0), 2)
    x("INSERT OR REPLACE INTO world VALUES(?,?)", (k, json.dumps(tot)))

def get_usage(job):
    cur = q("SELECT v FROM world WHERE k=?", ("usage:" + job,))
    return json.loads(cur[0]["v"]) if cur else {"calls": 0, "prompt_tokens": 0, "output_tokens": 0, "seconds": 0.0}
