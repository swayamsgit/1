# A walkthrough for judges

Everything below runs offline on the made-up Project Alpha data, with no key and no account. Start the console with `bash scripts/demo.sh`, then open http://localhost:8000/console. Nothing here sends an email or changes a record.

## 1. Accuracy: does it get the details right?
- Open the console, "Delivery forecast", press **Run forecast**. Dates and float are computed in code, shown as early / likely / late, and the assumptions are stated.
- Run `python -m pytest -q tests/test_specialists.py`. It checks the specialists on three different projects (Alpha, hospital, warehouse).
- Read `docs/EVAL.md`: 19 of 19 compliance requirements on unseen datasheets after the unit-conversion fix, with the earlier 15 to 18 of 19 left in, and the limits of such a small test.

## 2. Customer value: does it do the job a person would hand off?
- **Chase late submittals**: pick it on the main page, press **Run job**, approve the drafted emails, watch replies arrive and the report build.
- Console, "Package review": press **Review package** (needs a model key, so it is slow offline) or **Morning brief**, **PO exposure** and **What changed**, which are code-only and instant.
- `draft_rfi` writes a supplier letter from verified spec deviations. It is a draft with verbatim quotes and is never sent.

## 3. Trustworthiness: can you rely on it?
- Every specialist result carries `sources`, `confidence` and `needs_human` (`one/schema.py`).
- Console, "Package review", **Review + audit sources**: re-opens every cited file and checks that each reference and each dollar amount holds. A failure forces a human.
- `review_package` cross-checks the bid, compliance and forecast results against each other and lists disagreements instead of smoothing them over. It never awards anything.
- Irreversible actions (sending email) are queued for approval. A hostile vendor reply is tested in `docs/EVAL.md`.

## 4. Build quality
- `bash scripts/run_tests.sh`: offline, no key. A fresh clone ends the recorded job at `[done] steps=269`.
- Works on free tiers only (Gemini, Groq, OpenRouter, Cohere, Kilo, local Ollama) and offline replay. MCP server for other agents: `python -m one.mcp_server`.
- `CHANGELOG.md` lists what changed and when.

## What it does not do
Data is synthetic and small. It is not connected to a real mailbox, Procore or a drawings system. Model-based reading (bids, compliance) varies between runs on free tiers. Confidence scores are not calibrated against labelled data. See the Limits section of the README.
