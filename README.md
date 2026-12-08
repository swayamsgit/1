# 1

**A general-purpose construction job agent.** Hand it a job in plain English ("chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk"). 1 plans the steps, uses its tools, asks a human before anything that cannot be undone, logs every action, and picks up where it left off after a restart.

Kaya AI Grand Challenge, Track 01 (Amber General Intelligence), challenge 1.1 "Amber Computer: any job, end to end". Product site: https://1-eex.pages.dev

1 is a contextually aware agent: it pulls what matters from the project's mailbox, files and schedule before it acts. Inside this 1.1 entry it also demonstrates the other two Track 01 challenges: **1.2 The conductor** (it breaks a goal down and conducts specialist agents, which are also exposed over MCP so Amber can call them) and **1.3 Work that takes days** (jobs run over simulated days, survive a killed process, and never repeat an action).

## What's new since the first submission

Everything below is code you can run offline, cites its sources, and leaves the decision to a person. Full list with commits: `CHANGELOG.md`. Walkthrough by judging criterion: `docs/JUDGES.md`.
- **Checks its own work:** `audit_package` re-opens every cited file and checks each reference and dollar amount; job reports end with the same check; the assistant marks a finding unverified when its amount is in no cited file.
- **Package review:** bid levelling, spec compliance and the forecast are cross-checked (a live run caught a $1.42M bid against a $2.344M PO) and each disagreement says why it matters and who decides. It never awards.
- **Work that takes days:** `what_changed`, `morning_brief`, `po_exposure`, `explain_forecast`, `what_if_slip`, `next_actions` (a ranked to-do list with who, why and sources), `vendor_scorecard` (open items, days late, at-risk items and PO value per vendor, from the records), and a draft-only `draft_rfi` supplier letter.
- **Console panel** for all of these at `/console`, and the read-only assistant can call them.

## What it does

| Requirement | How 1 does it |
|---|---|
| Any job, plain English | LLM plan-act-observe loop over 20 tools (submittal log, POs, schedule, inbox/outbox, documents, specialists). No job is hardcoded. |
| Asks before anything irreversible | `send_email` never runs directly. It is queued as an approval request; only a human `approve_action` executes it. |
| Logs every action | Append-only `one_audit.jsonl`: plan notes, every tool call with arguments and outcome, approvals, executions. |
| Resumes after a restart | Conversation, jobs, approvals and the simulated world live in SQLite. `resume` reloads history and continues. |
| Never does the same thing twice | Idempotency keys on every irreversible action. A retry after a crash or timeout returns "already sent". |
| Sources for every answer | Every tool result carries refs (`submittals.csv#S-1`, `mail#M-002`, `docs/...#L4`). `finish` rejects any finding that cites a ref the job never read. |
| Confidence + human handoff | Findings below 0.6, unverifiable findings, and specialist warnings go under `needs_human` instead of being asserted. `ask_human` pauses the job. |
| No made-up facts | Recipients must be known contacts. Log edits must cite evidence read in the job. Specialist quotes are checked verbatim against the source text, prices must appear in the bid, and dates come from code, not the model. |
| Callable by another agent | MCP server (`python -m one.mcp_server`) exposing `run_job`, `get_job_status`, `approve_action`, `get_log`, plus standalone specialists. |

## How this maps to the judging criteria

| Criterion | Where to look | Honest status |
|---|---|---|
| Accuracy on realistic examples | Findings cite the rows and messages they came from; quotes and prices are checked in code; dates and float are computed in code. Tests: `scripts/run_tests.sh`. The package review cross-checks specialists against each other (it caught a $1.42M bid against a $2.344M PO in a live run), and `audit_package` re-opens every cited source. A second, different project (`tests/fixtures/hospital`) runs through the deterministic specialists unchanged. Measured accuracy on unseen documents, bids and a hostile reply: `docs/EVAL.md`. | Data is synthetic and small (36 submittals; the eval has 19 compliance answers and 3 bids). Not evaluated on real project data. |
| Customer value | The job from the first section, with approval-gated emails, a Markdown report per job, a console for the approval queue, forecast ranges and site intake. For work that takes days: `what_changed`, `morning_brief`, `po_exposure` and `draft_rfi` (all draft or read-only). | A prototype with a simulated mailbox, not connected to real email or Procore. |
| Trustworthiness | `sources`, `confidence`, `needs_human` on every specialist result (`one/schema.py`); unverifiable items dropped and counted; low-confidence items handed to a human; nothing sent without approval; `audit_package` checks references and amounts against the files in code. | Confidence scores come from the model plus code checks, and are not calibrated against labelled data. |
| Build quality | One-command offline run, `scripts/run_tests.sh` (offline, no key), MCP tested over the real protocol, cost $0 on free tiers, measured run time (see Providers and cost). | Tests cover the core rules, not every path. Live-model behavior varies between runs. |

## Judges: try it in 5 minutes

```bash
git clone https://github.com/swayamsgit/1 && cd 1
bash scripts/demo.sh        # venv, install, offline tests, the recorded job end to end, then the web console on :8000
```
No key, no account, no network needed after the install. In the console at http://localhost:8000: pick **Chase late submittals**, press **Run job**, read the drafted emails, press **Approve** (nothing is sent until you do), and watch the replies and the final report arrive. `/console` has the approval queue, job history with reports, forecast ranges, site intake and the audit log. With a free Groq or Gemini key set, the same console runs a live model on new jobs. A Dockerfile is included (`docker build -t one . && docker run -p 8000:8000 one`); it was written but **not built or run in my environment, which has no Docker**, so treat it as untested. Python 3.10 or newer.

A longer walkthrough by judging criterion is in `docs/JUDGES.md`.

## Quick start

```bash
pip install -r requirements.txt
# No key? Run the recorded demo job offline (no network, no account):
ONE_PROVIDER=offline python run_cli.py "Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk." --auto-approve
# With a free key (Groq, Gemini, OpenRouter or local Ollama, see Providers below):
export GROQ_API_KEY=...              # or GEMINI_API_KEY=... (several: GEMINI_API_KEYS=k1,k2) (free key from https://aistudio.google.com/apikey)
python run_cli.py "Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk." --auto-approve
uvicorn one.web:app --port 8000      # web console with approval buttons and live audit log; extras at /console
python -m one.mcp_server             # MCP server over stdio (add --http for streamable HTTP on :8765)
bash scripts/run_tests.sh            # all tests, offline, no key needed
python data/gen.py                   # optional: regenerate the synthetic Project Alpha data (already committed)
```

Claude Desktop / any MCP client config:

```json
{"mcpServers": {"one": {"command": "python", "args": ["-m", "one.mcp_server"], "env": {"GEMINI_API_KEY": "..."}}}}
```

## Architecture

```
plain-English job
      |
  agent.py  plan -> act -> observe loop (Gemini function calling, history in SQLite)
      |-- tools.py        20 tools, each returns JSON + sources
      |-- approval gate   irreversible tools -> pending approval -> human -> execute -> resume
      |-- specialists.py  check_compliance, level_bids, delivery_risk (callable standalone over MCP too)
      |-- linking.py      link_records: package <-> PO <-> schedule activity, vendor <-> email sender (no model, no built-in map)
      |-- forecast.py     forecast_delivery: early/likely/late dates and float ranges (stated assumption)
      |-- site_intake.py  photo / voice note / video clip -> proposed structured records (Gemini free tier)
      |-- schema.py       the shared result envelope every specialist returns
      |-- store.py        SQLite state, idempotency keys, evidence refs, audit log
      |-- world.py        deterministic date math (float = need-by minus approval plus fabrication lead)
mcp_server.py / web.py / run_cli.py   three ways in
```

Specialists: **spec compliance** (supplier datasheet vs spec, complies/deviates/missing with verbatim quotes from both, coverage check that every spec line was addressed), **bid leveling** (common scope matrix, hidden exclusions, price only if it literally appears in the bid, no invented adders), **delivery risk** (deterministic ranking by schedule float).

## Providers and cost

| Mode | Env | Notes |
|---|---|---|
| **Offline replay** (no key, no network) | `ONE_PROVIDER=offline` | Replays the recorded responses for the demo jobs from `data/replay_cache.json`. Zero external calls: the console, approvals and the 7 day mailbox timeline all work. |
| **Gemini** (first in the default order) | `GEMINI_API_KEY`, more keys in `GEMINI_API_KEYS` (comma separated) or `GEMINI_API_KEY_FILES` (comma separated file paths) | Free tier. `gemini-3.5-flash-lite` (`ONE_MODEL`), fallback `gemini-3.5-flash`. Tested live. |
| **Groq** | `GROQ_API_KEY` / `_KEYS` / `_KEY_FILES` | Free tier (8k tokens/min, 200k tokens/day). Model `openai/gpt-oss-120b` (`ONE_GROQ_MODEL`). Tested live. |
| **Cerebras, Together** | `CEREBRAS_...`, `TOGETHER_...` (same three forms) | OpenAI-compatible endpoints. Default models are `gpt-oss-120b` and `meta-llama/Llama-3.3-70B-Instruct-Turbo-Free`; override with `ONE_<NAME>_MODEL`. Both are **untested** (no usable free key), and Together's free model name may have changed. |
| **OpenRouter** | `OPENROUTER_API_KEY` / `_KEYS` / `_KEY_FILES` | Tested live (tool calling and an assistant question). Only `:free` models are ever called; a model without the `:free` suffix is refused in code. The old default Llama 3.3 free model was withdrawn, so the default is now `nvidia/nemotron-3-ultra-550b-a55b:free`; free model lists change often. Free models: `nvidia/nemotron-3-ultra-550b-a55b:free` (default, `ONE_OPENROUTER_MODEL`). |
| **Cohere** | `COHERE_...` (same three forms) | Cohere's OpenAI-compatible endpoint, free Trial key (rate-limited, non-commercial). Default model `command-a-03-2025`; tested live with a plain chat call only, not yet through the full tool-calling agent loop. |
| **Kilo Gateway (no key)** | `ONE_PROVIDERS="gemini,kilo"` (opt-in, never used by default) | Kilo's free models answer without any account or key (anonymous, rate-limited by IP). Default `kilo-auto/free`, which routes to a free model; any model that is not free is refused. Tried live on the assistant (one tool-using question answered correctly). Your job text goes to a third party, so it is off unless you list it. Free-model availability changes. |
| **Ordering and rotation** | `ONE_PROVIDERS="gemini,groq,..."`, or `ONE_PROVIDER=x` to pin one | By default every provider that has a key is used in the order Gemini, Groq, Cerebras, Cohere, OpenRouter, Together. A rate-limited or rejected key is skipped for a while and the next key, then the next provider, is tried; if everything is limited it waits and retries. Keys stay in memory: not written to the replay cache, the audit log or error messages (errors name the provider and key number only). Free tiers only. |
| **Ollama** (fully local, no key) | `ONE_OLLAMA_HOST`, `ONE_OLLAMA_MODEL` (default `llama3.1`) | OpenAI-compatible endpoint at `http://localhost:11434`. |

Provider auto-select: `ONE_PROVIDER` wins; otherwise Groq if its key is set, then Gemini, then OpenRouter, then Ollama. Cost per run: **$0** on every provider above. A typical job is 6 to 15 model calls.

### Run it offline (judges)

```bash
ONE_PROVIDER=offline python run_cli.py "Chase every submittal more than a week late, update the log as vendors reply, and tell me which ones put the schedule at risk." --auto-approve
ONE_PROVIDER=offline uvicorn one.web:app --port 8000   # same, in the web console
```

Offline mode replays the model responses recorded into `data/replay_cache.json`. Both demo jobs run to the end offline: the "chase every submittal more than a week late" job above (about 135 recorded model calls, 7 approval-gated emails, vendor replies over 7 simulated days, log updates, final report) and a second, shorter recorded job. A request with no recorded response raises a clear error, so anything outside the recorded jobs needs a live provider. The cache was produced with `ONE_RECORD=1` against the live free tiers (Groq gpt-oss-120b and Gemini flash-lite, mixed; the cache key ignores the provider).

- Measured speed and cost (Gemini free tier, flash-lite, the full chase-late-submittals job, three live runs on 2026-12-06 and 07): 26 s, 67 s and about 2 minutes wall clock. The two runs with token counts used 18 to 21 model calls and about 113,000 to 118,000 prompt tokens and 1,200 to 1,800 output tokens, with 11 to 12 s spent waiting on the model; the rest of the wall time is free-tier rate-limit backoff and local work. The slow run took 81 agent steps against 30 in the others, so the model's choices vary run to run. Cost: $0 on the free tier. Every job report (`/api/jobs/<id>/report.md`) now includes the job's own model usage. Offline replay of the same job finishes in about 1 second.
- Rate limits: retries with backoff on 429/5xx.

## WhatsApp channel (optional)

`one/whatsapp.py` is a WhatsApp Cloud API channel on the same agent and the same approval gate.
Text the number a job, get each outbound email as an Approve/Reject button message, get the final report back.

- Webhook: `GET/POST /webhook/whatsapp` (verify token handshake, `X-Hub-Signature-256` check when `WHATSAPP_APP_SECRET` is set).
- Only `WHATSAPP_OWNER` (one number) can command the agent. Everyone else is ignored.
- Webhook retries are deduplicated by message id, so a retry never starts a second job or sends a second approval prompt.
- Env: `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_OWNER`, `WHATSAPP_APP_SECRET`.
- Tested with `python3 tests/test_whatsapp.py` against a local fake Graph API. Live status is noted in Limits.

## Telegram channel (optional, free, no public URL)

`one/telegram.py` puts the same agent and the same approval gate in a Telegram chat (long polling, so it runs from a laptop).
Message the bot a job, get each outbound email as an Approve/Reject button message, get the final report back.

- Create a bot with @BotFather (free) and set `TELEGRAM_BOT_TOKEN`.
- Message the bot once, run `python -m one.telegram --whoami`, and set `TELEGRAM_OWNER` to the chat id it prints. Only that one person can command the agent or tap the buttons.
- Redelivered updates are deduplicated, so a retry never starts a second job or sends a second prompt.
- Tested with `python3 tests/test_telegram.py` against a local fake Bot API.

## Data

All data is synthetic, generated by `data/gen.py` (seed 2027): a fictional data center "Project Alpha", 36 submittals, 8 purchase orders, a 13-activity schedule, 8 fictional vendors (marked synthetic), 3 spec excerpts, 3 supplier datasheets and 3 bids. No real vendors, products, model numbers or client data. See `data/project_alpha/README.md` and `docs/DATA.md`.

Planted traps the agent has to handle: a late submittal on the critical path, a vendor that never replies, a vendor that contradicts itself, a datasheet with deviations (short-circuit rating, seismic edition, battery runtime, fuel run time), bids with different hidden exclusions, a simulated send timeout (`ONE_CHAOS=1`) that must not cause a double send.

## Specialists added after the first submission

These are standalone specialists. They are exposed over MCP (`link_records`, `forecast_delivery`, `site_intake`) and the web API (`/api/specialists/...`). The planning agent can also call `link_records` and `forecast_delivery` as tools, but only when you set `ONE_EXTRA_TOOLS=1` with a live provider: extra tools change the model request, which would invalidate the recorded offline replay, so they are off by default and the recorded demo jobs are unchanged. Checked live once on Gemini free tier: asked for the three most likely late submittals with float ranges, the agent called the forecast tool and answered in 4 s with the sources and ranges from the tool. `site_intake` is not an agent tool.

**Ask 1 (the assistant).** `one/assistant.py`, the first box on `/console`, also `POST /api/assistant` and MCP `ask_assistant`. One planning loop that calls every read-only tool and every specialist (compliance, bid levelling, delivery risk, record linking, delivery forecast, calendar export), then returns a short answer with findings, sources, confidence and needs_human. It has no write or send tools at all; if the right answer is an action it returns a `proposed_job` that does nothing until a person starts it, and that job goes through the normal approval gate. Citations are checked in code: a finding that cites a source no tool returned is marked unverified, confidence is capped at 0.5 and the answer is flagged for a human. Offline, it replays three recorded example questions (`data/assistant_cache.json`, recorded once on Gemini free tier); any other question needs a free `GEMINI_API_KEY`. If you change the assistant's tools or prompt, re-record the examples (`ONE_RECORD=1` with a live key), because replay is keyed by the exact request. Limits: three recorded answers is a demo, not an evaluation; answers on other questions depend on the model.

**Interchange (free, offline).** `one/exports.py` writes an `.ics` calendar (need-by, likely delivery, submittal due dates), writes the log and forecast as `.xlsx`, reads an `.xlsx` log back through the checked CSV import, and parses a `.eml` vendor reply (sender, matched vendor, dates with the sentence they came from, attachment names). Web: `/api/export/calendar.ics`, `/api/export/log.xlsx`, `/api/import/xlsx`, `/api/import/eml`; MCP: `export_calendar`, `parse_email`; agent tool `export_calendar` only with `ONE_EXTRA_TOOLS=1`. A date in an email is a claim: parsing never updates the log. Free no-key web data, only when the caller supplies the place or country (the demo data has neither, so nothing is assumed): `site_weather` (Open-Meteo forecast with stated rain, gust and freezing thresholds) and `public_holidays` (Nager.Date, public holidays only; a holiday is not a confirmed site shutdown). Both are assistant tools and MCP tools, are read-only, and tell the user to confirm before moving a date. Not built: maps.

- **Shared format.** Every specialist returns the same envelope: `sources` (non-empty list), `confidence` (0 to 1), `needs_human` (bool), and an error is always `needs_human: true`. `one/schema.py` validates it and the tests check each specialist's output against it.
- **Linking records across systems** (`link_records`). Matches each procurement package in the submittal log to its PO and to the schedule activity it feeds, and vendors to email senders, by text similarity. Each link has a score, a runner-up and sources. Weak or ambiguous matches go to a human instead of being guessed. It replaced the need for a hardcoded package map: `world.schedule_risk` only falls back to it for packages the old map does not know. Tested on a second project (`tests/fixtures/hospital`, different trades, vendors and schedule) with no code changes: 3 of 4 packages linked and the one with no matching PO or activity was handed to a human. On the demo project all 8 packages link. Abbreviations (MV, LV, AHU, UPS-style trade shorthand) are expanded on both sides from a small general glossary in `one/linking.py` (`ABBR`); extend it for your trade. Limit: it is still word overlap, so synonyms that share no words (a package called "Cooling Plant" vs an activity "Install chillers") will not match and go to a human.
- **Forecasting with ranges** (`forecast_delivery`). For each open submittal: early, likely and late delivery dates and a best, likely and worst float. **The spread is an assumption, not a fitted statistic** (the data has no delivery history): review 7, 14 or 28 days, fabrication 0.9, 1.0 or 1.25 times the PO lead time. The assumption is echoed in every result and is a parameter.
- **Site intake** (`site_intake`). A site photo, voice note, short video clip or PDF (including a scanned page, read from pixels) becomes proposed records (delivery, defect, progress, safety, RFI) with a verbatim evidence quote, confidence and sources. Voice: the model returns a transcript and each record's evidence must appear in it. Photo or video: evidence must be text the model reports as legible in the media. Records with no verifiable evidence are dropped and counted, unknown package or submittal ids are cleared and flagged, and nothing is written to the log or sent. Needs `GEMINI_API_KEY` (free tier); it has no offline mode. Checked live on 2026-12-06 on two synthetic inputs made for the test (a rendered delivery ticket as image and as an image-only PDF, and a text-to-speech voice note): both gave correct records, but the ticket test missed its "damage noted" line, so treat recall as imperfect. Not tested on real site photos or video.
- **In the console.** `/console` has a "Delivery forecast" table and a "Site intake" upload box (photo, audio, video or PDF) that show the same output.
- **Accuracy on unseen documents.** See `docs/EVAL.md`: 19 requirement-level answers on four made-up datasheets, 19 of 19 in the last four runs after a fix for mixed units, 15 to 18 of 19 before it. Small test, stated as such.
- **Package review: the conductor for 1.2** (`review_package`, `one/conductor.py`; MCP tool and `GET /api/specialists/review_package?package=switchgear&order_by=2027-03-15&budget_usd=250000`). One package goal is split into steps (level the bids, check each submitted submittal against its spec, forecast delivery), handed to those specialists, and their outputs are then **checked against each other in code**: bid-implied arrival against the order-by date, lowest bid against the budget, a lowest price that also has the most exclusions (so it is not like-for-like), a bidder's price or weeks against the PO already issued to that vendor, and submittal deviations. Every disagreement is listed with its sources, never smoothed over. It never awards anything: the result always asks a person. Submittals with no datasheet on file are skipped and say so. The bid-implied date assumes an award on the as-of date. Run live once on Gemini against the demo data: it flagged that a bid of USD 1,420,000 disagrees with PO-11 at USD 2,344,000 and listed the four datasheet deviations. Tested offline with stubbed specialists on the hospital fixture (a project the code was not written for).
- **What changed since you last looked, for 1.3** (`what_changed`, `one/changes.py`; MCP tool and `GET /api/specialists/what_changed?label=...`). Saves a snapshot of the submittal log, PO dates and amounts, documents and inbox in the job database (so it survives a restart) and, on the next call with the same label, lists every difference with its source and which specialist to re-run: a delivery or due date that moved later (with the days), a price that moved (with the percent), a status change, a new or removed row, a new document, a new email. Pure code, no model. The first call only saves a baseline and says so. A slip or price move sets `needs_human`; nothing is changed or sent. Offline-tested on the hospital fixture including a restart-style second read. It is not yet wired into the planning agent's prompt (that would break the recorded replay), so an agent or Amber calls it over MCP.
- **Self-check on any result** (`audit_package` MCP tool, `GET /api/specialists/audit_package`, `one/audit.py`). Runs the package review, then re-opens every cited source and checks that each reference resolves (file exists, CSV row id exists, line number in range) and that each dollar amount stated is found in a cited source. Adds an `audit` block and forces `needs_human` when a source fails to resolve, the envelope is invalid, an amount is unsupported or confidence is under 0.5. Dates and totals that code computed (arrivals, slack) are listed as "not found verbatim", not rejected. Pure code, no model, never rewrites the result. Tested offline. Not wired into the planning agent's prompt (would break the recorded replay).
- **Morning brief for 1.3** (`morning_brief`, `one/brief.py`; MCP tool and `GET /api/specialists/morning_brief`). One code-only call: what changed since the last brief (via `what_changed`), open items at risk with early/likely/late float, and submittals over a week late, each line with its source. No model. First call saves a baseline. Sends and changes nothing. Not in the planning agent's prompt, to keep the recorded replay exact.
- **PO exposure** (`po_exposure`, `one/exposure.py`; MCP tool and `GET /api/specialists/po_exposure?delay_cost_per_day=`). Committed PO value on packages the forecast says miss their need-by date, with days late (likely and worst). A delay cost is shown only if you give a daily rate; none is assumed. Code only. The committed amount is the PO value, not a loss.
- **RFI drafter** (`draft_rfi`, `one/rfi.py`; MCP tool and `GET /api/specialists/draft_rfi?submittal_id=`). Turns the verified deviations and missing items from `check_compliance` into a letter to the supplier. Each point names the spec section and quotes the spec and the supplier text verbatim. Fixed template, no model for the wording. Draft only: it never sends, and leaves the response date for a person. No deviation means no letter. Offline-tested with a stubbed compliance result (the live compliance read needs a model).
- **Self-check in the job report.** Every job report ends with a code check of the findings: each cited source must resolve and each dollar amount in a finding must appear in a cited source. The assistant applies the same amount check to its own answers. Report-only: it does not change what the job did.
- **Explain a forecast** (`explain_forecast`, `one/explain.py`; MCP tool and `GET /api/specialists/explain_forecast?submittal_id=`). Shows how one forecast item was reached (status, review time, PO lead time, need-by, float) and the latest approval and submit dates that would still land on time in the likely case. Code only, same assumed spread as the forecast.
- **What if a vendor slips** (`what_if_slip`, `one/whatif.py`; MCP tool and `GET /api/specialists/what_if_slip?submittal_id=&days=`). Adds N days to the review time, reruns the forecast, and shows float and status before and after. Code only, same assumed spread as the forecast; nothing is saved or sent.
- **Next actions and vendor scorecard** (`next_actions`, `vendor_scorecard`, `one/actions.py`; MCP tools and `GET /api/specialists/next_actions`, `GET /api/specialists/vendor_scorecard`). The first ranks what a person should do next by likely float (chase, ask for a decision, get a date), each with who, why and its sources. The second summarises each vendor from the submittal log and PO register. Code only; both suggest or summarise, and neither sends or judges.
- **Tests.** `tests/test_specialists.py` (offline) covers the above plus the specialists called over the real MCP protocol.

## Limits (honest)

- The "world" is simulated: emails are not sent to real vendors, and vendor replies are scripted by behavior (responsive, slow, contradictory, never). The tool layer is the seam where a real mailbox, Procore/Primavera or ERP would plug in.
- The compliance and bid specialists read plain-text documents, not PDFs or drawings. Site intake reads photos, audio and short video, but it is not a drawing or scanned-document reader and is untested on real site media.
- Schedule risk uses a simple model: 14 day review plus the PO fabrication lead time.

## License
MIT

## Console extras (`/console`)

Beyond the job view, the web console has a second page for running 1 day to day:

- **Approval queue**: every pending email in one place, edit subject and body before approving, approve all.
- **Job history**: past jobs with status, steps, emails sent and pending, and a one-click Markdown report per job (`/api/jobs/<id>/report.md`).
- **Your project data**: upload a submittal log CSV, including an export from another system. `one/ingest.py` accepts comma, semicolon or tab files, a BOM, other header names ("Submittal #", "Responsible Contractor", "Required Date" and similar), dates like `01/25/2027` or `25-Jan-2027`, and vendor names instead of ids. It reports every assumption and every row it rejected (duplicate id, no due date) instead of guessing; ambiguous day/month dates are read month-first and flagged. Tested on one made-up export, not on real Procore files. The demo copy is kept and "Reset to demo" restores it. Vendors not in `vendors.csv` are warned about, because emails cannot go to them.
- **Scheduled runs and digest**: run a goal every N minutes, and send a digest of recent jobs and pending approvals to Telegram (`POST /api/digest`).
- **Audit log**: search and filter the append-only audit trail (`/api/audit?q=&kind=`).

All of it is plain code over the same SQLite store and works with every provider, including offline. Tests: `bash scripts/run_tests.sh`.

## Repo layout

- `one/`: the agent (`agent.py`, `tools.py`, `specialists.py`, `store.py`, `world.py`), providers (`llm.py`), channels (`web.py`, `telegram.py`, `whatsapp.py`, `mcp_server.py`) and the console pages (`static/`).
- `data/`: synthetic Project Alpha dataset (`project_alpha/`, generated by `gen.py`) and the recorded model responses for offline mode (`replay_cache.json`).
- `site/`: the product website (https://1-eex.pages.dev).
- `scripts/`: demo video and deck tooling, and `run_tests.sh`.
- `tests/`: offline tests. `docs/DATA.md` describes the dataset.
