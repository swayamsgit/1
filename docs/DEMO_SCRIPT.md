# How 1 works: video script

Target length about 3 minutes. Record with `scripts/record_demo.py` (segments A, B, D, C, E), voice with `scripts/narrate.py`, assemble with `scripts/assemble.py`.

| Seg | On screen | Narration |
|---|---|---|
| intro | Title card | "This is 1, a construction job agent. Give it a job in plain English. It does the job, asks before anything it can't undo, and shows its work." |
| A | Console: click "Chase late submittals", Run job, wait for "Waiting for your approval", scroll the plan and drafts | "Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk. 1 plans the steps itself, ranks risk with date math done in code, looks up each vendor and drafts seven chase emails. Sending can't be undone, so it stops and waits." |
| B | Approve the first email, then Approve all | "I read the first draft and approve it, then the rest. Only now do emails go out. Project time passes, vendors reply, and 1 reads each reply before it touches the log." |
| D | Report: findings with sources and confidence, needs_human items | "Every finding cites the rows and messages it came from, with a confidence score. Float in days is computed by code. A reply that contradicts our records goes to a human instead of being believed." |
| C | "Bids + compliance" job | "Same agent, different job: level switchgear bids and check datasheets against the spec. Quotes are checked word for word against the source." |
| E | /console: history, approval queue, report export, audit search, schedules | "Around the agent is a working console. One queue for every pending email, with edit before approve. Job history with a one-click report. Search the full audit log. Upload your own submittal log. Schedule a job to run every morning, with a digest to Telegram." |
| Telegram | Phone screen: approval message with Approve and Reject | "Approvals also reach me on Telegram. One tap approves." |
| outro | Closing card | "1 runs as an MCP server, so other agents can call it. Every irreversible action is gated, every step is logged, nothing is made up. Free tier, zero dollars per run." |

Honest-framing notes: the mailbox and vendor replies are simulated; say so once. If segments are recorded in offline replay mode (`ONE_PROVIDER=offline`), say "replayed from recorded model responses" or record live with `GROQ_API_KEY` or `GEMINI_API_KEY`.

Setup: `pip install playwright` (uses system Chrome at /usr/bin/google-chrome), `ONE_DB=/tmp/demo.db`, run segments in order A, B, D, C, E (state persists in `ONE_DB`; A resets it).
