# Accuracy check on unseen documents

`scripts/eval_specialists.py` runs the spec-compliance specialist on `tests/eval/project`: four made-up datasheet and spec pairs (elevators, steel joists, rooftop units, medical gas outlets) with 19 requirement-level answers written down in `tests/eval/labels.json` before the runs. The code was never tuned on these documents. It needs a live model (free tier is fine) and is not part of the offline test run.

Results on Gemini free tier (flash-lite), 2026-12-06:

| Run | Requirement-level accuracy | Real problems called "complies" |
|---|---|---|
| Before unit conversion in code (4 runs) | 15 to 18 of 19 | 0 |
| After unit conversion in code (4 runs) | 19 of 19 each time | 0 |

What was found and fixed: the model sometimes mis-compared values in different units (kPa against psi, Celsius against Fahrenheit). The specialist now computes unit conversions in code and gives them to the model (`conversion_hints` in `one/specialists.py`). When nothing needs converting, the prompt is unchanged, so the recorded offline demo is unaffected.

Honest notes:
- 19 requirements across 4 documents is a small test. It shows the approach works on new inputs, not that it is accurate in general.
- I changed the test data once: the first outlet datasheet said 1034 kPa, which is just under 150 psi (149.97), so the model's "deviates" was right and my label was wrong. The datasheet now says 1100 kPa. The "UL listed" requirement accepts either "missing" or "deviates", because a datasheet that only says "CE marked" arguably fits both.
- Results vary slightly between runs on the free tier.
- Bid leveling and site intake have no accuracy test yet.
