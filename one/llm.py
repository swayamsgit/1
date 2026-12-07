"""Multi-provider LLM client. All providers are free tier.

Providers (ONE_PROVIDER, default: auto):
  offline    replay recorded model responses, no key, no network (for judges)
  groq       Groq cloud (default live). GROQ_API_KEY, model ONE_GROQ_MODEL (openai/gpt-oss-120b)
  gemini     Gemini free tier. GEMINI_API_KEY, models ONE_MODEL / ONE_FALLBACK_MODEL
  openrouter OpenRouter free models. OPENROUTER_API_KEY, model ONE_OPENROUTER_MODEL
  ollama     fully local, no key. ONE_OLLAMA_HOST (default http://localhost:11434), ONE_OLLAMA_MODEL

Auto order: offline if ONE_OFFLINE=1, else groq if GROQ_API_KEY, else gemini if GEMINI_API_KEY*,
else openrouter if OPENROUTER_API_KEY, else ollama.

Recording: ONE_RECORD=1 appends every live response to the replay cache (data/replay_cache.json),
keyed by a hash of the exact request body. Offline mode replays by the same key, so the recorded
demo jobs run end to end with zero external calls.
"""
import re, hashlib, json, os, time, requests
from pathlib import Path
from . import config

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
USAGE = {"calls": 0, "prompt_tokens": 0, "output_tokens": 0, "seconds": 0.0}

class LLMError(RuntimeError):
    def __init__(self, msg, status=None):
        super().__init__(msg); self.status = status

def _status(text):
    m = re.match(r"(\d{3})\b", text or ""); return int(m.group(1)) if m else None

def provider():
    p = (os.environ.get("ONE_PROVIDER") or "").strip().lower()
    if p: return p
    if os.environ.get("ONE_OFFLINE") == "1": return "offline"
    for n in DEFAULT_ORDER:
        if keys(n): return n
    return "ollama"

# ---------- replay cache ----------

import threading
_tl = threading.local()          # lets the assistant use its own recorded cache without touching the demo-job cache

def _cache_path():
    if getattr(_tl, "cache", None): return Path(_tl.cache)
    return Path(os.environ.get("ONE_REPLAY", config.ROOT / "data" / "replay_cache.json"))

def _key(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()

def _load_cache():
    p = _cache_path()
    if p.exists():
        try: return json.loads(p.read_text())
        except Exception: return {}
    return {}

def _replay(body):
    cache = _load_cache()
    k = _key(body)
    if k in cache: return cache[k]
    raise LLMError("offline replay: no recorded response for this request. "
                   "Offline mode covers the recorded demo jobs only (see README); "
                   "run a live provider for anything else.")

def _record(body, j):
    if os.environ.get("ONE_RECORD") != "1": return
    p = _cache_path(); cache = _load_cache(); cache[_key(body)] = j
    p.write_text(json.dumps(cache))

# ---------- gemini ----------

def _post_gemini(model, body, timeout=90, key=None, attempts=6):
    key = key or config.API_KEY
    if not key:
        raise LLMError("No GEMINI_API_KEY set (free key: https://aistudio.google.com/apikey)")
    last = None
    import copy; body = copy.deepcopy(body)
    for c in body.get("contents", []):
        for pt in c.get("parts", []):
            if "functionCall" in pt and "thoughtSignature" not in pt: pt["thoughtSignature"] = "skip_thought_signature_validator"
    for attempt in range(attempts):
        t0 = time.time()
        try:
            r = requests.post(GEMINI_URL.format(model=model), json=body, timeout=timeout,
                              headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        except requests.RequestException as e:
            last = str(e); time.sleep(2 + attempt * 2); continue
        USAGE["seconds"] += time.time() - t0; USAGE["calls"] += 1
        if r.status_code == 200:
            j = r.json()
            u = j.get("usageMetadata", {})
            USAGE["prompt_tokens"] += u.get("promptTokenCount", 0); USAGE["output_tokens"] += u.get("candidatesTokenCount", 0)
            return j
        last = f"{r.status_code}: {r.text[:300]}"
        if r.status_code in (429, 500, 502, 503, 504):
            if attempt + 1 < attempts: time.sleep(min(30, 3 * (attempt + 1) ** 1.5))
            continue
        break
    raise LLMError(last or "unknown LLM error", status=_status(last))

# ---------- openai-compatible (groq, openrouter, ollama) ----------

# OpenAI-compatible providers (all have a free tier; limits and model names change, so every model is overridable with ONE_<NAME>_MODEL).
# Defaults for cerebras and together are UNTESTED here (no key was available when written).
OA = {"groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
      "cerebras": ("https://api.cerebras.ai/v1", "gpt-oss-120b"),
      "cohere": ("https://api.cohere.ai/compatibility/v1", "command-a-03-2025"),
      "kilo": ("https://api.kilo.ai/api/gateway", "kilo-auto/free"),
      "openrouter": ("https://openrouter.ai/api/v1", "nvidia/nemotron-3-ultra-550b-a55b:free"),
      "together": ("https://api.together.xyz/v1", "meta-llama/Llama-3.3-70B-Instruct-Turbo-Free")}
DEFAULT_ORDER = ["gemini", "groq", "cerebras", "cohere", "openrouter", "together"]

def keys(name):
    """API keys for a provider, in order, from NAME_API_KEY, NAME_API_KEYS (comma separated) and NAME_API_KEY_FILES (comma separated paths).
    Keys are only ever held in memory: they are never written to the replay cache, the audit log or an error message."""
    n = name.upper(); out = []
    def add(v):
        v = (v or "").strip()
        if v and v not in out: out.append(v)
    add(os.environ.get(f"{n}_API_KEY"))
    for v in (os.environ.get(f"{n}_API_KEYS") or "").split(","): add(v)
    for f in (os.environ.get(f"{n}_API_KEY_FILES") or "").split(","):
        if f.strip():
            try: add(Path(f.strip()).read_text())
            except OSError: pass
    if name == "gemini": add(config.API_KEY)
    return out

def _oa_settings(prov):
    if prov == "ollama":
        return (os.environ.get("ONE_OLLAMA_HOST", "http://localhost:11434") + "/v1", "ollama", os.environ.get("ONE_OLLAMA_MODEL", "llama3.1"))
    base, model = OA[prov]
    return (os.environ.get(f"ONE_{prov.upper()}_BASE", base), (keys(prov) or [""])[0], os.environ.get(f"ONE_{prov.upper()}_MODEL", model))

def _to_messages(body):
    msgs = []
    si = (body.get("systemInstruction") or {}).get("parts") or []
    systext = "".join(p.get("text", "") for p in si)
    if systext: msgs.append({"role": "system", "content": systext})
    for c in body.get("contents", []):
        role = "assistant" if c.get("role") == "model" else "user"
        texts, calls, tools = [], [], []
        for p in c.get("parts", []):
            if "text" in p: texts.append(p["text"])
            elif "functionCall" in p:
                fc = p["functionCall"]
                calls.append({"id": fc["name"], "type": "function",
                              "function": {"name": fc["name"], "arguments": json.dumps(fc.get("args", {}))}})
            elif "functionResponse" in p:
                fr = p["functionResponse"]
                tools.append({"role": "tool", "tool_call_id": fr["name"],
                              "content": json.dumps(fr.get("response", {}))})
        if tools: msgs.extend(tools)
        if calls: msgs.append({"role": "assistant", "content": "\n".join(texts) or None, "tool_calls": calls})
        elif texts or not tools: msgs.append({"role": role, "content": "\n".join(texts)})
    # Small context windows: keep the system prompt, the job message and only the most recent turns.
    # The agent's own notes (see the note tool) carry what older turns established.
    keepn = int(os.environ.get("ONE_KEEP_MSGS", "0"))
    if keepn and len(msgs) > keepn + 2:
        head = msgs[:2]; tail = msgs[-keepn:]
        while tail and tail[0]["role"] == "tool": tail = tail[1:]
        msgs = head + [{"role": "user", "content": "(older steps omitted; see your working notes)"}] + tail
    # Free tiers cap tokens per minute (Groq: about 7-8k). Keep the newest tool results whole and
    # shorten older ones; the agent keeps its own log of everything it read. Does not touch the cache key.
    keep = int(os.environ.get("ONE_KEEP_TOOL_RESULTS", "3")); cap = int(os.environ.get("ONE_OLD_RESULT_CHARS", "500"))
    idx = [i for i, m in enumerate(msgs) if m["role"] == "tool"]
    for i in idx[:-keep] if keep else idx:
        if len(msgs[i]["content"]) > cap: msgs[i]["content"] = msgs[i]["content"][:cap] + " ...[older result shortened]"
    # Hard cap for a single request (Groq rejects anything over its per-minute token limit outright).
    budget = int(os.environ.get("ONE_MAX_CTX_CHARS", "11000"))
    while sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in msgs) > budget:
        big = max((m for m in msgs if m["role"] == "tool"), key=lambda m: len(m["content"]), default=None)
        if big is None or len(big["content"]) < 150: break
        big["content"] = big["content"][: len(big["content"]) // 2] + " ...[shortened to fit the model's token limit]"
    return msgs

def _to_tools(body):
    decls = (body.get("tools") or [{}])[0].get("functionDeclarations") or []
    return [{"type": "function", "function": {"name": d["name"], "description": d.get("description", ""),
            "parameters": d.get("parameters", {"type": "object", "properties": {}})}} for d in decls]

def _from_openai(j):
    m = j["choices"][0]["message"]
    parts = []
    if m.get("content"): parts.append({"text": m["content"]})
    for tc in m.get("tool_calls") or []:
        try: args = json.loads(tc["function"].get("arguments") or "{}")
        except Exception: args = {}
        parts.append({"functionCall": {"name": tc["function"]["name"], "args": args}})
    return {"candidates": [{"content": {"role": "model", "parts": parts}}],
            "usageMetadata": {"promptTokenCount": (j.get("usage") or {}).get("prompt_tokens", 0),
                              "candidatesTokenCount": (j.get("usage") or {}).get("completion_tokens", 0)}}

def _post_openai(prov, body, timeout=120, key=None, attempts=14):
    base, key0, model = _oa_settings(prov); key = key or key0
    if prov in ("openrouter", "kilo") and not (model.endswith(":free") or model == "kilo-auto/free"):
        raise LLMError(f"{prov} model '{model}' is not a free model; refusing to call a paid model")
    payload = {"model": model, "messages": _to_messages(body), "temperature": (body.get("generationConfig") or {}).get("temperature", 0.2)}
    tools = _to_tools(body)
    if tools: payload["tools"] = tools; payload["tool_choice"] = "required" if (body.get("toolConfig") or {}).get("functionCallingConfig", {}).get("mode") == "ANY" else "auto"
    headers = {"Content-Type": "application/json"}
    if key: headers["Authorization"] = f"Bearer {key}"  # kilo's free models also work with no key at all
    last = None
    for attempt in range(attempts):
        t0 = time.time()
        try:
            r = requests.post(base + "/chat/completions", json=payload, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            last = str(e); time.sleep(2 + attempt * 2); continue
        USAGE["seconds"] += time.time() - t0; USAGE["calls"] += 1
        if r.status_code == 200:
            j = _from_openai(r.json())
            u = j["usageMetadata"]; USAGE["prompt_tokens"] += u["promptTokenCount"]; USAGE["output_tokens"] += u["candidatesTokenCount"]
            return j
        last = f"{r.status_code}: {r.text[:300]}"
        if r.status_code == 400 and "tool_use_failed" in r.text and attempt < 5:
            payload["temperature"] = min(1.0, payload["temperature"] + 0.2); continue   # model wrote prose instead of a call: ask again
        if r.status_code in (429, 500, 502, 503, 504):
            m = re.search(r"try again in ([0-9.]+)s", r.text)
            if attempt + 1 < attempts: time.sleep(min(60, float(m.group(1)) + 1) if m else min(30, 3 * (attempt + 1) ** 1.5))
            continue
        break
    raise LLMError(f"{prov}: {last or 'unknown LLM error'}", status=_status(last))

# ---------- entry points ----------

_cool = {}      # (provider, key index) -> time until which it is skipped after a rate limit or auth failure
_last_good = {}

def chain():
    """The ordered (provider, key index) list to try. ONE_PROVIDER pins one provider (its keys still rotate). ONE_PROVIDERS="gemini,groq,..."
    sets the order. With neither, every provider that has a key is used in DEFAULT_ORDER, then local ollama if nothing has a key."""
    pin = (os.environ.get("ONE_PROVIDER") or "").strip().lower()
    names = [pin] if pin else [x.strip().lower() for x in (os.environ.get("ONE_PROVIDERS") or "").split(",") if x.strip()] or [n for n in DEFAULT_ORDER if keys(n)] or ["ollama"]
    out = []
    for n in names:
        ks = keys(n) if n != "ollama" else [""]
        out += [(n, i) for i in range(max(1, len(ks)))]
    return out

def _try(prov, i, body, attempts):
    ks = keys(prov) if prov != "ollama" else [""]; k = ks[i] if ks else None
    if prov == "gemini":
        try: return _post_gemini(config.MODEL, body, key=k, attempts=attempts)
        except LLMError:
            if config.FALLBACK_MODEL and config.FALLBACK_MODEL != config.MODEL: return _post_gemini(config.FALLBACK_MODEL, body, key=k, attempts=attempts)
            raise
    return _post_openai(prov, body, key=k, attempts=attempts)

def call(body):
    prov = provider()
    if prov == "offline": return _replay(body)
    if os.environ.get("ONE_RECORD") == "1" and _key(body) in _load_cache(): return _load_cache()[_key(body)]  # resume recording without re-spending calls
    ch = chain(); errors = []
    for sweep in range(3):                          # sweep 1 and 2 move on at the first rate limit; sweep 3 waits it out
        for prov, i in ch:
            if len(ch) > 1 and sweep < 2 and _cool.get((prov, i), 0) > time.time(): continue
            try:
                j = _try(prov, i, body, attempts=2 if len(ch) > 1 and sweep < 2 else 6)
                _record(body, j); _last_good["last"] = f"{prov}#{i + 1}"; return j
            except LLMError as e:
                errors.append(f"{prov}#{i + 1}: {str(e)[:120]}")      # provider and key NUMBER only, never the key
                if e.status in (401, 402, 403, 429) or "rate" in str(e).lower(): _cool[(prov, i)] = time.time() + (3600 if e.status in (401, 402, 403) else 60)
        if len(ch) == 1 and sweep == 0: break
        time.sleep(5 if sweep == 0 else 20)
    raise LLMError("all providers failed: " + " | ".join(errors[-6:]))

def step(system, contents, tool_decls, temperature=0.2):
    """One agent turn. Returns the raw model content (parts kept verbatim incl. thought signatures)."""
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "tools": [{"functionDeclarations": tool_decls}],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
            "generationConfig": {"temperature": temperature}}
    j = call(body)
    cands = j.get("candidates") or []
    if not cands or "content" not in cands[0] or not cands[0]["content"].get("parts"):
        raise LLMError("empty model response: " + json.dumps(j)[:300])
    return cands[0]["content"]

def json_out(system, prompt, temperature=0.0):
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"}}
    last = None
    for _ in range(3):
        j = call(body)
        try:
            txt = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
            out = json.loads(txt)
            if isinstance(out, list): out = {"items": out, "bidders": out}
            if isinstance(out, dict): return out
            last = "not an object"
        except Exception as e:
            last = str(e)
    raise LLMError(f"specialist returned invalid JSON after 3 tries: {last}")
