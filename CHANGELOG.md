# Kaya / 1: changelog

Newest first. Every entry is in the repo history.

## Overnight build (Dec 8)
- `next_actions` (ranked to-do list) and `vendor_scorecard`, with console buttons, MCP and API.
- `what_if_slip`: what if a vendor slips N days; float and status before and after.
- README: "What's new since the first submission" section.
- JUDGES.md mentions Explain forecast.
- Console: Explain forecast box.
- `explain_forecast`: step-by-step walk through one forecast item and the latest date it can be approved to still be on time (code only).
- Site try-me: a scripted answer about the newer tools.
- Site: six cards for the newer tools (Ask 1, package review, what changed, morning brief, PO exposure, RFI drafter).
- review_package: each disagreement now says why it matters and who has to decide (fixed wording, no model, no new facts).
- README: the job report ends with an independent self-check.
- Site copy: provider block matches the README, newer tools listed, try-me footer and Telegram label made honest. (Live site needs a redeploy of site/.)
- Assistant answers are re-verified in code: a dollar amount in a finding that none of its cited files contains marks the finding unverified and hands off.
- Job reports now end with an independent self-check of the findings: every cited source must resolve and every dollar amount in a statement must appear in a cited source. Report-only; the job and replay are unchanged.
- The daily digest (console button, Telegram) now includes the morning brief: what changed since the last digest, items at risk, late submittals.
- Re-ran the specialist eval and recorded the result (18/19, 0 false 'complies', 9/9 bids) in docs/EVAL.md.
- Assistant can call `draft_rfi` (draft only); replay cache re-recorded for both states.
- Site: three new cards in the trust section (self-audit, cross-check, what changed).
- `docs/JUDGES.md`: walkthrough by judging criterion.
- Test: brief, exposure and audit run on the warehouse project (not the one they were written against); schema valid, totals add up, every cited source resolves.
- Console buttons for morning brief and PO exposure; README criteria table updated with the new checks.
- Assistant ('Ask 1') can now call `morning_brief` and `po_exposure` (read-only); assistant replay cache re-recorded.
- `draft_rfi`: draft-only clarification letter to the supplier from verified spec deviations, verbatim quotes, never sent.
- `po_exposure`: committed PO money on at-risk packages, delay priced only if a daily rate is given.
- `morning_brief`: code-only daily brief (what changed, items at risk with float ranges, submittals over a week late), every line sourced.
- Console: a "Package review, what changed, self-check" panel (review_package, audit, what_changed).
- `audit_package`: re-opens every cited source and checks references and amounts (f6bff7d).
- `what_changed`: snapshot diff for slipped dates, price moves, documents, emails (e36ee0c).
- `review_package` conductor: cross-checks bid levelling, compliance and forecast (4b29c48).
- `public_holidays` and weather tools; Cohere and Kilo (free) providers; Mistral removed.
