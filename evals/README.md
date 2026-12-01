# Evals

Layer 1 (offline, every PR): schema guardrails, Monte Carlo property tests, report checker, judge fail-closed.
Layer 2 (live, manual): `pytest -m live` generates reports for `datasets/reporter_golden.jsonl`, applies deterministic
checks, scores with the LLM judge, and compares to `baseline.json`.
Known bugs are `xfail(strict=True)`, so they turn red the day someone fixes them (then delete the marker).
Dataset rows carry a `source` field saying whether a case came from a code path, a failure mode, or a production job.
