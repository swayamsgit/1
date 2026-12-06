"""Thin Gemini REST client (free tier). Function calling for the agent loop, JSON mode for specialists.
Models are named in the README; cost per run is $0 on the free tier."""
import json, time, requests
from . import config

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
USAGE = {"calls": 0, "prompt_tokens": 0, "output_tokens": 0, "seconds": 0.0}

class LLMError(RuntimeError): pass

def _post(model, body, timeout=90):
    if not config.API_KEY:
        raise LLMError("No GEMINI_API_KEY set (free key: https://aistudio.google.com/apikey)")
    last = None
    for attempt in range(6):
        t0 = time.time()
        try:
            r = requests.post(URL.format(model=model), json=body, timeout=timeout,
                              headers={"x-goog-api-key": config.API_KEY, "Content-Type": "application/json"})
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
            time.sleep(min(30, 3 * (attempt + 1) ** 1.5)); continue
        break
    raise LLMError(last or "unknown LLM error")

def call(body):
    try:
        return _post(config.MODEL, body)
    except LLMError:
        if config.FALLBACK_MODEL and config.FALLBACK_MODEL != config.MODEL:
            return _post(config.FALLBACK_MODEL, body)
        raise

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
