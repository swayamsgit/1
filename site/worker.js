/* try-1 endpoint: Cloudflare Worker proxying Groq so no key sits in the site.
 *
 * Setup (about 5 minutes, free, no card):
 *   1. cloudflare.com -> Workers -> Create worker -> paste this file, deploy.
 *   2. Worker settings -> Variables -> add secret GROQ_API_KEY (free key from console.groq.com).
 *   3. Set ALLOWED_ORIGIN below to the site's origin.
 *   4. Put the worker URL in chat.js as WORKER_URL and redeploy the site.
 *
 * Limits: Groq free tier (gpt-oss-20b) is generous for this site;
 * this worker adds a best-effort 20 messages/day cap per IP (in-memory, resets on
 * isolate recycle, honest enough for a product site). Past either cap the site's chat
 * falls back to its scripted answers.
 */
const ALLOWED_ORIGIN = "https://1-eex.pages.dev";
const DAILY_CAP = 20;
const counts = new Map(); // ip -> {day, n}
const SYSTEM = `You are "1", a construction job agent, answering visitors on your product site.
What you do: take a construction job in plain English, plan it, run four specialists
(submittal chasing, spec compliance, bid leveling, delivery risk), hold anything
irreversible (like send_email) for human approval with idempotency keys, log every
action to an append-only audit log with citations like submittals.csv#S-14, and run
across simulated days, resuming after restarts. The web console at /console shows job history,
report export, an approval queue with edit, CSV upload, scheduled runs with a
Telegram digest, and audit search. One offline command replays both recorded jobs
end to end with no key. Live providers: Gemini, Groq, Cerebras, Cohere, OpenRouter or Ollama. Keep answers under 90 words, plain, no hype. The
visitor is currently reading the section named in the request; prefer answers
relevant to it. Never invent features beyond the above.`;

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const cors = {
      "Access-Control-Allow-Origin": origin === ALLOWED_ORIGIN ? origin : "null",
      "Access-Control-Allow-Methods": "POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });
    if (request.method !== "POST") return new Response("method", { status: 405, headers: cors });

    const ip = request.headers.get("CF-Connecting-IP") || "anon";
    const day = new Date().toISOString().slice(0, 10);
    const c = counts.get(ip) || { day, n: 0 };
    if (c.day !== day) { c.day = day; c.n = 0; }
    if (c.n >= DAILY_CAP)
      return Response.json({ reply: "Daily chat limit reached for this connection. The on-page run and the README show the full loop, and the offline replay runs it all locally with no key." }, { headers: cors });
    c.n++; counts.set(ip, c);

    let body; try { body = await request.json(); } catch { return new Response("bad json", { status: 400, headers: cors }); }
    const msgs = (body.history || []).slice(-6).filter(m => m && typeof m.content === "string" && m.content.length < 2000);
    const user = String(body.message || "").slice(0, 1000);
    if (!user) return new Response("empty", { status: 400, headers: cors });

    const gr = await fetch("https://api.groq.com/openai/v1/chat/completions", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + env.GROQ_API_KEY },
      body: JSON.stringify({
        model: "openai/gpt-oss-20b",
        max_tokens: 220,
        temperature: 0.4,
        messages: [
          { role: "system", content: SYSTEM + "\nVisitor is reading section: " + String(body.section || "hero") },
          ...msgs.map(m => ({ role: m.role === "assistant" ? "assistant" : "user", content: m.content })),
          { role: "user", content: user },
        ],
      }),
    });
    if (!gr.ok)
      return Response.json({ reply: "The live brain is at its free-tier limit right now. Try again later, or run 1 offline: the replay needs no key." }, { headers: cors });
    const gj = await gr.json();
    const reply = gj.choices?.[0]?.message?.content?.slice(0, 1200) || "...";
    return Response.json({ reply }, { headers: cors });
  },
};
